"""PDF -> per-page text extraction using PyMuPDF (fitz).

Output per document: data/text/{doc_id}.json =
    {"doc_id", "n_pages", "n_chars", "pages": [{"page": 1, "text": "..."}, ...]}

Per-page granularity matters downstream: the extractor cites a page, and the
verifier is handed only the +/- 2 pages around a claim's source_location.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF

from .. import config


def extract_pdf_text(pdf_path: Path) -> dict:
    """Return the per-page text structure for a single PDF."""
    pages = []
    total_chars = 0
    with fitz.open(pdf_path) as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text")
            total_chars += len(text)
            pages.append({"page": i, "text": text})
    return {"n_pages": len(pages), "n_chars": total_chars, "pages": pages}


def extract_doc(doc_id: str, pdf_path: Optional[Path] = None) -> dict:
    """Extract text for one document and write data/text/{doc_id}.json."""
    pdf_path = pdf_path or (config.RAW_DIR / f"{doc_id}.pdf")
    if not pdf_path.exists():
        raise FileNotFoundError(pdf_path)
    result = extract_pdf_text(pdf_path)
    result["doc_id"] = doc_id
    config.TEXT_DIR.mkdir(parents=True, exist_ok=True)
    out = config.TEXT_DIR / f"{doc_id}.json"
    out.write_text(json.dumps(result, indent=2))
    return result


def load_text(doc_id: str) -> Optional[dict]:
    path = config.TEXT_DIR / f"{doc_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())


def full_text(doc_id: str) -> str:
    """Concatenate all page text for quick substring checks."""
    data = load_text(doc_id)
    if not data:
        return ""
    return "\n".join(p["text"] for p in data["pages"])
