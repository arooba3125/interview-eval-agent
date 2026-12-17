"""Plain text from an uploaded CV or job description: PDF, Word (.docx) or text files.

Files are read in memory and never written to disk. Only the text goes back to the browser, where
the candidate can check and edit it before it is used.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import io  # load tools to treat memory like a file
import re  # load regular expressions, to search for text patterns
import zipfile  # load ZIP file tools
from xml.etree import ElementTree  # load ElementTree from xml.etree

MAX_CHARS = 20_000  # use at most this many characters
MAX_PDF_PAGES = 30  # read at most this many pages
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"  # the name prefix used inside Word files


class DocumentError(ValueError):  # our own error type: document error
    """The file cannot be read as a CV (unsupported, damaged, protected or without text)."""


def _tidy(text: str) -> str:  # clean the spaces and empty lines
    lines = [" ".join(line.split()) for line in text.replace("\r", "\n").split("\n")]  # remove extra spaces in every line
    text = "\n".join(lines)  # join the lines again
    return re.sub(r"\n{3,}", "\n\n", text).strip()  # allow at most one empty line in a row


def pdf_text(data: bytes) -> str:  # read the text of a PDF (Portable Document Format) file
    try:  # try the steps below and catch any error
        from pypdf import PdfReader  # load PdfReader from pypdf
        from pypdf.errors import PdfReadError  # load PdfReadError from pypdf.errors
    except ImportError as exc:  # pragma: no cover - pypdf is in requirements.txt
        raise DocumentError("PDF support is not installed on the server (pip install pypdf).") from exc  # stop with this error: document
    try:  # try the steps below and catch any error
        reader = PdfReader(io.BytesIO(data))  # open the PDF from memory
        if reader.is_encrypted and not reader.decrypt(""):  # is it locked with a password?
            raise DocumentError("This PDF is password-protected. Remove the password or paste the text instead.")  # stop with this error: document
        pages = [page.extract_text() or "" for page in reader.pages[:MAX_PDF_PAGES]]  # get the text of each page
    except DocumentError:  # if this error happens: document
        raise  # pass the same error on
    except (PdfReadError, ValueError, KeyError, OSError) as exc:  # if one of these errors happens
        raise DocumentError("This PDF could not be read. It may be damaged; try saving it again or paste the text.") from exc  # stop with this error: document
    return "\n\n".join(pages)  # join the pages


def docx_text(data: bytes) -> str:  # read the text of a Word file
    """Paragraphs of a Word .docx file (body text and tables; headers and footers are skipped), using only
    the standard library."""
    try:  # try the steps below and catch any error
        with zipfile.ZipFile(io.BytesIO(data)) as z:  # a .docx file is really a ZIP file
            xml = z.read("word/document.xml")  # read the main document part
    except (zipfile.BadZipFile, KeyError) as exc:  # if one of these errors happens
        raise DocumentError("This Word file could not be read. Save it as .docx or PDF, or paste the text.") from exc  # stop with this error: document
    root = ElementTree.fromstring(xml)  # read its XML (Extensible Markup Language) structure
    paragraphs = []  # collects the paragraphs
    for para in root.iter(f"{_W}p"):  # go through every paragraph
        parts = []  # collects the text parts of it
        for node in para.iter():  # go through everything inside it
            if node.tag == f"{_W}t" and node.text:  # is it normal text?
                parts.append(node.text)  # keep the text
            elif node.tag == f"{_W}tab":  # is it a tab?
                parts.append(" ")  # use a space instead
            elif node.tag in (f"{_W}br", f"{_W}cr"):  # is it a line break?
                parts.append("\n")  # use a new line
        paragraphs.append("".join(parts))  # join the parts to one paragraph
    return "\n".join(paragraphs)  # join all paragraphs


def extract_text(filename: str, data: bytes) -> tuple[str, bool]:  # choose the right reader for the file
    """(text, truncated). Raises DocumentError with a message for the candidate."""
    name = (filename or "").lower()  # file name in small letters
    if not data:  # is the file empty?
        raise DocumentError("The file is empty.")  # stop with this error: document
    if name.endswith(".pdf") or data[:5] == b"%PDF-":  # is it a PDF (by name or by its first letters)?
        text = pdf_text(data)  # read it as PDF
    elif name.endswith(".docx"):  # is it a new Word file?
        text = docx_text(data)  # read it as Word
    elif name.endswith(".doc"):  # is it an old Word file?
        raise DocumentError("Old Word files (.doc) are not supported. Save the CV as .docx or PDF and upload it again.")  # stop with this error: document
    elif name.endswith((".txt", ".md")):  # is it a plain text file?
        text = data.decode("utf-8", errors="replace")  # read it as text
    else:  # otherwise
        raise DocumentError("Upload a PDF, Word (.docx) or text file.")  # stop with this error: document
    text = _tidy(text)  # clean the text
    if len(text.split()) < 5:  # are there fewer than 5 words?
        raise DocumentError(  # stop with this error: document
            "No text was found in this file. If it is a scanned image, paste the text of your CV instead."  # the message for the user
        )  # end of this error
    return text[:MAX_CHARS], len(text) > MAX_CHARS  # give back the text and tell if it was cut
