"""
segmenter.py
------------
Dictionary/frequency-based word segmentation (via wordninja's Viterbi
algorithm) with a confidence gate, plus casing restoration.

This is the fast, free, no-API-key path. It's intentionally conservative:
low-confidence splits are left untouched rather than guessed at, so the
LLM enhancer (optional) can take a second pass at just those tokens.

Pipeline for one paragraph:
  1. Split the text on whitespace into chunks. Chunks that are URLs, emails,
     domains, paths or code identifiers are copied through unchanged.
  2. Split every other chunk into letter runs and punctuation.
  3. For each letter run long enough to be suspicious, use the capital
     letters as free word boundaries ("TheUniversityofCambridge" ->
     "The" / "Universityof" / "Cambridge"), then let wordninja split
     whatever is still glued inside each part.
  4. Every proposed split goes through a confidence gate; anything
     doubtful is left as it was.
"""

import math
import re

import wordninja

from .detector import DEFAULT_MIN_LENGTH, is_protected_chunk, needs_respacing, segmentation_confidence

_CHUNK_RE = re.compile(r"(\s+)")
# Letters and digits stay together, so "Section3Overview" is one (code-like) piece
# and "naïveimplementation" is one (non-ASCII, skipped) piece.
_PIECE_RE = re.compile(r"([^\W_]+)")

MIN_CONFIDENCE = 0.55

# Words ranked below this in wordninja's frequency list count as "rare".
# A short split that relies on one is usually a name cut in half
# ('Abhishek' -> 'Abhi shek').
MAX_WORD_RANK = 60000

# Mixed-case words that are written as one word and must not be split on
# their capital letters.
KNOWN_CAMEL_WORDS = {
    "javascript",
    "typescript",
    "coffeescript",
    "github",
    "gitlab",
    "bitbucket",
    "youtube",
    "linkedin",
    "facebook",
    "powerpoint",
    "sharepoint",
    "onedrive",
    "dropbox",
    "iphone",
    "ipad",
    "macbook",
    "macos",
    "ios",
    "whatsapp",
    "paypal",
    "devops",
    "mlops",
    "openai",
    "pytorch",
    "tensorflow",
    "postgresql",
    "mysql",
    "mongodb",
    "nodejs",
    "phd",
    "mcdonald",
    "mcdonalds",
    "ebay",
    "wordpress",
    "playstation",
    "bigquery",
    "chatgpt",
    "deepmind",
}

# Two-word splits like 'counter intuitively' or 'over simplification' are
# usually one real word missing from the dictionary.
_BOUND_PREFIXES = {
    "anti",
    "counter",
    "hyper",
    "inter",
    "intra",
    "micro",
    "multi",
    "non",
    "over",
    "post",
    "pre",
    "pseudo",
    "semi",
    "sub",
    "super",
    "trans",
    "ultra",
    "un",
    "under",
    "re",
}
_DERIVED_SUFFIXES = ("ly", "ness", "ity", "ities", "ism", "isms", "ization", "isation", "izations")

_MODEL = wordninja.DEFAULT_LANGUAGE_MODEL
_LOG_N = math.log(len(_MODEL._wordcost))


def _word_rank(word: str) -> float:
    cost = _MODEL._wordcost.get(word.lower())
    if cost is None:
        return float("inf")
    return math.exp(cost) / _LOG_N


def _restore_casing(original: str, words: list) -> list:
    """Cut `original` at the same positions wordninja cut its lowercase copy."""
    result = []
    pos = 0
    for w in words:
        result.append(original[pos : pos + len(w)])
        pos += len(w)
    return result


def _split_plain(part: str) -> list:
    """
    Split a single-case run (e.g. 'thisisaparagraph', 'Universityof',
    'THISISAHEADING'). Returns [part] unchanged when not confident.
    """
    raw = wordninja.split(part)
    if len(raw) < 2:
        return [part]
    if segmentation_confidence(part, raw) < MIN_CONFIDENCE:
        return [part]
    # Rare words are fine inside a long, clearly glued run ('formatter',
    # 'callable'), but a short rare fragment ('atar', 'shek') or a two-way
    # split around a rare word usually means a name was cut in half.
    if any(_word_rank(w) > MAX_WORD_RANK and (len(w) <= 4 or len(raw) <= 2) for w in raw):
        return [part]
    if len(raw) == 2 and raw[0].lower() in _BOUND_PREFIXES and raw[1].lower().endswith(_DERIVED_SUFFIXES):
        return [part]
    return _restore_casing(part, raw)


def _is_clean(text: str) -> bool:
    """True if `text` is one known word or splits confidently into known words."""
    if _word_rank(text) <= MAX_WORD_RANK:
        return True
    return len(_split_plain(text)) > 1


def _starts_single(text: str) -> bool:
    """'Alastyear' -> 'A last year': the moved capital became a one-letter word."""
    words = _split_plain(text)
    return len(words) > 1 and len(words[0]) == 1


def _raw_case_parts(token: str) -> list:
    """
    Split on capital letters. The hard case is a capital run followed by
    lowercase: 'NASAEngineers' is NASA + Engineers, but 'JSONnumbers' is
    JSON + numbers and 'CPUs' is one word. Try giving the last capital to
    the lowercase text and keep that only if the result reads as words.
    """
    parts = []
    for m in re.finditer(r"[A-Z]+|[a-z]+", token):
        run = m.group()
        if run[0].islower() and parts and parts[-1].isupper():
            caps = parts.pop()
            if run == "s":
                parts.append(caps + run)  # 'CPUs', 'PDFs'
            elif len(caps) == 1:
                parts.append(caps + run)  # ordinary capitalised word
            elif run[0] == "s" and not _is_clean(run) and _is_clean(run[1:]):
                parts.extend([caps + "s", run[1:]])  # 'PDFs' + 'were'
            elif _is_clean(caps[-1] + run) and not (_is_clean(run) and _starts_single(caps[-1] + run)):
                parts.extend([caps[:-1], caps[-1] + run])  # 'NASA' + 'Engineers'
            else:
                parts.extend([caps, run])  # 'JSON' + 'numbers', 'USA' + 'last'
        else:
            parts.append(run)
    return parts


_KNOWN_CAMEL_RE = re.compile("|".join(sorted(KNOWN_CAMEL_WORDS, key=len, reverse=True)), re.IGNORECASE)


def _case_parts(token: str) -> list:
    """Case-split `token`, keeping known mixed-case words ('JavaScript') whole."""
    parts = []
    pos = 0
    for m in _KNOWN_CAMEL_RE.finditer(token):
        word = m.group()
        if word == word.lower() or word == word.capitalize() or word.isupper():
            continue  # only protect words actually written in mixed case
        if m.start() > pos:
            parts.extend(_raw_case_parts(token[pos : m.start()]))
        parts.append(word)
        pos = m.end()
    if pos < len(token):
        parts.extend(_raw_case_parts(token[pos:]))
    return parts


def _is_single_word(part: str) -> bool:
    return len(wordninja.split(part)) == 1


def _merge_acronym_runs(words: list) -> list:
    """
    Consecutive single-uppercase-letter segments (e.g. wordninja splitting
    'AI' into 'A', 'I') are almost always a mis-split acronym, not two
    real one-letter words. Merge runs of 2+ such segments back together.
    """
    merged = []
    buffer = []

    def flush():
        if len(buffer) >= 2:
            merged.append("".join(buffer))
        else:
            merged.extend(buffer)
        buffer.clear()

    for w in words:
        if len(w) == 1 and w.isupper():
            buffer.append(w)
        else:
            flush()
            merged.append(w)
    flush()
    return merged


def segment_token(token: str, min_length: int = DEFAULT_MIN_LENGTH, keep_words=None):
    """
    Attempt to split a single glued-together token into separate words.

    Args:
        token: a run of letters, e.g. "ThisisaparagraphaboutAI"
        min_length: tokens shorter than this are never touched
        keep_words: optional set of lowercase words that must never be split

    Returns:
        (fixed_string, was_changed: bool, confidence: float)
    """
    if not needs_respacing(token, min_length=min_length):
        return token, False, 0.0
    if keep_words and token.lower() in keep_words:
        return token, False, 0.0
    if token.lower() in KNOWN_CAMEL_WORDS:
        return token, False, 0.0

    parts = _case_parts(token)

    if len(parts) > 1 and token[0].islower() and all(_is_single_word(p) for p in parts):
        # lowerCamelCase made of clean words ('getElementById') is almost
        # certainly a code identifier, not broken prose.
        return token, False, 0.0

    words = []
    for part in parts:
        if (part[:-1].isupper() and len(part) < min_length) or (keep_words and part.lower() in keep_words):
            # short capital runs are acronyms ('AI', 'NASA'); long ones are
            # all-caps headings and get split like any other text
            words.append(part)
        else:
            words.extend(_split_plain(part))
    words = _merge_acronym_runs(words)

    if len(words) < 2:
        return token, False, 0.0

    confidence = segmentation_confidence(token, [w.lower() for w in words])
    # Splits that came from capital letters are strong evidence on their
    # own, so they are not penalised for short words like 'of' or 'AI'.
    if len(parts) > 1 and confidence > 0.0:
        confidence = max(confidence, MIN_CONFIDENCE)
    if confidence <= 0.0:
        return token, False, confidence

    return " ".join(words), True, confidence


def respace_text(
    text: str,
    min_length: int = DEFAULT_MIN_LENGTH,
    return_report: bool = False,
    keep_words=None,
):
    """
    Walk a block of text and repair any glued-together tokens, leaving
    punctuation, whitespace, URLs, numbers, and normal words untouched.

    Args:
        text: input string (a paragraph, a run, a page, etc.)
        min_length: minimum token length to even consider fixing
        return_report: if True, also return a list of changes made
        keep_words: optional iterable of words that must never be split

    Returns:
        fixed_text (str)                          if return_report=False
        (fixed_text, report: list[dict])           if return_report=True
    """
    keep = {w.lower() for w in keep_words} if keep_words else None
    output = []
    report = []

    for chunk in _CHUNK_RE.split(text):
        if not chunk or chunk.isspace() or is_protected_chunk(chunk):
            output.append(chunk)
            continue
        for piece in _PIECE_RE.split(chunk):
            if not piece or not piece.isalnum() or not piece.isascii():
                output.append(piece)
                continue
            fixed, changed, confidence = segment_token(piece, min_length=min_length, keep_words=keep)
            output.append(fixed)
            if changed:
                report.append({"original": piece, "fixed": fixed, "confidence": round(confidence, 2)})

    fixed_text = "".join(output)
    if return_report:
        return fixed_text, report
    return fixed_text
