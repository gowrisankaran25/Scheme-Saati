"""Provider-agnostic LLM client.

The application works fully without an LLM (deterministic offline mode).  When
`LLM_PROVIDER` is configured the client talks to any OpenAI-compatible chat
completions endpoint (OpenAI, OpenRouter, Gemini's compatibility endpoint,
Ollama, vLLM...).  Failures degrade gracefully to offline reasoning.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

import requests
from flask import current_app

PROVIDER_DEFAULTS = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "ollama": "http://localhost:11434/v1",
}


@dataclass
class LLMResult:
    ok: bool
    text: str = ""
    provider: str = "offline"
    model: str = ""
    error: str | None = None
    latency_ms: int = 0
    raw: dict = field(default_factory=dict)

    def as_json(self) -> dict:
        """Best-effort extraction of a JSON object from the response."""
        text = (self.text or "").strip()
        if not text:
            return {}
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:]
        try:
            return json.loads(text)
        except ValueError:
            start, end = text.find("{"), text.rfind("}")
            if start != -1 and end > start:
                try:
                    return json.loads(text[start : end + 1])
                except ValueError:
                    return {}
            return {}


class LLMClient:
    def __init__(self, config=None) -> None:
        cfg = config or (current_app.config if current_app else {})
        self.provider = str(cfg.get("LLM_PROVIDER", "none") or "none").lower()
        self.api_key = cfg.get("LLM_API_KEY", "") or ""
        self.model = cfg.get("LLM_MODEL", "gpt-4o-mini")
        self.base_url = (cfg.get("LLM_BASE_URL") or PROVIDER_DEFAULTS.get(self.provider, "")).rstrip("/")
        self.timeout = int(cfg.get("LLM_TIMEOUT", 25))
        self.temperature = float(cfg.get("LLM_TEMPERATURE", 0.2))

    @property
    def available(self) -> bool:
        if self.provider in {"none", ""}:
            return False
        if not self.base_url:
            return False
        if self.provider != "ollama" and not self.api_key:
            return False
        return True

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}" if self.available else "offline"

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        max_tokens: int = 900,
        timeout: int | None = None,
    ) -> LLMResult:
        if not self.available:
            return LLMResult(ok=False, provider="offline", error="LLM provider not configured")

        payload = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.provider == "openrouter":
            headers["HTTP-Referer"] = "https://scheme-saathi.local"
            headers["X-Title"] = "Scheme Saathi"

        started = time.perf_counter()
        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
                timeout=timeout or self.timeout,
            )
            latency = int((time.perf_counter() - started) * 1000)
            if response.status_code >= 400:
                snippet = response.text[:300]
                current_app.logger.warning(
                    "LLM request failed (%s): %s", response.status_code, snippet
                )
                return LLMResult(
                    ok=False,
                    provider=self.provider,
                    model=self.model,
                    error=f"HTTP {response.status_code}",
                    latency_ms=latency,
                )
            data = response.json()
            content = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
            )
            return LLMResult(
                ok=bool(content),
                text=content or "",
                provider=self.provider,
                model=self.model,
                latency_ms=latency,
                raw=data,
            )
        except requests.Timeout:
            return LLMResult(
                ok=False,
                provider=self.provider,
                model=self.model,
                error="timeout",
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
        except Exception as exc:  # noqa: BLE001 - network errors must not crash the app
            current_app.logger.warning("LLM request error: %s", exc)
            return LLMResult(
                ok=False,
                provider=self.provider,
                model=self.model,
                error=str(exc)[:200],
                latency_ms=int((time.perf_counter() - started) * 1000),
            )


def get_llm_client() -> LLMClient:
    client = current_app.extensions.get("llm_client")
    if client is None:
        client = LLMClient()
        current_app.extensions["llm_client"] = client
    return client
