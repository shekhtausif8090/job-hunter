"""Tiny client for an OpenAI-compatible chat endpoint (Groq by default)."""
from __future__ import annotations

import json
import os
import urllib.request


def chat(profile: dict, prompt: str, temperature: float = 0.5) -> str | None:
    """Return the model's reply, or None when no key is set or the call fails."""
    key = os.environ.get("LLM_API_KEY") or os.environ.get("GROQ_API_KEY")
    if not key:
        return None
    cfg = profile.get("llm", {})
    base = cfg.get("base_url", "https://api.groq.com/openai/v1")
    if not base.startswith("https://"):
        return None
    payload = json.dumps({
        "model": cfg.get("model", "llama-3.3-70b-versatile"),
        "temperature": temperature,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(
        f"{base}/chat/completions", data=payload, method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:  # noqa: S310
            return json.loads(resp.read())["choices"][0]["message"]["content"].strip()
    except Exception:  # noqa: BLE001 - callers fall back to templates
        return None
