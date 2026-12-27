"""Async streaming OpenAI-compatible LLM client (Gemini, Groq, OpenRouter)."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI

from app.config import get_settings
from app.services.errors import DomainError

logger = logging.getLogger(__name__)

GEMINI_FALLBACK_MODELS: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
)


def _normalize_model_name(model: str, base_url: str) -> str:
    cleaned = model.strip()
    if "generativelanguage.googleapis.com" in base_url and cleaned.startswith("models/"):
        return cleaned[len("models/") :]
    return cleaned


def _extract_upstream_error_message(exc: APIStatusError) -> str:
    """Extract readable message from both dict and Google list-shaped JSON error bodies."""
    body = getattr(exc, "body", None)
    if isinstance(body, list) and body:
        first = body[0]
        if isinstance(first, dict):
            err_obj = first.get("error")
            if isinstance(err_obj, dict) and isinstance(err_obj.get("message"), str):
                return err_obj["message"]
    elif isinstance(body, dict):
        err_obj = body.get("error")
        if isinstance(err_obj, dict) and isinstance(err_obj.get("message"), str):
            return err_obj["message"]
    return str(exc.message)


@dataclass
class LLMTextDelta:
    """Single incremental text token emitted by the streaming LLM."""

    delta: str


@dataclass
class LLMStepComplete:
    """Completed single LLM generation step (either final prose or tool calls)."""

    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    finish_reason: str | None = None


LLMStreamItem = LLMTextDelta | LLMStepComplete


class LLMStreamClient(Protocol):
    """Protocol implemented by both OpenAICompatibleLLMClient and deterministic test doubles."""

    def stream_step(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamItem]: ...


class OpenAICompatibleLLMClient:
    """Streaming tool-calling adapter over `openai.AsyncOpenAI`."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = (api_key if api_key is not None else settings.llm_api_key).strip()
        self._base_url = (base_url if base_url is not None else settings.llm_base_url).strip()
        raw_model = model if model is not None else settings.llm_model
        self._model = _normalize_model_name(raw_model, self._base_url)
        self._temperature = (
            temperature if temperature is not None else settings.llm_temperature
        )
        self._client: AsyncOpenAI | None = None

    @property
    def _is_gemini_endpoint(self) -> bool:
        return "generativelanguage.googleapis.com" in self._base_url

    def _get_client(self) -> AsyncOpenAI:
        if not self._api_key:
            raise DomainError(
                "LLM_API_KEY is not configured. Add your Gemini, Groq, or OpenRouter API key "
                "to .env to chat with Genie.",
                code="LLM_NOT_CONFIGURED",
                status_code=503,
            )
        if self._client is None:
            http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(60.0, connect=15.0),
                limits=httpx.Limits(
                    max_connections=20,
                    max_keepalive_connections=4,
                    keepalive_expiry=15.0,
                ),
            )
            kwargs: dict[str, Any] = {
                "api_key": self._api_key,
                "max_retries": 2,
                "timeout": 60.0,
                "http_client": http_client,
            }
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = AsyncOpenAI(**kwargs)
        return self._client

    async def _reset_client(self) -> None:
        """Close and drop a poisoned/stale AsyncOpenAI HTTP pool so the next call gets fresh sockets."""
        old = self._client
        self._client = None
        if old is not None:
            try:
                await old.close()
            except Exception:  # noqa: BLE001
                logger.debug("Ignoring error while closing stale AsyncOpenAI client.")

    async def _open_stream_for_model(
        self,
        client: AsyncOpenAI,
        model_name: str,
        base_kwargs: dict[str, Any],
    ) -> Any:
        req_kwargs = {**base_kwargs, "model": model_name}
        try:
            return await client.chat.completions.create(**req_kwargs)
        except APIStatusError as exc:
            detail_lower = _extract_upstream_error_message(exc).lower()
            if exc.status_code == 400 and "stream_options" in detail_lower:
                req_kwargs.pop("stream_options", None)
                return await client.chat.completions.create(**req_kwargs)
            raise

    async def stream_step(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamItem]:
        base_kwargs: dict[str, Any] = {
            "messages": messages,
            "temperature": self._temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            base_kwargs["tools"] = tools
            base_kwargs["tool_choice"] = "auto"

        content_parts: list[str] = []
        tool_acc: dict[int, dict[str, Any]] = {}
        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0
        finish_reason: str | None = None

        for stream_attempt in range(2):
            client = self._get_client()
            stream = None
            try:
                stream = await self._open_stream_for_model(client, self._model, base_kwargs)
            except (
                APIConnectionError,
                APITimeoutError,
                httpx.TransportError,
                httpx.TimeoutException,
            ) as first_conn_exc:
                await self._reset_client()
                if stream_attempt == 0:
                    logger.warning(
                        "LLM connection error on cached pool (%s); resetting HTTP client and retrying once.",
                        first_conn_exc,
                    )
                    await asyncio.sleep(1.0)
                    continue
                raise DomainError(
                    f"Transient connection error reaching LLM provider: {first_conn_exc}",
                    code="LLM_CONNECTION_ERROR",
                    status_code=503,
                ) from first_conn_exc
            except APIStatusError as exc:
                # Transparent fallback if a Gemini model was retired (404) or overloaded (503)
                if self._is_gemini_endpoint and exc.status_code in {404, 503}:
                    last_exc: APIStatusError = exc
                    for candidate in GEMINI_FALLBACK_MODELS:
                        if candidate == self._model:
                            continue
                        try:
                            stream = await self._open_stream_for_model(
                                client, candidate, base_kwargs
                            )
                            logger.warning(
                                "Gemini model '%s' returned %s; automatically switched to '%s'.",
                                self._model,
                                exc.status_code,
                                candidate,
                            )
                            self._model = candidate
                            break
                        except APIStatusError as retry_exc:
                            last_exc = retry_exc
                        except (
                            APIConnectionError,
                            APITimeoutError,
                            httpx.TransportError,
                            httpx.TimeoutException,
                        ) as retry_conn_exc:
                            await self._reset_client()
                            raise DomainError(
                                f"Transient connection error reaching LLM provider: {retry_conn_exc}",
                                code="LLM_CONNECTION_ERROR",
                                status_code=503,
                            ) from retry_conn_exc
                    if stream is None:
                        msg = _extract_upstream_error_message(last_exc)
                        status_out = 429 if last_exc.status_code == 429 else 502
                        raise DomainError(
                            f"LLM provider error ({last_exc.status_code}): {msg}",
                            code="LLM_UPSTREAM_ERROR",
                            status_code=status_out,
                        ) from last_exc
                else:
                    msg = _extract_upstream_error_message(exc)
                    status_out = 429 if exc.status_code == 429 else 502
                    raise DomainError(
                        f"LLM provider error ({exc.status_code}): {msg}",
                        code="LLM_UPSTREAM_ERROR",
                        status_code=status_out,
                    ) from exc

            content_parts: list[str] = []
            tool_acc: dict[int, dict[str, Any]] = {}
            prompt_tokens = 0
            completion_tokens = 0
            total_tokens = 0
            finish_reason = None

            try:
                async for chunk in stream:
                    usage = getattr(chunk, "usage", None)
                    if usage is not None:
                        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or prompt_tokens)
                        completion_tokens = int(
                            getattr(usage, "completion_tokens", 0) or completion_tokens
                        )
                        total_tokens = int(getattr(usage, "total_tokens", 0) or total_tokens)

                    choices = getattr(chunk, "choices", None) or []
                    if not choices:
                        continue

                    chunk_finish = getattr(choices[0], "finish_reason", None)
                    if chunk_finish:
                        finish_reason = str(chunk_finish)

                    delta = choices[0].delta
                    if delta is None:
                        continue

                    text_piece = getattr(delta, "content", None)
                    if text_piece:
                        content_parts.append(text_piece)
                        yield LLMTextDelta(delta=text_piece)

                    tc_deltas = getattr(delta, "tool_calls", None) or []
                    for tc in tc_deltas:
                        idx = int(getattr(tc, "index", 0) or 0)
                        entry = tool_acc.get(idx)
                        if entry is None:
                            entry = {
                                "id": getattr(tc, "id", None) or f"call_{idx}",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            }
                            tool_acc[idx] = entry
                        elif getattr(tc, "id", None):
                            entry["id"] = tc.id

                        fn = getattr(tc, "function", None)
                        if fn is not None:
                            if getattr(fn, "name", None):
                                entry["function"]["name"] += fn.name
                            if getattr(fn, "arguments", None):
                                entry["function"]["arguments"] += fn.arguments

                        # Preserve Gemini thinking signatures (`extra_content`) across tool steps
                        extra = getattr(tc, "model_extra", None)
                        if isinstance(extra, dict) and "extra_content" in extra:
                            entry["extra_content"] = extra["extra_content"]
                break
            except (
                APIConnectionError,
                APITimeoutError,
                httpx.TransportError,
                httpx.TimeoutException,
            ) as stream_exc:
                await self._reset_client()
                if stream_attempt == 0 and not content_parts and not tool_acc:
                    logger.warning(
                        "LLM mid-stream connection drop before first chunk (%s); "
                        "resetting HTTP client and retrying once.",
                        stream_exc,
                    )
                    await asyncio.sleep(1.0)
                    continue
                raise DomainError(
                    f"Transient connection error during LLM stream: {stream_exc}",
                    code="LLM_CONNECTION_ERROR",
                    status_code=503,
                ) from stream_exc

        ordered_tool_calls: list[dict[str, Any]] = []
        for idx in sorted(tool_acc.keys()):
            tc_item = tool_acc[idx]
            raw_args = tc_item["function"]["arguments"].strip()
            if not raw_args:
                tc_item["function"]["arguments"] = "{}"
            else:
                try:
                    json.loads(raw_args)
                except json.JSONDecodeError:
                    pass
            ordered_tool_calls.append(tc_item)

        if total_tokens == 0 and (prompt_tokens or completion_tokens):
            total_tokens = prompt_tokens + completion_tokens

        yield LLMStepComplete(
            content="".join(content_parts),
            tool_calls=ordered_tool_calls,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason=finish_reason,
        )

    async def complete_json(
        self,
        *,
        messages: list[dict[str, Any]],
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """Run a non-streaming structured JSON completion (used by Gemini profile extraction)."""
        base_kwargs: dict[str, Any] = {
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }

        async def _call_model(client: AsyncOpenAI, model_name: str) -> Any:
            req_kwargs = {**base_kwargs, "model": model_name}
            try:
                return await client.chat.completions.create(**req_kwargs)
            except APIStatusError as exc:
                detail_lower = _extract_upstream_error_message(exc).lower()
                if exc.status_code == 400 and "response_format" in detail_lower:
                    req_kwargs.pop("response_format", None)
                    return await client.chat.completions.create(**req_kwargs)
                raise

        response = None
        for attempt in range(2):
            client = self._get_client()
            try:
                response = await _call_model(client, self._model)
                break
            except (
                APIConnectionError,
                APITimeoutError,
                httpx.TransportError,
                httpx.TimeoutException,
            ) as conn_exc:
                await self._reset_client()
                if attempt == 0:
                    await asyncio.sleep(0.5)
                    continue
                raise DomainError(
                    f"Transient connection error reaching LLM provider: {conn_exc}",
                    code="LLM_CONNECTION_ERROR",
                    status_code=503,
                ) from conn_exc
            except APIStatusError as exc:
                if self._is_gemini_endpoint and exc.status_code in {404, 503}:
                    last_exc: APIStatusError = exc
                    for candidate in GEMINI_FALLBACK_MODELS:
                        if candidate == self._model:
                            continue
                        try:
                            response = await _call_model(client, candidate)
                            self._model = candidate
                            break
                        except APIStatusError as retry_exc:
                            last_exc = retry_exc
                    if response is not None:
                        break
                    msg = _extract_upstream_error_message(last_exc)
                    raise DomainError(
                        f"LLM provider error ({last_exc.status_code}): {msg}",
                        code="LLM_UPSTREAM_ERROR",
                        status_code=429 if last_exc.status_code == 429 else 502,
                    ) from last_exc
                msg = _extract_upstream_error_message(exc)
                raise DomainError(
                    f"LLM provider error ({exc.status_code}): {msg}",
                    code="LLM_UPSTREAM_ERROR",
                    status_code=429 if exc.status_code == 429 else 502,
                ) from exc

        choices = getattr(response, "choices", None) or []
        raw_content = ""
        if choices and getattr(choices[0], "message", None) is not None:
            raw_content = str(getattr(choices[0].message, "content", "") or "").strip()

        if raw_content.startswith("```"):
            lines = raw_content.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            raw_content = "\n".join(lines).strip()

        start_idx = raw_content.find("{")
        end_idx = raw_content.rfind("}")
        if start_idx != -1 and end_idx > start_idx:
            raw_content = raw_content[start_idx : end_idx + 1]

        try:
            parsed = json.loads(raw_content)
        except json.JSONDecodeError as exc:
            raise DomainError(
                "Gemini returned an unreadable profile extraction response.",
                code="LLM_INVALID_JSON",
                status_code=502,
            ) from exc

        if not isinstance(parsed, dict):
            raise DomainError(
                "Gemini returned a non-object profile extraction response.",
                code="LLM_INVALID_JSON",
                status_code=502,
            )
        return parsed
