from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from docx import Document

from respacer.pdf_handler import _join_lines, fix_pdf

SAMPLE = Path(__file__).parent / "data" / "sample.pdf"


def test_paragraphs_and_headings_recovered(tmp_path):
    # Regression: v0.1 turned each page into a single paragraph.
    out = tmp_path / "out.docx"
    report = fix_pdf(SAMPLE, out)
    paras = Document(out).paragraphs
    assert [p.style.name for p in paras] == ["Heading 2", "Normal", "Normal", "Heading 2", "Normal"]
    assert paras[0].text == "Introduction to the topic"
    assert paras[1].text.startswith("This is the first paragraph of the document and it is long")
    assert "https://www.examplesitename.com/gettingstarted" in paras[2].text
    assert paras[4].text == "A short third paragraph about machine learning models."
    assert len(report) == 4


def test_dry_run_writes_nothing(tmp_path):
    report = fix_pdf(SAMPLE, None)
    assert report
    assert list(tmp_path.iterdir()) == []


def test_join_lines_hyphenation():
    assert _join_lines(["the connec-", "tion was lost"]) == "the connection was lost"
    assert _join_lines(["a well-", "known method"]) == "a well-known method"
    assert _join_lines(["first line", "second line"]) == "first line second line"
