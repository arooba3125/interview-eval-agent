"""Plain text from an uploaded CV or job description: PDF, Word (.docx) or text files.

Files are read in memory and never written to disk. Only the text goes back to the browser, where
the candidate can check and edit it before it is used.
"""
from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

MAX_CHARS = 20_000
MAX_PDF_PAGES = 30
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class DocumentError(ValueError):
    """The file cannot be read as a CV (unsupported, damaged, protected or without text)."""


def _tidy(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.replace("\r", "\n").split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError as exc:  # pragma: no cover - pypdf is in requirements.txt
        raise DocumentError("PDF support is not installed on the server (pip install pypdf).") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError("This PDF is password-protected. Remove the password or paste the text instead.")
        pages = [page.extract_text() or "" for page in reader.pages[:MAX_PDF_PAGES]]
    except DocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, OSError) as exc:
        raise DocumentError("This PDF could not be read. It may be damaged; try saving it again or paste the text.") from exc
    return "\n\n".join(pages)


def docx_text(data: bytes) -> str:
    """Paragraphs of a Word .docx file (body text and tables; headers and footers are skipped), using only
    the standard library."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise DocumentError("This Word file could not be read. Save it as .docx or PDF, or paste the text.") from exc
    root = ElementTree.fromstring(xml)
    paragraphs = []
    for para in root.iter(f"{_W}p"):
        parts = []
        for node in para.iter():
            if node.tag == f"{_W}t" and node.text:
                parts.append(node.text)
            elif node.tag == f"{_W}tab":
                parts.append(" ")
            elif node.tag in (f"{_W}br", f"{_W}cr"):
                parts.append("\n")
        paragraphs.append("".join(parts))
    return "\n".join(paragraphs)


def extract_text(filename: str, data: bytes) -> tuple[str, bool]:
    """(text, truncated). Raises DocumentError with a message for the candidate."""
    name = (filename or "").lower()
    if not data:
        raise DocumentError("The file is empty.")
    if name.endswith(".pdf") or data[:5] == b"%PDF-":
        text = pdf_text(data)
    elif name.endswith(".docx"):
        text = docx_text(data)
    elif name.endswith(".doc"):
        raise DocumentError("Old Word files (.doc) are not supported. Save the CV as .docx or PDF and upload it again.")
    elif name.endswith((".txt", ".md")):
        text = data.decode("utf-8", errors="replace")
    else:
        raise DocumentError("Upload a PDF, Word (.docx) or text file.")
    text = _tidy(text)
    if len(text.split()) < 5:
        raise DocumentError(
            "No text was found in this file. If it is a scanned image, paste the text of your CV instead."
        )
    return text[:MAX_CHARS], len(text) > MAX_CHARS
