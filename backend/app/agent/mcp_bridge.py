"""Official MCP ClientSession bridge connecting Genie to /mcp over Streamable HTTP."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx
from httpx import ASGITransport
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import MCPServer
from starlette.types import ASGIApp

from app.config import get_settings
from app.mcp_server.server import build_mcp_http_app, create_mcp_server
from app.services.errors import unwrap_domain_error


@dataclass
class MCPToolSpec:
    """Discovered MCP tool definition normalized for OpenAI-compatible tool calling."""

    name: str
    description: str
    openai_tool: dict[str, Any]
    required_fields: frozenset[str]


@dataclass
class MCPToolCallOutcome:
    """Parsed outcome of an MCP `tools/call` invocation."""

    tool_name: str
    arguments: dict[str, Any]
    is_error: bool
    error_code: str | None
    duration_ms: int
    summary: str
    structured_result: dict[str, Any] | None
    llm_content: str


def _normalize_schema_node(node: Any) -> dict[str, Any]:
    """Recursively normalize a JSON Schema node for broad OpenAI/Gemini/Groq compatibility."""
    if not isinstance(node, dict):
        return {}

    # Unwrap nullable `anyOf: [<branch>, {"type": "null"}]` produced by Pydantic optional fields
    any_of = node.get("anyOf")
    if isinstance(any_of, list):
        non_null = [
            branch
            for branch in any_of
            if not (isinstance(branch, dict) and branch.get("type") == "null")
        ]
        has_null = len(non_null) < len(any_of)
        if has_null and len(non_null) == 1 and isinstance(non_null[0], dict):
            merged: dict[str, Any] = dict(non_null[0])
            for key, val in node.items():
                if key in {"anyOf", "default", "title"}:
                    continue
                merged.setdefault(key, val)
            if node.get("default") is not None and "default" in node:
                merged["default"] = node["default"]
            return _normalize_schema_node(merged)

    cleaned: dict[str, Any] = {}
    for key, val in node.items():
        if key == "title":
            continue
        if key == "default" and val is None:
            continue
        if key == "properties" and isinstance(val, dict):
            req_set = set(node.get("required") or [])
            props_out: dict[str, Any] = {}
            for prop_name, prop_schema in val.items():
                norm_prop = _normalize_schema_node(prop_schema)
                if prop_name not in req_set and norm_prop.get("default") is None:
                    norm_prop.pop("default", None)
                props_out[prop_name] = norm_prop
            cleaned["properties"] = props_out
        elif key == "items" and isinstance(val, dict):
            cleaned["items"] = _normalize_schema_node(val)
        else:
            cleaned[key] = val

    return cleaned


def normalize_mcp_schema_for_openai(input_schema: dict[str, Any] | None) -> dict[str, Any]:
    """Convert an MCP `Tool.input_schema` into clean OpenAI function parameters."""
    if not input_schema or not isinstance(input_schema, dict):
        return {"type": "object", "properties": {}}

    normalized = _normalize_schema_node(input_schema)
    normalized.setdefault("type", "object")
    normalized.setdefault("properties", {})
    if "required" in normalized and not normalized["required"]:
        normalized.pop("required", None)
    return normalized


def clean_tool_arguments(
    raw_args: dict[str, Any] | None, required_fields: frozenset[str]
) -> dict[str, Any]:
    """Strip explicit None values for non-required fields emitted by some LLM providers."""
    if not raw_args or not isinstance(raw_args, dict):
        return {}
    return {
        key: value
        for key, value in raw_args.items()
        if value is not None or key in required_fields
    }


def _extract_tool_error_payload(raw_text: str) -> tuple[str | None, str, dict[str, Any]]:
    """Parse structured JSON inside MCP `ToolError` strings when present."""
    json_start = raw_text.find("{")
    if json_start != -1:
        try:
            parsed = json.loads(raw_text[json_start:])
            if isinstance(parsed, dict):
                code = str(parsed.get("code")) if parsed.get("code") else "TOOL_ERROR"
                detail = str(parsed.get("detail") or raw_text)
                return code, detail, parsed
        except json.JSONDecodeError:
            pass
    return "TOOL_ERROR", raw_text.strip() or "MCP tool execution failed.", {
        "error": True,
        "code": "TOOL_ERROR",
        "detail": raw_text.strip(),
    }


def _compact_dish_for_llm(dish: dict[str, Any]) -> dict[str, Any]:
    """Keep only decision-relevant dish fields in Genie's LLM context window."""
    return {
        "id": dish.get("id"),
        "name": dish.get("name"),
        "price": dish.get("price"),
        "eta_minutes": dish.get("eta_minutes"),
        "spice_level": dish.get("spice_level"),
        "veg_type": dish.get("veg_type"),
        "jain_friendly": dish.get("jain_friendly"),
        "allergens": dish.get("allergens") or [],
        "rating": dish.get("rating"),
        "safe_for_user": dish.get("safe_for_user", True),
    }


def _serialize_result_for_llm(tool_name: str, result_dict: dict[str, Any]) -> str:
    """Serialize MCP tool results compactly for LLM context without altering structured_result."""
    if tool_name == "search_restaurants":
        compact_rests: list[dict[str, Any]] = []
        for rest in (result_dict.get("restaurants") or [])[:6]:
            if not isinstance(rest, dict):
                continue
            compact_rests.append(
                {
                    "id": rest.get("id"),
                    "name": rest.get("name"),
                    "cuisine": rest.get("cuisine"),
                    "rating": rest.get("rating"),
                    "is_open": rest.get("is_open"),
                    "estimated_eta_minutes": rest.get("estimated_eta_minutes"),
                    "description": rest.get("description"),
                    "matching_dishes": [
                        _compact_dish_for_llm(d)
                        for d in (rest.get("matching_dishes") or [])[:3]
                        if isinstance(d, dict)
                    ],
                }
            )
        payload = {
            "city": result_dict.get("city"),
            "total_results": result_dict.get("total_results", len(compact_rests)),
            "restaurants": compact_rests,
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    if tool_name == "get_menu":
        rest = result_dict.get("restaurant") or {}
        dishes = [
            _compact_dish_for_llm(d)
            for d in (result_dict.get("dishes") or [])[:15]
            if isinstance(d, dict)
        ]
        payload = {
            "restaurant": {
                "id": rest.get("id"),
                "name": rest.get("name"),
                "cuisine": rest.get("cuisine"),
                "is_open": rest.get("is_open"),
                "estimated_eta_minutes": rest.get("estimated_eta_minutes"),
                "description": rest.get("description"),
            },
            "total_dishes": result_dict.get("total_dishes", len(dishes)),
            "safe_dishes_count": result_dict.get("safe_dishes_count", len(dishes)),
            "closed_warning": result_dict.get("closed_warning"),
            "dishes": dishes,
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    return json.dumps(result_dict, ensure_ascii=False, separators=(",", ":"))


def summarize_mcp_tool_result(
    tool_name: str,
    *,
    is_error: bool,
    error_code: str | None,
    error_detail: str | None,
    structured: dict[str, Any] | None,
) -> str:
    """Create a concise, human-readable 1-line summary for the G1 tool trace UI."""
    if is_error:
        prefix = f"Blocked ({error_code})" if error_code else "Tool error"
        detail = (error_detail or "Request rejected.").strip()
        return f"{prefix}: {detail}"

    data = structured or {}
    if tool_name == "search_restaurants":
        count = data.get("total_results", len(data.get("restaurants", [])))
        city = data.get("city", "")
        suffix = f" in {city}" if city else ""
        return f"Found {count} matching open restaurant{'s' if count != 1 else ''}{suffix}"

    if tool_name == "get_menu":
        rest = data.get("restaurant") or {}
        r_name = rest.get("name") or rest.get("id") or "restaurant"
        total = data.get("total_dishes", len(data.get("dishes", [])))
        safe = data.get("safe_dishes_count", total)
        return f"Loaded {total} dishes from {r_name} ({safe} safe for your profile)"

    if tool_name in {"add_to_cart", "view_cart"}:
        item_count = data.get("item_count", 0)
        if item_count == 0:
            return "Cart is empty"
        subtotal = data.get("subtotal", 0)
        r_name = data.get("restaurant_name") or data.get("restaurant_id") or ""
        from_txt = f" from {r_name}" if r_name else ""
        return f"Cart: {item_count} item{'s' if item_count != 1 else ''}{from_txt} · ₹{subtotal}"

    if tool_name == "preview_order":
        total = data.get("total_amount", 0)
        eta = data.get("eta_minutes", "?")
        hv = " · >₹2,000 2-step confirm" if data.get("requires_high_value_confirm") else ""
        return f"Preview ready · ₹{total} · ETA {eta} min{hv}"

    if tool_name == "place_order":
        oid = data.get("id", "Order")
        total = data.get("total_amount", 0)
        return f"Placed {oid} · ₹{total} · Status {data.get('status', 'PLACED')}"

    if tool_name == "track_order":
        oid = data.get("id", "Order")
        status = data.get("status", "UNKNOWN")
        return f"{oid} is currently {status} ({data.get('progress_percent', 0)}%)"

    if tool_name == "cancel_order":
        oid = data.get("id", "Order")
        return f"Cancelled {oid}"

    return f"Completed {tool_name}"


class MCPToolBridge:
    """Active per-user MCP ClientSession wrapper exposing OpenAI tool schemas and execution."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self._specs: dict[str, MCPToolSpec] = {}
        self._ordered_names: list[str] = []

    async def discover_tools(self) -> list[dict[str, Any]]:
        """Call MCP `tools/list` and cache normalized OpenAI function definitions."""
        listed = await self._session.list_tools()
        self._specs.clear()
        self._ordered_names.clear()

        for tool in listed.tools:
            raw_schema = getattr(tool, "input_schema", None)
            if raw_schema is None:
                dumped = tool.model_dump(by_alias=True, exclude_none=True)
                raw_schema = dumped.get("inputSchema")
            params = normalize_mcp_schema_for_openai(raw_schema)
            required = frozenset(params.get("required") or [])
            description = (tool.description or f"Invoke {tool.name}").strip()
            openai_tool = {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": description,
                    "parameters": params,
                },
            }
            self._specs[tool.name] = MCPToolSpec(
                name=tool.name,
                description=description,
                openai_tool=openai_tool,
                required_fields=required,
            )
            self._ordered_names.append(tool.name)

        return self.list_openai_tools()

    def list_openai_tools(self) -> list[dict[str, Any]]:
        return [self._specs[name].openai_tool for name in self._ordered_names]

    async def call_tool(
        self, name: str, raw_arguments: dict[str, Any] | None
    ) -> MCPToolCallOutcome:
        """Execute an MCP tool call over Streamable HTTP and parse structured results."""
        spec = self._specs.get(name)
        if spec is None:
            err_payload = {
                "error": True,
                "code": "UNKNOWN_TOOL",
                "detail": f"Unknown MCP tool '{name}'.",
            }
            return MCPToolCallOutcome(
                tool_name=name,
                arguments=raw_arguments or {},
                is_error=True,
                error_code="UNKNOWN_TOOL",
                duration_ms=0,
                summary=f"Unknown tool: {name}",
                structured_result=err_payload,
                llm_content=json.dumps(err_payload, ensure_ascii=False),
            )

        cleaned_args = clean_tool_arguments(raw_arguments, spec.required_fields)
        started = time.perf_counter()
        call_result = await self._session.call_tool(name, cleaned_args)
        duration_ms = max(1, round((time.perf_counter() - started) * 1000))

        dumped = call_result.model_dump(by_alias=True, exclude_none=True)
        is_error = bool(dumped.get("isError", False))
        structured = dumped.get("structuredContent")
        content_blocks = dumped.get("content") or []
        first_text = ""
        for block in content_blocks:
            if isinstance(block, dict) and block.get("type") == "text":
                first_text = str(block.get("text") or "")
                break

        if is_error:
            err_code, err_detail, err_dict = _extract_tool_error_payload(first_text)
            summary = summarize_mcp_tool_result(
                name,
                is_error=True,
                error_code=err_code,
                error_detail=err_detail,
                structured=err_dict,
            )
            return MCPToolCallOutcome(
                tool_name=name,
                arguments=cleaned_args,
                is_error=True,
                error_code=err_code,
                duration_ms=duration_ms,
                summary=summary,
                structured_result=err_dict,
                llm_content=json.dumps(err_dict, ensure_ascii=False),
            )

        if not isinstance(structured, dict) and first_text:
            try:
                maybe_dict = json.loads(first_text)
                if isinstance(maybe_dict, dict):
                    structured = maybe_dict
            except json.JSONDecodeError:
                structured = {"text": first_text}

        result_dict = structured if isinstance(structured, dict) else {}
        summary = summarize_mcp_tool_result(
            name,
            is_error=False,
            error_code=None,
            error_detail=None,
            structured=result_dict,
        )
        return MCPToolCallOutcome(
            tool_name=name,
            arguments=cleaned_args,
            is_error=False,
            error_code=None,
            duration_ms=duration_ms,
            summary=summary,
            structured_result=result_dict,
            llm_content=_serialize_result_for_llm(name, result_dict),
        )


@asynccontextmanager
async def open_mcp_tool_bridge(
    raw_token: str,
    *,
    mcp_asgi_app: ASGIApp | None = None,
    mcp_server: MCPServer | None = None,
) -> AsyncIterator[MCPToolBridge]:
    """Open an authenticated MCP ClientSession against `/mcp` (in-process ASGI or remote URL)."""
    settings = get_settings()
    headers = {"Authorization": f"Bearer {raw_token}"}
    remote_url = settings.mcp_server_url.strip()

    try:
        async with AsyncExitStack() as stack:
            if remote_url:
                http_client = await stack.enter_async_context(
                    httpx.AsyncClient(headers=headers, timeout=30.0)
                )
                target_url = remote_url
            else:
                active_asgi = mcp_asgi_app
                has_live_manager = (
                    mcp_server is not None
                    and getattr(mcp_server.session_manager, "_task_group", None) is not None
                )
                if active_asgi is None or not has_live_manager:
                    transient_server = create_mcp_server()
                    active_asgi = build_mcp_http_app(transient_server)
                    await stack.enter_async_context(transient_server.session_manager.run())

                transport = ASGITransport(app=active_asgi)
                http_client = await stack.enter_async_context(
                    httpx.AsyncClient(
                        transport=transport,
                        base_url="http://twiggy.internal",
                        headers=headers,
                        timeout=30.0,
                    )
                )
                target_url = "http://twiggy.internal/mcp"

            read_stream, write_stream = await stack.enter_async_context(
                streamable_http_client(target_url, http_client=http_client)
            )
            session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
            await session.initialize()

            bridge = MCPToolBridge(session)
            await bridge.discover_tools()
            yield bridge
    except BaseExceptionGroup as exc:
        domain_exc = unwrap_domain_error(exc)
        if domain_exc is not None:
            raise domain_exc from None
        raise
