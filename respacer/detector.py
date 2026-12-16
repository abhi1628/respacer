"""
detector.py
-----------
Decides WHICH tokens in a document are actually broken (missing spaces)
vs. tokens that only look suspicious but should be left alone
(URLs, emails, code identifiers, numbers, already-normal words).

This exists because a naive "run every long word through a segmenter"
approach corrupts URLs, camelCase variable names, and proper nouns.
"""

import re

_URL_RE = re.compile(r"^[(\[<\"']*(https?://|ftp://|www\.)\S+$", re.IGNORECASE)
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
# Bare domains such as "example.com" or "docs.python.org/3/library".
_COMMON_TLDS = (
    "com|org|net|edu|gov|mil|int|io|ai|co|in|uk|us|de|fr|es|it|nl|eu|ca|au|jp|cn|ru|br|"
    "info|biz|dev|app|tech|me|tv|ly|xyz|online|site"
)
_DOMAIN_RE = re.compile(r"^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.(" + _COMMON_TLDS + r")(/\S*)?[.,;:)\]]*$")
_NUMERIC_RE = re.compile(r"^[\d.,:/\-+%$]+$")
_HAS_DIGIT_RE = re.compile(r"\d")
_SNAKE_OR_KEBAB_RE = re.compile(r"_|[A-Za-z0-9]-[A-Za-z0-9]")
_PURE_ALPHA_RE = re.compile(r"^[A-Za-z]+$")
_CODE_CHARS_RE = re.compile(r"[@/\\=<>{}\[\]|`~^#$]")

# Minimum length before we even consider a token "suspicious".
# Real English words are almost never this long; merged PDF text is.
DEFAULT_MIN_LENGTH = 12

# Real two-letter English words. Any other lowercase two-letter fragment in a
# split ('token iz ation', 'le xico graphically') means the split is wrong.
TWO_LETTER_WORDS = frozenset(
    "ad ah am an as at aw be by do eh ex go ha he hi hm ho id if in is it lo ma me mr ms my no "
    "of oh ok on or ox pa pi re so st to tv uh um up us vs we ye yo".split()
)


def is_protected_chunk(chunk: str) -> bool:
    """
    True for a whitespace-delimited chunk that must never be edited at all:
    URLs, email addresses, bare domains, snake_case / kebab-case identifiers,
    paths, and anything with code-like symbols.

    This check has to run on the *whole* chunk, before it is split into
    words; otherwise "https://www.examplesite.com" is broken into pieces
    and the pieces no longer look like a URL.
    """
    if _URL_RE.match(chunk) or _EMAIL_RE.match(chunk) or _DOMAIN_RE.match(chunk):
        return True
    if _CODE_CHARS_RE.search(chunk):
        return True
    return bool(_SNAKE_OR_KEBAB_RE.search(chunk))


def _looks_like_code_or_identifier(token: str) -> bool:
    """snake_case, kebab-case, or tokens mixing letters+digits like 'v2.1' or 'GROQ_API_KEY'."""
    return bool(_SNAKE_OR_KEBAB_RE.search(token) or _HAS_DIGIT_RE.search(token))


def needs_respacing(token: str, min_length: int = DEFAULT_MIN_LENGTH) -> bool:
    """
    Return True if `token` is a candidate for space-repair.

    A token is a candidate only if:
      - it's pure alphabetic (no digits/punctuation glued in)
      - it's not a URL, email or domain
      - it's not snake_case/kebab-case or otherwise code-like
      - it's at least `min_length` characters long
    """
    if not token or not _PURE_ALPHA_RE.match(token):
        return False
    if is_protected_chunk(token) or _NUMERIC_RE.match(token):
        return False
    if _looks_like_code_or_identifier(token):
        return False
    return len(token) >= min_length


def segmentation_confidence(original: str, words: list) -> float:
    """
    Score a wordninja segmentation from 0.0 (reject) to 1.0 (confident).

    Rejects/penalizes:
      - segmentations that don't preserve all original characters
      - any fragment of length 1 that isn't 'a' or 'i'
      - a lowercase 'i' when the original has capitals: in mixed-case text the
        pronoun is written 'I', so a lowercase 'i' fragment signals a false
        split (e.g. 'Baderia' -> 'Bader i a')
      - two single-letter words in a row ('i a', 'a i')
      - a lowercase two-letter fragment that is not a real word ('token iz ation')
      - segmentations with an unusually high proportion of very short words
    """
    if not words:
        return 0.0

    rebuilt = "".join(words)
    if rebuilt.lower() != original.lower():
        return 0.0  # characters were lost/changed -- never trust this

    has_upper = any(ch.isupper() for ch in original)
    pos = 0
    singles = []
    for w in words:
        seg = original[pos : pos + len(w)]
        pos += len(w)
        if len(w) == 1:
            if w.lower() not in ("a", "i"):
                return 0.0
            if has_upper and seg == "i":
                return 0.0
        if len(w) == 2 and seg.islower() and seg not in TWO_LETTER_WORDS:
            return 0.0
        singles.append(len(w) == 1)
    if any(a and b for a, b in zip(singles, singles[1:])):
        return 0.0

    short_word_ratio = sum(1 for w in words if len(w) <= 2) / len(words)
    avg_len = len(rebuilt) / len(words)

    score = 1.0
    score -= short_word_ratio * 0.6
    if avg_len < 2.5:
        score -= 0.3

    return max(0.0, min(1.0, score))
