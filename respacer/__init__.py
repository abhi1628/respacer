"""
respacer
~~~~~~~~
Fix missing spaces in text extracted/converted from PDFs
(e.g. "ThisisaparagraphaboutAI" -> "This is a paragraph about AI"),
while preserving document formatting.
"""

from .detector import needs_respacing
from .segmenter import respace_text

__version__ = "0.2.0"

__all__ = ["respace_text", "needs_respacing", "fix_docx", "fix_pdf", "__version__"]


def fix_docx(*args, **kwargs):
    """Shortcut for respacer.docx_handler.fix_docx."""
    from .docx_handler import fix_docx as _fix_docx

    return _fix_docx(*args, **kwargs)


def fix_pdf(*args, **kwargs):
    """Shortcut for respacer.pdf_handler.fix_pdf (needs the [pdf] extra)."""
    from .pdf_handler import fix_pdf as _fix_pdf

    return _fix_pdf(*args, **kwargs)
