"""Text of a PDF, read with pypdf."""

from __future__ import annotations

import io

from pypdf import PdfReader

from .errors import BillsError

MAX_TEXT_CHARS = 65000


def extract_text(pdf_bytes: bytes, max_chars: int = MAX_TEXT_CHARS) -> tuple[str, int]:
    """Return the text and the number of pages. Slow: call it in the executor."""
    if not pdf_bytes:
        raise BillsError("pdf_empty")

    try:
        pages = PdfReader(io.BytesIO(pdf_bytes)).pages
        page_count = len(pages)
    except Exception as err:  # pypdf raises many types on damaged files
        raise BillsError("pdf_invalid", detail=err) from err
    if page_count == 0:
        raise BillsError("pdf_no_pages")

    parts: list[str] = []
    for number, page in enumerate(pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception:
            continue
        if text:
            parts.append(f"--- PAGE {number}/{page_count} ---\n{text}")
    combined = "\n\n".join(parts)
    if not combined:
        raise BillsError("pdf_no_text")

    if len(combined) > max_chars:
        marker = "\n\n[... middle part left out ...]\n\n"
        head = int(max_chars * 0.68)
        tail = max_chars - head - len(marker)
        combined = combined[:head] + marker + combined[-tail:]
    return combined, page_count
