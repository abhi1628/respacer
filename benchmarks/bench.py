"""
Accuracy benchmark for respacer, built only from text that ships with Python.

It takes English sentences from the Python language reference that ships
inside CPython (pydoc_data.topics), then measures two things:

  recall     -- glue 4-8 consecutive words together (as a PDF converter would)
                and check whether respacer restores the original spacing exactly
  false-fix  -- run respacer over the untouched sentences and count how many
                it changes (every change there is a mistake)

Usage:
    python benchmarks/bench.py            # default sample
    python benchmarks/bench.py --title    # glued Title Case, like headings
    python benchmarks/bench.py --src ../old-checkout   # compare another version
"""

import argparse
import random
import re
import sys

_SENT_RE = re.compile(r"[A-Z][^.!?]{30,200}[.!?]")
_WORD_RE = re.compile(r"^[A-Za-z]+[,.;:]?$")


def sentences():
    from pydoc_data.topics import topics

    seen = set()
    for doc in topics.values():
        for s in _SENT_RE.findall(" ".join(doc.split())):
            words = s.split()
            # keep plain prose only: no code, no symbols
            if len(words) >= 8 and all(_WORD_RE.match(w) for w in words) and s not in seen:
                seen.add(s)
                yield s


def glue(sentence, rng, title=False):
    words = sentence.split()
    n = rng.randint(4, min(8, len(words)))
    start = rng.randint(0, len(words) - n)
    span = words[start : start + n]
    # only glue spans without punctuation inside, like a converter dropping spaces
    if any(not w.isalpha() for w in span):
        return None
    if title:  # a Title Case heading that lost its spaces
        span = [w.capitalize() for w in span]
        words = words[:start] + span + words[start + n :]
    glued = words[:start] + ["".join(span)] + words[start + n :]
    return " ".join(words), " ".join(glued)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--src", help="import respacer from this folder (to compare versions)")
    ap.add_argument("--title", action="store_true", help="glue Title Case spans (headings)")
    ap.add_argument("--show", type=int, default=0, help="print this many failures")
    args = ap.parse_args()
    if args.src:
        sys.path.insert(0, args.src)
    from respacer import respace_text

    rng = random.Random(args.seed)
    pool = list(sentences())
    rng.shuffle(pool)
    pool = pool[: args.n]

    tried = exact = 0
    misses = []
    for s in pool:
        pair = glue(s, rng, title=args.title)
        if pair is None:
            continue
        s, g = pair
        tried += 1
        out = respace_text(g)
        if out == s:
            exact += 1
        elif len(misses) < args.show:
            misses.append((g, out))

    false_fix = sum(1 for s in pool if respace_text(s) != s)

    print(f"sentences            {len(pool)}")
    print(f"glued cases          {tried}")
    print(f"exactly restored     {exact} ({100 * exact / max(tried, 1):.1f}%)")
    print(f"clean text changed   {false_fix} ({100 * false_fix / max(len(pool), 1):.2f}%)")
    for g, out in misses:
        print(f"  in : {g}\n  out: {out}")


if __name__ == "__main__":
    main()
