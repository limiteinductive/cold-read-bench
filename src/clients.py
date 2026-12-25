"""Async OpenRouter / OpenAI-compatible client with explicit retries, timeouts, and token tracking."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CompletionResult:
    status: str  # "ok" | "truncated" | "invalid"
    text: str
    finish_reason: str
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    error: str = ""
    model_used: str = ""


class LLMClient:
    def __init__(
        self,
        *,
        provider: str = "prime",
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_s: float = 120.0,
        max_attempts: int = 4,
    ) -> None:
        from pathlib import Path
        from openai import AsyncOpenAI

        resolved_url = base_url
        resolved_key = api_key
        if provider == "prime" and (not resolved_key or not resolved_url):
            cfg_path = Path.home() / ".prime" / "config.json"
            if cfg_path.exists():
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                resolved_url = resolved_url or cfg.get("inference_url", "https://api.pinference.ai/api/v1")
                resolved_key = resolved_key or os.environ.get("PRIME_API_KEY") or cfg.get("api_key", "")
        if not resolved_url:
            resolved_url = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
        if not resolved_key:
            resolved_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
        if not resolved_key:
            raise RuntimeError("Missing API key: configure ~/.prime/config.json, PRIME_API_KEY, OPENROUTER_API_KEY, or OPENAI_API_KEY")
        self._client = AsyncOpenAI(base_url=resolved_url, api_key=resolved_key, timeout=timeout_s, max_retries=0)
        self.max_attempts = max_attempts

    async def close(self) -> None:
        await self._client.close()

    async def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int = 1024,
        extra_body: dict[str, Any] | None = None,
    ) -> CompletionResult:
        last_err = ""
        for attempt in range(1, self.max_attempts + 1):
            t0 = time.perf_counter()
            try:
                kwargs: dict[str, Any] = {
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                if extra_body:
                    kwargs["extra_body"] = extra_body
                resp = await self._client.chat.completions.create(**kwargs)
                dt = time.perf_counter() - t0
                choice = resp.choices[0]
                text = (choice.message.content or "").strip()
                finish = str(choice.finish_reason or "")
                usage = getattr(resp, "usage", None)
                ptok = int(getattr(usage, "prompt_tokens", 0) or 0)
                ctok = int(getattr(usage, "completion_tokens", 0) or 0)
                used_model = str(getattr(resp, "model", model) or model)
                if not text:
                    last_err = f"empty visible text (finish={finish})"
                    if attempt < self.max_attempts:
                        await asyncio.sleep(1.5 * attempt)
                        continue
                    return CompletionResult("invalid", "", finish, ptok, ctok, round(dt, 2), last_err, used_model)
                status = "truncated" if finish == "length" else "ok"
                return CompletionResult(status, text, finish, ptok, ctok, round(dt, 2), "", used_model)
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {str(exc)[:200]}"
                if attempt < self.max_attempts:
                    await asyncio.sleep(2.0 * attempt)
        return CompletionResult("invalid", "", "error", 0, 0, 0.0, last_err, model)


def parse_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            return {}
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else {}
        except json.JSONDecodeError:
            return {}
