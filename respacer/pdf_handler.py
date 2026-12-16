"""
pdf_handler.py
---------------
Extracts text directly from a PDF and writes a respaced .docx.

NOTE ON FORMATTING: PDFs don't have "runs" the way .docx files do, so a
direct PDF input is rebuilt from scratch. This module recovers paragraph
breaks from the line positions on the page and marks headings (larger or
bold text) as Word headings, but it does not carry over fonts, colours,
tables or images.

If you already have a .docx that came out of a PDF converter and looks
wrong, prefer `fix_docx()` in docx_handler.py -- that path keeps all of the
original formatting because it edits the existing text in place.
"""

import statistics

import pdfplumber
from docx import Document

from .detector import DEFAULT_MIN_LENGTH
from .segmenter import _word_rank, respace_text

# pdfplumber's default. Lower it (e.g. 1.5) for PDFs with tight letter
# spacing: pdfplumber will then find more word gaps on its own, before the
# dictionary pass even runs.
DEFAULT_X_TOLERANCE = 3.0


def _line_style(line):
    chars = [c for c in line.get("chars", []) if c.get("text", "").strip()]
    if not chars:
        return 0.0, False
    size = statistics.median(c.get("size", 0.0) for c in chars)
    bold = sum("bold" in c.get("fontname", "").lower() for c in chars) > len(chars) / 2
    return round(size, 1), bold


def _join_lines(lines):
    """Join wrapped lines, repairing words hyphenated across a line break."""
    text = ""
    for line in lines:
        line = line.strip()
        if not text:
            text = line
        elif text.endswith("-") and len(text) > 1 and text[-2].isalpha() and line[:1].islower():
            head = text[:-1].split()[-1] if text[:-1].split() else ""
            tail = line.split()[0]
            tail_word = "".join(ch for ch in tail if ch.isalpha())
            if head.isalpha() and _word_rank(head + tail_word) != float("inf"):
                text = text[:-1] + line  # 'connec-' + 'tion' -> 'connection'
            else:
                text = text + line  # 'well-' + 'known' -> 'well-known'
        else:
            text = text + " " + line
    return text


def _page_blocks(page, x_tolerance):
    """Yield (text, is_heading) for each paragraph on one page."""
    lines = [ln for ln in page.extract_text_lines(x_tolerance=x_tolerance) if ln["text"].strip()]
    if not lines:
        return
    styles = [_line_style(ln) for ln in lines]
    body_size = statistics.median(s for s, _ in styles) or 1.0
    pitches = [b["top"] - a["top"] for a, b in zip(lines, lines[1:]) if b["top"] > a["top"]]
    pitch = statistics.median(pitches) if pitches else 0.0
    right_edge = max(ln["x1"] for ln in lines)

    def is_heading(i):
        size, bold = styles[i]
        short = len(lines[i]["text"]) < 90
        return short and (size >= body_size * 1.15 or (bold and not lines[i]["text"].rstrip().endswith(".")))

    block = []
    block_heading = False
    for i, line in enumerate(lines):
        if block:
            prev = lines[i - 1]
            gap = line["top"] - prev["top"]
            new_para = (
                (pitch and gap > pitch * 1.3)
                or gap < 0  # new column
                or is_heading(i) != block_heading
                or styles[i][0] != styles[i - 1][0]
                or (prev["text"].rstrip().endswith((".", "!", "?", ":")) and prev["x1"] < right_edge * 0.8)
            )
            if new_para:
                yield _join_lines(ln["text"] for ln in block), block_heading
                block = []
        if not block:
            block_heading = is_heading(i)
        block.append(line)
    if block:
        yield _join_lines(ln["text"] for ln in block), block_heading


def _extract_paragraphs(pdf_path, x_tolerance=DEFAULT_X_TOLERANCE):
    """Yield (text, is_heading_guess) tuples for every paragraph in the PDF."""
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            yield from _page_blocks(page, x_tolerance)


def fix_pdf(
    input_path,
    output_path=None,
    min_length: int = DEFAULT_MIN_LENGTH,
    keep_words=None,
    x_tolerance: float = DEFAULT_X_TOLERANCE,
    llm_api_key=None,
    llm_model=None,
) -> list:
    """
    Extract text from a PDF, repair glued-together words, and write the
    result as a new .docx (headings guessed from font size/weight, body
    text as normal paragraphs). Pass output_path=None for a dry run.

    Returns a report: list of {"original": ..., "fixed": ..., "confidence": ...}
    """
    doc = Document()
    report = []

    for text, is_heading in _extract_paragraphs(input_path, x_tolerance=x_tolerance):
        fixed, changes = respace_text(text, min_length=min_length, return_report=True, keep_words=keep_words)
        report.extend(changes)
        if llm_api_key:
            from .llm_enhancer import DEFAULT_MODEL, enhance_if_still_broken

            better = enhance_if_still_broken(
                fixed, llm_api_key, min_length=min_length, model=llm_model or DEFAULT_MODEL
            )
            if better != fixed:
                report.append({"original": fixed, "fixed": better, "confidence": "llm"})
                fixed = better

        if is_heading:
            doc.add_heading(fixed, level=2)
        else:
            doc.add_paragraph(fixed)

    if output_path is not None:
        doc.save(output_path)
    return report
