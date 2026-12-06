"""Model-agnostic LLM access.

Select a provider with ``LLM_PROVIDER``:

* ``anthropic``  - Claude through the Anthropic Messages API (``ANTHROPIC_API_KEY``)
* ``openai``     - any OpenAI-compatible chat completions endpoint
                   (``OPENAI_API_KEY``, optional ``OPENAI_BASE_URL``)
* ``claude-cli`` - a locally authenticated Claude Code CLI (``claude -p``)
* ``auto``       - (default) anthropic if a key is set, otherwise claude-cli,
                   otherwise openai

``LLM_MODEL`` overrides the provider's default model. Only the standard library
is used, so no SDK installation is required.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

DEFAULT_MODELS = {
    "anthropic": "claude-opus-5-5",
    "claude-cli": "claude-opus-5-5",
    "openai": "gpt-5",
}


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    model: str
    seconds: float


class LLM:
    provider: str = ""

    def __init__(self, model: str | None = None):
        self.model = model or os.environ.get("LLM_MODEL") or DEFAULT_MODELS[self.provider]

    def complete(self, system: str, prompt: str, max_tokens: int = 32000) -> LLMResponse:
        last_error: Exception | None = None
        for attempt in range(3):
            start = time.time()
            try:
                text = self._complete(system, prompt, max_tokens)
                return LLMResponse(text=text, model=self.model, seconds=time.time() - start)
            except LLMError as exc:  # transient failures are retried with backoff
                last_error = exc
                time.sleep(5 * (attempt + 1))
        raise LLMError(f"{self.provider} failed after retries: {last_error}")

    def _complete(self, system: str, prompt: str, max_tokens: int) -> str:
        raise NotImplementedError

    def describe(self) -> str:
        return f"{self.provider}:{self.model}"


def _post_json(url: str, headers: dict[str, str], payload: dict, timeout: int = 900) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"content-type": "application/json", **headers}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise LLMError(f"HTTP {exc.code}: {exc.read()[:500]!r}") from exc
    except urllib.error.URLError as exc:
        raise LLMError(str(exc)) from exc


class AnthropicLLM(LLM):
    provider = "anthropic"

    def _complete(self, system: str, prompt: str, max_tokens: int) -> str:
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        data = _post_json(
            os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com") + "/v1/messages",
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "max_tokens": max_tokens,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        return "".join(block.get("text", "") for block in data.get("content", []))


class OpenAILLM(LLM):
    provider = "openai"

    def _complete(self, system: str, prompt: str, max_tokens: int) -> str:
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise LLMError("OPENAI_API_KEY is not set")
        base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        data = _post_json(
            base + "/chat/completions",
            {"authorization": f"Bearer {key}"},
            {
                "model": self.model,
                "max_completion_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            },
        )
        return data["choices"][0]["message"]["content"]


class ClaudeCLILLM(LLM):
    """Uses ``claude -p`` with all tools disabled, as a plain text completion."""

    provider = "claude-cli"

    def _complete(self, system: str, prompt: str, max_tokens: int) -> str:
        exe = shutil.which("claude")
        if not exe:
            raise LLMError("claude CLI not found on PATH")
        cmd = [
            exe, "-p",
            "--output-format", "text",
            "--model", self.model,
            "--tools", "",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--system-prompt", system,
        ]
        # run from an empty directory so no project context leaks into the call
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True, cwd=tmp, timeout=1800
            )
        if proc.returncode != 0 or not proc.stdout.strip():
            raise LLMError(f"claude CLI exit {proc.returncode}: {proc.stderr[-500:]}")
        return proc.stdout


PROVIDERS = {cls.provider: cls for cls in (AnthropicLLM, OpenAILLM, ClaudeCLILLM)}


def get_llm(provider: str | None = None, model: str | None = None) -> LLM:
    provider = provider or os.environ.get("LLM_PROVIDER", "auto")
    if provider == "auto":
        if os.environ.get("ANTHROPIC_API_KEY"):
            provider = "anthropic"
        elif shutil.which("claude"):
            provider = "claude-cli"
        elif os.environ.get("OPENAI_API_KEY"):
            provider = "openai"
        else:
            raise LLMError(
                "No LLM provider available: set ANTHROPIC_API_KEY or OPENAI_API_KEY, "
                "or install the Claude Code CLI"
            )
    if provider not in PROVIDERS:
        raise LLMError(f"Unknown LLM_PROVIDER {provider!r}; choose from {sorted(PROVIDERS)}")
    return PROVIDERS[provider](model)
