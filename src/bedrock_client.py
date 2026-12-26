"""Async AWS Bedrock Converse client matching ColdReadBench's CompletionResult interface."""

from __future__ import annotations

import asyncio
import concurrent.futures
import os
import time
from typing import Any


from src.clients import CompletionResult


class BedrockClient:
    def __init__(
        self,
        *,
        profile: str | None = None,
        region: str = "us-east-1",
        max_workers: int = 16,
        max_retries: int = 5,
    ) -> None:
        import boto3
        from botocore.config import Config

        resolved_profile = profile or os.environ.get("AWS_PROFILE") or None
        self.profile = resolved_profile
        self.region = region
        self.max_retries = max_retries
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)
        sess = boto3.Session(profile_name=resolved_profile, region_name=region)
        self._rt = sess.client(
            "bedrock-runtime",
            config=Config(
                read_timeout=180,
                max_pool_connections=max_workers + 4,
                retries={"max_attempts": 5, "mode": "adaptive"},
            ),
        )

    def _call_sync(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float | None,
        max_tokens: int,
    ) -> CompletionResult:
        sys_blocks = [{"text": m["content"]} for m in messages if m["role"] == "system"]
        conv_msgs = [
            {"role": m["role"], "content": [{"text": m["content"]}]}
            for m in messages
            if m["role"] != "system"
        ]
        # Models like Opus 5.6 / Sonnet 5.6 / GPT-6.x / thinking models may reject temperature
        use_temp = (
            temperature is not None
            and not any(tag in model for tag in ("opus-5-6", "sonnet-5-6", "gpt-6", "kimi-k3", "deepseek.r1"))
        )
        inf_cfg: dict[str, Any] = {"maxTokens": max_tokens}
        if use_temp:
            inf_cfg["temperature"] = temperature

        kwargs: dict[str, Any] = {"modelId": model, "messages": conv_msgs, "inferenceConfig": inf_cfg}
        if sys_blocks:
            kwargs["system"] = sys_blocks

        t0 = time.perf_counter()
        last_err = ""
        for attempt in range(self.max_retries):
            try:
                resp = self._rt.converse(**kwargs)
                lat = round(time.perf_counter() - t0, 3)
                blocks = resp.get("output", {}).get("message", {}).get("content", [])
                text = "\n".join(b["text"] for b in blocks if isinstance(b, dict) and "text" in b).strip()
                stop_reason = resp.get("stopReason", "unknown")
                usage = resp.get("usage", {}) or {}
                pt = int(usage.get("inputTokens", 0) or 0)
                ct = int(usage.get("outputTokens", 0) or 0)
                if stop_reason == "max_tokens" and not text:
                    return CompletionResult(
                        status="truncated",
                        text="",
                        finish_reason=stop_reason,
                        prompt_tokens=pt,
                        completion_tokens=ct,
                        latency_s=lat,
                        error="empty visible text (stopReason=max_tokens)",
                        model_used=model,
                    )
                if not text:
                    return CompletionResult(
                        status="invalid",
                        text="",
                        finish_reason=stop_reason,
                        prompt_tokens=pt,
                        completion_tokens=ct,
                        latency_s=lat,
                        error=f"empty response (stopReason={stop_reason})",
                        model_used=model,
                    )
                return CompletionResult(
                    status="truncated" if stop_reason == "max_tokens" else "ok",
                    text=text,
                    finish_reason=stop_reason,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    latency_s=lat,
                    model_used=model,
                )
            except Exception as exc:
                msg = str(exc)
                if "temperature" in msg and "temperature" in kwargs["inferenceConfig"]:
                    kwargs["inferenceConfig"].pop("temperature", None)
                    continue
                last_err = f"{type(exc).__name__}: {msg[:240]}"
                if attempt + 1 < self.max_retries:
                    time.sleep(min(1.5 * (2**attempt), 20.0))
        return CompletionResult(
            status="invalid",
            text="",
            finish_reason="error",
            prompt_tokens=0,
            completion_tokens=0,
            latency_s=round(time.perf_counter() - t0, 3),
            error=last_err,
            model_used=model,
        )

    async def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int = 4096,
        response_format_json: bool = False,
    ) -> CompletionResult:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._pool,
            lambda: self._call_sync(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            ),
        )

    async def close(self) -> None:
        self._pool.shutdown(wait=False)
