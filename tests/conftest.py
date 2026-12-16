import pytest
from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

GLUED = "Thisisaparagraphaboutmachinelearning"
FIXED = "This is a paragraph about machine learning"


def _hyperlink_xml(text):
    return parse_xml(f'<w:hyperlink {nsdecls("w")} w:anchor="top"><w:r><w:t>{text}</w:t></w:r></w:hyperlink>')


def _textbox_run_xml(text):
    return parse_xml(
        f"<w:r {nsdecls('w', 'wp', 'a')} "
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        "<w:drawing><wp:anchor><a:graphic><a:graphicData>"
        "<wps:wsp><wps:txbx><w:txbxContent>"
        f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
        "</w:txbxContent></wps:txbx></wps:wsp>"
        "</a:graphicData></a:graphic></wp:anchor></w:drawing></w:r>"
    )


@pytest.fixture
def sample_docx(tmp_path):
    """A .docx with glued text in every place a converter can put it."""
    doc = Document()
    doc.add_heading("Introductiontothetopic", level=1)

    p = doc.add_paragraph()
    r1 = p.add_run("Thisisapara")
    r1.bold = True
    p.add_run("graphaboutmachinelearning and normal text.")

    doc.add_paragraph("Link: https://www.examplesitename.com/gettingstarted and mail me@examplesite.com")
    doc.add_paragraph("Set the GROQ_API_KEY and call getElementByIdentifier today.")

    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = GLUED
    inner = table.cell(0, 1).add_table(rows=1, cols=1)
    inner.cell(0, 0).text = "Nestedtablecellwithgluedwords"

    p = doc.add_paragraph("See ")
    p._p.append(_hyperlink_xml("thedocumentationpageforhelp"))

    p = doc.add_paragraph("Box: ")
    p._p.append(_textbox_run_xml("Textinsideashapeisalsofixed"))

    p = doc.add_paragraph()
    p.add_run("Columnheaderone")
    p.add_run().add_tab()
    p.add_run("valuegoeshere")

    doc.sections[0].header.paragraphs[0].text = "Theheaderofthereport"

    path = tmp_path / "in.docx"
    doc.save(path)
    return path


@pytest.fixture
def plain_docx(tmp_path):
    """A .docx with no header/footer parts at all."""
    doc = Document()
    doc.add_paragraph(GLUED)
    path = tmp_path / "plain.docx"
    doc.save(path)
    return path
