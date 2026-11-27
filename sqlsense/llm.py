"""
Minimal LLM clients (added by Dhruv Jain, not upstream). Standard library only.

OpenAICompatible works with OpenAI, Groq, Together, OpenRouter and a local
Ollama server, because they all speak the same /chat/completions API.
Anthropic talks to Claude's /v1/messages API.

Every client exposes one method: complete(system, user) -> str.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    pass


def _post(url: str, headers: dict, body: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise LLMError(f"LLM API returned {e.code}: {e.read()[:300]!r}") from None
    except urllib.error.URLError as e:
        raise LLMError(f"Could not reach LLM API: {e.reason}") from None


class OpenAICompatible:
    def __init__(self, model: str, api_key: str = "", base_url: str = "https://api.openai.com/v1",
                 timeout: float = 60):
        self.model, self.api_key, self.base_url, self.timeout = model, api_key, base_url.rstrip("/"), timeout

    def complete(self, system: str, user: str) -> str:
        headers = {"authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = _post(f"{self.base_url}/chat/completions", headers, {
            "model": self.model, "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }, self.timeout)
        return data["choices"][0]["message"]["content"]


class Anthropic:
    def __init__(self, model: str, api_key: str, timeout: float = 60):
        self.model, self.api_key, self.timeout = model, api_key, timeout

    def complete(self, system: str, user: str) -> str:
        data = _post("https://api.anthropic.com/v1/messages",
                     {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}, {
                         "model": self.model, "max_tokens": 1024, "temperature": 0,
                         "system": system, "messages": [{"role": "user", "content": user}],
                     }, self.timeout)
        return "".join(block.get("text", "") for block in data["content"])


def client_from_env():
    """Pick a client from environment variables.

    SQLSENSE_LLM=anthropic  -> ANTHROPIC_API_KEY, SQLSENSE_MODEL (default claude-haiku-5-5)
    SQLSENSE_LLM=openai     -> OPENAI_API_KEY, SQLSENSE_MODEL, optional SQLSENSE_BASE_URL
                               (e.g. https://api.groq.com/openai/v1 or http://localhost:11434/v1)
    """
    kind = os.environ.get("SQLSENSE_LLM", "openai").lower()
    model = os.environ.get("SQLSENSE_MODEL")
    if kind == "anthropic":
        return Anthropic(model or "claude-haiku-5-5", os.environ["ANTHROPIC_API_KEY"])
    return OpenAICompatible(
        model or "gpt-4o-mini",
        os.environ.get("OPENAI_API_KEY", ""),
        os.environ.get("SQLSENSE_BASE_URL", "https://api.openai.com/v1"),
    )
