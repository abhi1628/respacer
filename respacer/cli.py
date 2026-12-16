"""
cli.py
------
Command-line entry point.

Usage:
    respacer fix input.docx -o output.docx
    respacer fix input.pdf  -o output.docx
    respacer fix scans/ -o fixed/                 # every .docx/.pdf in a folder
    respacer fix input.docx --dry-run -v          # show changes, write nothing
    respacer fix input.docx -o out.docx --llm     # reads GROQ_API_KEY env var
    respacer text "Thisisaparagraphabout AI"      # or pipe text on stdin
"""

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .detector import DEFAULT_MIN_LENGTH

SUPPORTED = (".docx", ".pdf")


def _print_report(report, verbose, label=""):
    prefix = f"{label}: " if label else ""
    if not report:
        print(f"{prefix}no glued-together words found.")
        return
    print(f"{prefix}fixed {len(report)} item(s).")
    if verbose:
        for item in report:
            print(f'  "{item["original"]}" -> "{item["fixed"]}"  (confidence {item["confidence"]})')


def _load_keep_words(args):
    words = set()
    for value in args.keep or []:
        words.update(w.strip() for w in value.split(",") if w.strip())
    if args.keep_file:
        with open(args.keep_file, encoding="utf-8") as fh:
            words.update(line.strip() for line in fh if line.strip() and not line.startswith("#"))
    return words or None


def _fix_one(src: Path, dst, args, keep, api_key):
    common = dict(min_length=args.min_length, keep_words=keep, llm_api_key=api_key, llm_model=args.model)
    if src.suffix.lower() == ".docx":
        from .docx_handler import fix_docx

        return fix_docx(str(src), None if dst is None else str(dst), **common)
    try:
        from .pdf_handler import fix_pdf
    except ImportError:
        raise SystemExit(
            "PDF support needs an extra dependency. Install it with:\n  pip install respacer[pdf]"
        ) from None
    return fix_pdf(str(src), None if dst is None else str(dst), x_tolerance=args.x_tolerance, **common)


def _cmd_fix(args):
    src = Path(args.input)
    if not src.exists():
        raise SystemExit(f"Input not found: {src}")
    if args.output is None and not args.dry_run:
        raise SystemExit("Give an output path with -o, or use --dry-run.")

    keep = _load_keep_words(args)
    api_key = None
    if args.llm:
        api_key = args.groq_key or os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise SystemExit("--llm needs a Groq API key: pass --groq-key or set GROQ_API_KEY.")

    if src.is_dir():
        files = sorted(
            p for p in src.iterdir() if p.suffix.lower() in SUPPORTED and not p.name.startswith("~$")
        )
        if not files:
            raise SystemExit(f"No .docx or .pdf files in {src}")
        out_dir = None if args.dry_run else Path(args.output)
        if out_dir is not None:
            if out_dir.resolve() == src.resolve():
                raise SystemExit("Output folder must be different from the input folder.")
            out_dir.mkdir(parents=True, exist_ok=True)
        total = 0
        for f in files:
            dst = None if out_dir is None else out_dir / (f.stem + ".docx")
            report = _fix_one(f, dst, args, keep, api_key)
            total += len(report)
            _print_report(report, args.verbose, label=f.name)
        print(f"{len(files)} file(s), {total} fix(es) in total.")
        if out_dir is not None:
            print(f"Saved to: {out_dir}")
        return

    if src.suffix.lower() not in SUPPORTED:
        raise SystemExit(f"Unsupported file type: {src.suffix or '(none)'}. Use .docx or .pdf.")
    dst = None
    if not args.dry_run:
        dst = Path(args.output)
        if dst.suffix.lower() != ".docx":
            raise SystemExit("The output file must end in .docx.")
        if dst.exists() and dst.resolve() == src.resolve():
            raise SystemExit("Output would overwrite the input. Choose a different -o path.")
    report = _fix_one(src, dst, args, keep, api_key)
    _print_report(report, args.verbose)
    if dst is not None:
        print(f"Saved: {dst}")


def _cmd_text(args):
    from .segmenter import respace_text

    text = " ".join(args.text) if args.text else sys.stdin.read()
    keep = _load_keep_words(args)
    sys.stdout.write(respace_text(text, min_length=args.min_length, keep_words=keep))
    if args.text:
        sys.stdout.write("\n")


def _add_common(p):
    p.add_argument(
        "--min-length",
        type=int,
        default=DEFAULT_MIN_LENGTH,
        help=f"Minimum token length to consider for repair (default: {DEFAULT_MIN_LENGTH})",
    )
    p.add_argument(
        "--keep",
        action="append",
        metavar="WORDS",
        help="Comma-separated words that must never be split (repeatable)",
    )
    p.add_argument("--keep-file", metavar="PATH", help="File with one never-split word per line")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="respacer",
        description="Fix missing spaces in text extracted/converted from PDFs.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    fix_cmd = sub.add_parser("fix", help="Fix a .docx or .pdf file, or a folder of them")
    fix_cmd.add_argument("input", help="Path to an input .docx/.pdf, or a folder")
    fix_cmd.add_argument("-o", "--output", help="Output .docx (or output folder when input is a folder)")
    fix_cmd.add_argument("--dry-run", action="store_true", help="Report what would change, write nothing")
    _add_common(fix_cmd)
    fix_cmd.add_argument(
        "--x-tolerance",
        type=float,
        default=3.0,
        help="PDF only: gap (in points) pdfplumber treats as a space (default: 3.0)",
    )
    fix_cmd.add_argument(
        "--llm",
        action="store_true",
        help="Send paragraphs still broken after the local pass to an LLM (Groq)",
    )
    fix_cmd.add_argument("--groq-key", default=None, help="Groq API key (or set GROQ_API_KEY)")
    fix_cmd.add_argument("--model", default=None, help="Groq model name for --llm")
    fix_cmd.add_argument("-v", "--verbose", action="store_true", help="List every change made")
    fix_cmd.set_defaults(func=_cmd_fix)

    text_cmd = sub.add_parser("text", help="Fix plain text given as arguments or on stdin")
    text_cmd.add_argument("text", nargs="*", help="Text to fix (reads stdin if omitted)")
    _add_common(text_cmd)
    text_cmd.set_defaults(func=_cmd_text)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
