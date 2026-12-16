import zipfile

from docx import Document
from docx.oxml.ns import qn

from respacer.docx_handler import fix_docx


def _all_text(doc):
    return "\n".join(t.text for t in doc.element.body.iter(qn("w:t")))


def test_fixes_body_heading_and_keeps_style(sample_docx, tmp_path):
    out = tmp_path / "out.docx"
    fix_docx(sample_docx, out)
    doc = Document(out)
    assert doc.paragraphs[0].text == "Introduction to the topic"
    assert doc.paragraphs[0].style.name == "Heading 1"


def test_word_split_across_runs_is_fixed_and_runs_kept(sample_docx, tmp_path):
    out = tmp_path / "out.docx"
    fix_docx(sample_docx, out)
    p = Document(out).paragraphs[1]
    assert p.text == "This is a paragraph about machine learning and normal text."
    assert len(p.runs) == 2
    assert p.runs[0].bold is True
    assert p.runs[0].text == "This is a para"


def test_urls_emails_and_identifiers_untouched(sample_docx, tmp_path):
    out = tmp_path / "out.docx"
    fix_docx(sample_docx, out)
    doc = Document(out)
    assert (
        doc.paragraphs[2].text
        == "Link: https://www.examplesitename.com/gettingstarted and mail me@examplesite.com"
    )
    assert doc.paragraphs[3].text == "Set the GROQ_API_KEY and call getElementByIdentifier today."


def test_tables_nested_tables_hyperlinks_textboxes(sample_docx, tmp_path):
    out = tmp_path / "out.docx"
    fix_docx(sample_docx, out)
    text = _all_text(Document(out))
    assert "This is a paragraph about machine learning" in text
    assert "Nested table cell with glued words" in text
    assert "the documentation page for help" in text
    assert "Text inside a shape is also fixed" in text


def test_tab_is_a_word_boundary(sample_docx, tmp_path):
    out = tmp_path / "out.docx"
    fix_docx(sample_docx, out)
    p = [p for p in Document(out).paragraphs if p.text.startswith("Column")][0]
    assert p.text == "Column header one\tvalue goes here"


def test_header_fixed(sample_docx, tmp_path):
    out = tmp_path / "out.docx"
    fix_docx(sample_docx, out)
    assert Document(out).sections[0].header.paragraphs[0].text == "The header of the report"


def test_does_not_add_header_or_footer_parts(plain_docx, tmp_path):
    out = tmp_path / "out.docx"
    fix_docx(plain_docx, out)
    with zipfile.ZipFile(plain_docx) as a, zipfile.ZipFile(out) as b:
        assert sorted(a.namelist()) == sorted(b.namelist())


def test_report_and_dry_run(sample_docx, tmp_path):
    report = fix_docx(sample_docx, None)
    originals = [r["original"] for r in report]
    assert "Introductiontothetopic" in originals
    assert all(set(r) == {"original", "fixed", "confidence"} for r in report)
    assert not (tmp_path / "out.docx").exists()


def test_keep_words(plain_docx, tmp_path):
    out = tmp_path / "out.docx"
    fix_docx(plain_docx, out, keep_words={"thisisaparagraphaboutmachinelearning"})
    assert Document(out).paragraphs[0].text == "Thisisaparagraphaboutmachinelearning"


def test_footnotes_fixed(tmp_path):
    """Footnotes are loaded as raw bytes by python-docx; check they are handled."""
    src = tmp_path / "fn.docx"
    Document().save(src)
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    footnotes = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:footnotes {ns}>'
        '<w:footnote w:id="1"><w:p><w:r><w:t>Thefootnotetextisgluedtogether</w:t></w:r></w:p></w:footnote>'
        "</w:footnotes>"
    )
    with zipfile.ZipFile(src) as z:
        items = {n: z.read(n) for n in z.namelist()}
    items["word/footnotes.xml"] = footnotes.encode()
    items["[Content_Types].xml"] = items["[Content_Types].xml"].replace(
        b"</Types>",
        b'<Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-'
        b'officedocument.wordprocessingml.footnotes+xml"/></Types>',
    )
    rels = items["word/_rels/document.xml.rels"].decode()
    rels = rels.replace(
        "</Relationships>",
        '<Relationship Id="rIdFn" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/footnotes" Target="footnotes.xml"/></Relationships>',
    )
    items["word/_rels/document.xml.rels"] = rels.encode()
    with zipfile.ZipFile(src, "w") as z:
        for n, data in items.items():
            z.writestr(n, data)

    out = tmp_path / "out.docx"
    fix_docx(src, out)
    with zipfile.ZipFile(out) as z:
        assert b"The footnote text is glued together" in z.read("word/footnotes.xml")
