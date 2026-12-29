"""Optional hosted drafts. Only send allowlisted diagnostic fields."""

import os

import httpx

from backend.app.core.config import settings

ENDPOINTS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
}


def configured():
    options = {}
    for name in ENDPOINTS:
        model = os.getenv(f"TRACEMIND_{name.upper()}_MODEL", "").strip()
        key = getattr(settings, f"{name.upper()}_API_KEY")
        if model and key and key.get_secret_value().strip():
            options[name] = model
    return options


def draft(provider, prompt):
    model = configured()[provider]
    key = getattr(settings, f"{provider.upper()}_API_KEY").get_secret_value()
    with httpx.Client(timeout=20, trust_env=False) as client:
        response = client.post(
            ENDPOINTS[provider],
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "messages": [{"role": "user", "content": prompt}]},
        )
        text = (
            response.raise_for_status()
            .json()["choices"][0]["message"]["content"]
            .strip()
        )
        if not text:
            raise ValueError("Empty output")
        return text[:700]
