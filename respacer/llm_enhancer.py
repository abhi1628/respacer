"""
llm_enhancer.py
----------------
OPTIONAL second pass. The dictionary segmenter (segmenter.py) is fast,
free, and requires no API key, but it deliberately refuses to guess on
low-confidence tokens (proper nouns, jargon). This module sends ONLY the
paragraphs that are still broken after that pass to an LLM (via Groq's
OpenAI-compatible API) for a context-aware fix.

The LLM's answer is accepted only if it differs from the input by added
spaces and nothing else. Any other edit (a changed letter, dropped word,
added quote marks or preamble) is thrown away and the local result kept,
so the LLM can never rewrite your text.

Nothing in this package makes a network call unless you pass an API key.
"""

import os
import re

from .detector import DEFAULT_MIN_LENGTH, is_protected_chunk, needs_respacing
from .segmenter import respace_text

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
# Groq retires models from time to time; override with --model or the
# RESPACER_LLM_MODEL environment variable if this one is gone.
DEFAULT_MODEL = os.environ.get("RESPACER_LLM_MODEL", "llama-3.1-8b-instant")

_SYSTEM_PROMPT = (
    "You fix missing spaces in text that was badly extracted from a PDF. "
    "Insert spaces where words have been incorrectly glued together. "
    "Do NOT change spelling, wording, punctuation, or add/remove any content. "
    "Do NOT touch URLs, emails, or code-like tokens. "
    "Return ONLY the corrected text, nothing else -- no preamble, no explanation."
)

_WS_RE = re.compile(r"\s+")
_LETTERS_RE = re.compile(r"[^\W\d_]+")


def only_spaces_added(original: str, candidate: str) -> bool:
    """True if `candidate` is `original` with extra spaces and no other change."""
    if _WS_RE.sub("", original) != _WS_RE.sub("", candidate):
        return False
    i = 0
    for ch in candidate:
        if i < len(original) and ch == original[i]:
            i += 1
        elif ch != " ":
            return False
    return i == len(original)


def _still_broken(text: str, min_length: int) -> bool:
    """Check whether a paragraph still contains an unresolved glued token."""
    for chunk in text.split():
        if is_protected_chunk(chunk):
            continue
        if any(needs_respacing(t, min_length=min_length) for t in _LETTERS_RE.findall(chunk)):
            return True
    return False


def enhance_paragraph(text: str, api_key: str, model: str = DEFAULT_MODEL, timeout: int = 30) -> str:
    """
    Send a single paragraph to Groq for a context-aware space fix and return
    the raw answer. Prefer `enhance_if_still_broken`, which also validates it.
    """
    if not api_key:
        raise ValueError("A Groq API key is required for LLM enhancement.")
    try:
        import requests
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ImportError("LLM mode needs the 'requests' package: pip install respacer[llm]") from exc

    resp = requests.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


def enhance_if_still_broken(
    text: str,
    api_key: str,
    min_length: int = DEFAULT_MIN_LENGTH,
    model: str = DEFAULT_MODEL,
) -> str:
    """
    Ask the LLM about `text` only if it still has a suspicious token, and
    return its answer only if it adds spaces and changes nothing else.
    On any network/API error, or a rejected answer, return `text` unchanged.
    """
    if not _still_broken(text, min_length):
        return text
    try:
        answer = enhance_paragraph(text, api_key=api_key, model=model)
    except Exception:  # network error, HTTP error, bad JSON: keep local result
        return text
    # Keep the paragraph's own leading/trailing whitespace.
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()) :]
    answer = lead + answer + trail
    return answer if only_spaces_added(text, answer) else text


def respace_text_with_llm(
    text: str,
    api_key: str,
    min_length: int = DEFAULT_MIN_LENGTH,
    model: str = DEFAULT_MODEL,
) -> str:
    """
    Hybrid pipeline: run the free dictionary segmenter first, and only
    fall back to the LLM for text that is still broken afterward.
    """
    fixed = respace_text(text, min_length=min_length)
    return enhance_if_still_broken(fixed, api_key, min_length=min_length, model=model)
