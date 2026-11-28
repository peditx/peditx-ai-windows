"""Local text extraction for user-attached PDF, DOCX, and ODT documents."""
from __future__ import annotations

import io
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .constants import MAX_ATTACHMENT_BYTES
from .util import decode_base64

MAX_TEXT_BYTES = 1_000_000
_DOCX_MIMES = {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
_ODT_MIMES = {"application/vnd.oasis.opendocument.text"}
_DOCX_PARAGRAPH = ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
_ODT_PARAGRAPH = ".//{urn:oasis:names:tc:opendocument:xmlns:text:1.0}p"


def extract_document_attachment(name: object, mime: str, data: object) -> dict[str, str]:
    """Extract document text locally, for inclusion in a single API request."""
    safe_name = Path(str(name)).name[:180] or "document"
    raw = decode_base64(data, "Invalid document data.")
    if not raw or len(raw) > MAX_ATTACHMENT_BYTES:
        raise ValueError("Each document must be smaller than 8 MB.")

    suffix = Path(safe_name).suffix.casefold()
    if suffix == ".pdf" or mime == "application/pdf":
        text = _extract_pdf(raw)
    elif suffix in {".docx", ".odt"} or mime in _DOCX_MIMES | _ODT_MIMES:
        text = _extract_office_document(raw, suffix)
    else:
        raise ValueError(
            "Supported documents are PDF, DOCX, and ODT. Text files and common images are supported too."
        )
    if len(text.encode("utf-8")) > MAX_TEXT_BYTES:
        raise ValueError("Extracted document text is larger than 1 MB.")
    return {"name": safe_name, "text": text}


def _extract_pdf(raw: bytes) -> str:
    if not raw.startswith(b"%PDF-"):
        raise ValueError("The file contents do not look like a PDF.")
    command = shutil.which("pdftotext")
    if not command:
        raise ValueError(
            "PDF reading needs the pdftotext utility from Poppler. Add it to PATH, or copy the "
            "PDF into the workspace and ask PeDitX-AI to inspect it."
        )
    result = subprocess.run([command, "-layout", "-", "-"], input=raw, capture_output=True, timeout=45)
    if result.returncode:
        raise ValueError("Could not extract text from this PDF. Scanned pages need OCR first.")
    return result.stdout.decode("utf-8", errors="replace")


def _extract_office_document(raw: bytes, suffix: str) -> str:
    member, paragraph_path = (
        ("word/document.xml", _DOCX_PARAGRAPH) if suffix == ".docx" else ("content.xml", _ODT_PARAGRAPH)
    )
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            info = archive.getinfo(member)
            if info.file_size > MAX_ATTACHMENT_BYTES or len(archive.infolist()) > 1000:
                raise ValueError("This document expands beyond the safe reading limit.")
            root = ET.fromstring(archive.read(member))
        paragraphs = ("".join(p.itertext()).strip() for p in root.findall(paragraph_path))
        return "\n".join(text for text in paragraphs if text)
    except Exception as exc:
        raise ValueError("Could not read this document. Make sure it is a valid DOCX or ODT file.") from exc
