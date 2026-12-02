"""The connection to a language model. Off unless configured.

    ORG_ATLAS_AI_PROVIDER   anthropic | openai        (unset or "none": no AI features)
    ORG_ATLAS_AI_MODEL      the model's name, as the provider spells it. No default: models change.
    ORG_ATLAS_AI_KEY        the API key (not needed for a local server such as Ollama)
    ORG_ATLAS_AI_BASE_URL   openai only. Default https://api.openai.com/v1. Any server that speaks
                            the same chat-completions API works: Ollama is http://localhost:11434/v1
                            (http://host.docker.internal:11434/v1 from inside Docker).
    ORG_ATLAS_AI_ANTHROPIC_VERSION   anthropic only. Default 2026-10-21.

Plain HTTP, no vendor SDK. Everything the rest of the code needs is `complete_json`.
Model output is untrusted text: callers validate it and never act on it directly.
"""
import json
import os
import re

import httpx

TIMEOUT_SECONDS = 90
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
OPENAI_URL = "https://api.openai.com/v1"


class AIUnavailable(Exception):
    """No model is configured, or the call failed. The message is safe to show an administrator."""


def config() -> dict | None:
    provider = os.environ.get("ORG_ATLAS_AI_PROVIDER", "").strip().lower()
    if provider in ("", "none"):
        return None
    if provider not in ("anthropic", "openai"):
        raise AIUnavailable(f"ORG_ATLAS_AI_PROVIDER must be anthropic or openai, not “{provider}”.")
    model = os.environ.get("ORG_ATLAS_AI_MODEL", "").strip()
    if not model:
        raise AIUnavailable("Set ORG_ATLAS_AI_MODEL to the name of the model to use.")
    key = os.environ.get("ORG_ATLAS_AI_KEY", "").strip()
    if provider == "anthropic" and not key:
        raise AIUnavailable("Set ORG_ATLAS_AI_KEY to your API key.")
    return {
        "provider": provider,
        "model": model,
        "key": key,
        "base_url": os.environ.get("ORG_ATLAS_AI_BASE_URL", OPENAI_URL).strip().rstrip("/"),
        "anthropic_version": os.environ.get("ORG_ATLAS_AI_ANTHROPIC_VERSION", "2026-10-21").strip(),
    }


def describe() -> dict:
    """What the admin page shows. Never includes the key."""
    try:
        cfg = config()
    except AIUnavailable as problem:
        return {"configured": False, "problem": str(problem)}
    if cfg is None:
        return {"configured": False, "problem": None}
    where = "api.anthropic.com" if cfg["provider"] == "anthropic" else cfg["base_url"]
    return {"configured": True, "provider": cfg["provider"], "model": cfg["model"], "sent_to": where, "problem": None}


def _post(url: str, headers: dict, payload: dict) -> dict:
    """The one place a request leaves. Tests replace this."""
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as error:
        raise AIUnavailable(f"Could not reach the model: {error.__class__.__name__}.") from error
    if response.status_code != 200:
        raise AIUnavailable(f"The model's server answered {response.status_code}: {response.text[:200]}")
    return response.json()


def complete(system: str, user: str, max_tokens: int = 3000) -> str:
    cfg = config()
    if cfg is None:
        raise AIUnavailable("No language model is configured. Set ORG_ATLAS_AI_PROVIDER and ORG_ATLAS_AI_MODEL.")

    if cfg["provider"] == "anthropic":
        data = _post(
            ANTHROPIC_URL,
            {"Authorization": f"Bearer {cfg['key']}", "anthropic-version": cfg["anthropic_version"],
             "content-type": "application/json"},
            {"model": cfg["model"], "max_tokens": max_tokens, "system": system,
             "messages": [{"role": "user", "content": user}]},
        )
        text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
    else:
        headers = {"content-type": "application/json"}
        if cfg["key"]:
            headers["Authorization"] = f"Bearer {cfg['key']}"
        data = _post(
            f"{cfg['base_url']}/chat/completions",
            headers,
            {"model": cfg["model"], "messages": [{"role": "system", "content": system},
                                                  {"role": "user", "content": user}]},
        )
        choices = data.get("choices") or [{}]
        text = (choices[0].get("message") or {}).get("content") or ""

    if not text.strip():
        raise AIUnavailable("The model returned nothing.")
    return text


def complete_json(system: str, facts: dict, max_tokens: int = 3000) -> dict:
    """Send facts as JSON, get a JSON object back. Tolerates code fences and stray prose around it."""
    text = complete(system, json.dumps(facts, ensure_ascii=False), max_tokens)
    match = re.search(r"\{.*\}", text, flags=re.S)
    try:
        parsed = json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        parsed = None
    if not isinstance(parsed, dict):
        raise AIUnavailable("The model's answer was not the JSON that was asked for. Try again.")
    return parsed
