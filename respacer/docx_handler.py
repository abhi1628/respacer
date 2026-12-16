"""
docx_handler.py
----------------
Fixes glued-together words in a .docx file WITHOUT touching formatting.

Word stores text in runs (<w:r>), each holding one or more text nodes
(<w:t>) that share a single style. This module only ever inserts space
characters into existing <w:t> nodes. It never creates, removes, splits or
moves runs, and never touches run or paragraph properties, so headings stay
headings, bold stays bold, tables, images and fields stay where they are.

Each paragraph is read as a whole (all of its text nodes joined), so a word
that a converter split across two runs, or a URL spread over several runs,
is seen as one piece. Every space the segmenter adds is then written back
into the text node that holds the letter just before it.

Covered: body text, tables (including nested tables), text boxes and shapes,
hyperlink text, content controls, headers, footers, footnotes, endnotes and
comments.
"""

from docx import Document
from docx.opc.constants import CONTENT_TYPE as CT
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from lxml import etree

from .detector import DEFAULT_MIN_LENGTH
from .segmenter import respace_text

_TEXT_PARTS = {
    CT.WML_DOCUMENT_MAIN,
    CT.WML_HEADER,
    CT.WML_FOOTER,
    CT.WML_FOOTNOTES,
    CT.WML_ENDNOTES,
    CT.WML_COMMENTS,
}
# Elements inside a paragraph that act as a word break even though they
# hold no text.
_BREAKS = {qn("w:tab"), qn("w:br"), qn("w:cr"), qn("w:ptab"), qn("w:drawing"), qn("w:pict")}
_W_P = qn("w:p")
_W_T = qn("w:t")
_MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _owner_paragraph(el):
    for anc in el.iterancestors(_W_P):
        return anc
    return None


def _paragraph_segments(root):
    """
    Group text nodes and breaks by the paragraph that directly owns them.
    Paragraphs nested in text boxes get their own group, so their text is
    never glued to the text of the paragraph that holds the text box.
    """
    groups = {}
    order = []
    for el in root.iter(_W_T, *_BREAKS):
        p = _owner_paragraph(el)
        if p is None:
            continue
        if p not in groups:
            groups[p] = []
            order.append(p)
        groups[p].append(el if el.tag == _W_T else None)
    return [(p, groups[p]) for p in order]


def _insert_spaces(segments, original: str, fixed: str) -> bool:
    """
    Write the spaces present in `fixed` but not in `original` back into the
    text nodes. Returns False (and changes nothing) if `fixed` differs from
    `original` by anything other than added spaces.
    """
    owners = []  # owners[i] = text node holding original[i], or None for a break
    for node in segments:
        if node is None:
            owners.append(None)
        else:
            owners.extend([node] * len(node.text or ""))

    inserts = {}  # node -> sorted offsets (within node text) to add a space after
    node_start = {}
    pos = 0
    for node in segments:
        if node is None:
            pos += 1
        else:
            node_start[node] = pos
            pos += len(node.text or "")

    i = 0
    for ch in fixed:
        if i < len(original) and ch == original[i]:
            i += 1
        elif ch == " " and i > 0 and owners[i - 1] is not None:
            node = owners[i - 1]
            inserts.setdefault(node, []).append(i - node_start[node])
        else:
            return False
    if i != len(original):
        return False

    for node, offsets in inserts.items():
        text = node.text
        for off in sorted(offsets, reverse=True):
            text = text[:off] + " " + text[off:]
        node.text = text
        node.set(_XML_SPACE, "preserve")
    return True


def _fix_root(root, min_length, keep_words, report):
    changed = False
    for p, segments in _paragraph_segments(root):
        original = "".join("\n" if n is None else (n.text or "") for n in segments)
        if len(original.strip()) < min_length:
            continue
        fixed, changes = respace_text(
            original, min_length=min_length, return_report=True, keep_words=keep_words
        )
        if not changes:
            continue
        if _insert_spaces(segments, original, fixed):
            changed = True
            # Text boxes are stored twice (modern + VML fallback); count once.
            if not any(a.tag == _MC_FALLBACK for a in p.iterancestors()):
                report.extend(changes)
    return changed


def fix_docx(
    input_path,
    output_path=None,
    min_length: int = DEFAULT_MIN_LENGTH,
    keep_words=None,
    llm_api_key=None,
    llm_model=None,
) -> list:
    """
    Read a .docx, repair glued-together words everywhere text can live, and
    save the result to `output_path` (pass None for a dry run).

    If `llm_api_key` is given, paragraphs still broken after the dictionary
    pass are sent to the LLM; its answer is used only if it adds spaces and
    changes nothing else.

    Returns a report: list of {"original": ..., "fixed": ..., "confidence": ...}
    """
    doc = Document(input_path)
    report = []

    for part in doc.part.package.iter_parts():
        if part.content_type not in _TEXT_PARTS:
            continue
        if hasattr(part, "element"):
            _fix_root(part.element, min_length, keep_words, report)
            if llm_api_key:
                _llm_pass(part.element, min_length, llm_api_key, llm_model, report)
        else:
            # python-docx loads footnotes/endnotes/comments as raw bytes
            root = parse_xml(part.blob)
            changed = _fix_root(root, min_length, keep_words, report)
            if llm_api_key:
                changed = _llm_pass(root, min_length, llm_api_key, llm_model, report) or changed
            if changed:
                part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    if output_path is not None:
        doc.save(output_path)
    return report


def _llm_pass(root, min_length, api_key, model, report):
    from .llm_enhancer import DEFAULT_MODEL, enhance_if_still_broken

    changed = False
    for _p, segments in _paragraph_segments(root):
        original = "".join("\n" if n is None else (n.text or "") for n in segments)
        fixed = enhance_if_still_broken(
            original, api_key, min_length=min_length, model=model or DEFAULT_MODEL
        )
        if fixed != original and _insert_spaces(segments, original, fixed):
            changed = True
            report.append({"original": original, "fixed": fixed, "confidence": "llm"})
    return changed
