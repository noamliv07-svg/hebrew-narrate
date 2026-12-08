"""Optional: ask Grok (xAI Responses API) for a first draft of a Hebrew script.

Nothing here runs unless the user passes --from-topic. Standard library only.
"""

from __future__ import annotations

import http.client
import json
import os
import urllib.error
import urllib.request
from typing import Callable

API_URL = "https://api.x.ai/v1/responses"
KEY_ENV = "XAI_API_KEY"
DEFAULT_MODEL = "grok-4.7"
WORDS_PER_SECOND = 2.3  # a calm Hebrew narration pace, about 140 words a minute
MAX_SECONDS = 180
MAX_TOPIC_CHARS = 500
MAX_OUTPUT_TOKENS = 8000  # reasoning models spend part of this before writing


class GrokError(RuntimeError):
    """Any failure while asking Grok for a draft. Messages never contain the API key."""


def api_key() -> str:
    """The key from XAI_API_KEY, or a clear error before any work starts."""
    key = os.environ.get(KEY_ENV, "").strip()
    if not key:
        raise GrokError(
            f"--from-topic needs an xAI API key in the {KEY_ENV} environment variable "
            "(create one at https://console.x.ai)."
        )
    return _checked(key)


def _checked(key: str) -> str:
    # A key with spaces or line breaks (e.g. two lines pasted from a .env file) would be
    # rejected by http.client in an error that quotes the whole header. Refuse it here.
    if any(ch.isspace() or not ch.isprintable() for ch in key):
        raise GrokError(f"The {KEY_ENV} value contains spaces or line breaks; set it to the key alone.")
    return key


def target_words(seconds: int) -> int:
    return max(10, round(seconds * WORDS_PER_SECOND))


def build_request(topic: str, tone: str = "friendly", seconds: int = 30, model: str = DEFAULT_MODEL) -> dict:
    """The JSON body sent to the Responses API."""
    topic = " ".join(topic.split())
    if not topic:
        raise GrokError("The topic is empty.")
    if len(topic) > MAX_TOPIC_CHARS:
        raise GrokError(f"The topic is longer than {MAX_TOPIC_CHARS} characters; give a short topic.")
    if not 0 < seconds <= MAX_SECONDS:
        raise GrokError(f"--seconds must be between 1 and {MAX_SECONDS}.")
    words = target_words(seconds)
    instructions = (
        "You write narration scripts in Hebrew for short videos. "
        f"Write about {words} words, to be read aloud in about {seconds} seconds. "
        f"Tone: {' '.join(tone.split())[:60]}. "
        "Return only the script itself, in Hebrew: no title, no stage directions, no emojis, "
        "no markdown, no quotation marks around it. Use short, complete sentences with normal "
        "punctuation, and write numbers as digits."
    )
    return {
        "model": model,
        "instructions": instructions,
        "input": f"Topic: {topic}",
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "store": False,
    }


def extract_text(response: object) -> str:
    """Join the output_text parts of every message in a Responses API answer."""
    if not isinstance(response, dict):
        raise GrokError("The xAI API answer has an unexpected shape.")
    status = response.get("status", "unknown")
    if status == "incomplete":
        details = response.get("incomplete_details")
        reason = details.get("reason") if isinstance(details, dict) else None
        raise GrokError(f"Grok's draft was cut off ({reason or 'no reason given'}); try a shorter --seconds.")
    parts = []
    output = response.get("output")
    for item in output if isinstance(output, list) else []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        content = item.get("content")
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and part.get("type") == "output_text" and isinstance(part.get("text"), str):
                parts.append(part["text"])
    text = "\n".join(parts).strip()
    if not text:
        raise GrokError(f"Grok returned no script text (response status: {status}).")
    return text


def _redact(message: str, key: str) -> str:
    return message.replace(key, "[XAI_API_KEY]") if key else message


def draft_script(
    topic: str,
    tone: str = "friendly",
    seconds: int = 30,
    model: str = DEFAULT_MODEL,
    key: str | None = None,
    opener: Callable | None = None,
    timeout: float = 300,
) -> str:
    """Ask Grok for a Hebrew script about the topic and return its text."""
    body = json.dumps(build_request(topic, tone, seconds, model)).encode("utf-8")
    key = _checked(key) if key else api_key()
    request = urllib.request.Request(
        API_URL,
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        # Looked up at call time, so tests can replace it.
        with (opener or urllib.request.urlopen)(request, timeout=timeout) as reply:
            data = json.loads(reply.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", "replace") if exc.fp else ""
        except (http.client.HTTPException, OSError):
            detail = ""
        # Redact before cutting, so a key split by the cut cannot slip through.
        detail = _redact(detail, key)[:300]
        raise GrokError(_redact(f"xAI API error {exc.code}: {detail or exc.reason}", key)) from None
    except urllib.error.URLError as exc:
        raise GrokError(_redact(f"Could not reach the xAI API: {exc.reason}", key)) from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise GrokError("The xAI API sent an answer that is not JSON.") from None
    except (http.client.HTTPException, OSError, ValueError) as exc:
        # e.g. a connection cut mid-answer, a timeout, or a header http.client refuses
        raise GrokError(_redact(f"The request to the xAI API failed: {type(exc).__name__}: {exc}", key)) from None
    return extract_text(data)
