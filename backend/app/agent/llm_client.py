"""Async streaming OpenAI-compatible LLM client (Gemini, Groq, OpenRouter)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from openai import APIStatusError, AsyncOpenAI

from app.config import get_settings
from app.services.errors import DomainError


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
        self._model = (model if model is not None else settings.llm_model).strip()
        self._temperature = (
            temperature if temperature is not None else settings.llm_temperature
        )
        self._client: AsyncOpenAI | None = None

    def _get_client(self) -> AsyncOpenAI:
        if not self._api_key:
            raise DomainError(
                "LLM_API_KEY is not configured. Add your Gemini, Groq, or OpenRouter API key "
                "to .env to chat with Genie.",
                code="LLM_NOT_CONFIGURED",
                status_code=503,
            )
        if self._client is None:
            kwargs: dict[str, Any] = {
                "api_key": self._api_key,
                "max_retries": 3,
                "timeout": 60.0,
            }
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = AsyncOpenAI(**kwargs)
        return self._client

    async def stream_step(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamItem]:
        client = self._get_client()
        req_kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": self._temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            req_kwargs["tools"] = tools
            req_kwargs["tool_choice"] = "auto"

        try:
            stream = await client.chat.completions.create(**req_kwargs)
        except APIStatusError as exc:
            # Fallback if an OpenAI-compatible provider does not support stream_options
            if exc.status_code == 400 and "stream_options" in str(exc.message).lower():
                req_kwargs.pop("stream_options", None)
                stream = await client.chat.completions.create(**req_kwargs)
            else:
                raise DomainError(
                    f"LLM provider error ({exc.status_code}): {exc.message}",
                    code="LLM_UPSTREAM_ERROR",
                    status_code=502,
                ) from exc

        content_parts: list[str] = []
        tool_acc: dict[int, dict[str, Any]] = {}
        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0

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

                # Preserve Gemini 2.5/3 thinking signatures (`extra_content`) across tool steps
                extra = getattr(tc, "model_extra", None)
                if isinstance(extra, dict) and "extra_content" in extra:
                    entry["extra_content"] = extra["extra_content"]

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
                    # Keep raw string if malformed; orchestrator handles JSON errors gracefully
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
        )
