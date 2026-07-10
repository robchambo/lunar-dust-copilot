"""E1 — per-document claim extraction (Haiku).

Reads the extracted page text for a document, splits it into page-marked chunks
under the model's context window, and asks Haiku to emit structured Claim records
against a schema. Output is written to data/claims/{doc_id}.json; a document whose
file already exists is skipped (that file IS the checkpoint).

The extraction schema is derived from the pinned Literal vocabularies in models.py,
so the wire contract can never drift from the validated Claim type.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Tuple, get_args

from pydantic import ValidationError

from .. import config
from ..ingest import extract_text
from ..llm import CostTracker, structured_call
from ..models import Category, Claim, Maturity, TargetSystem

# ~25k tokens per chunk (≈4 chars/token), safely under Haiku's context and the
# spec's 30k-token chunk ceiling.
MAX_CHUNK_CHARS = 100_000
EXTRACT_MAX_TOKENS = 8000

E1_SYSTEM = (
    "You are extracting structured engineering claims about lunar dust "
    "mitigation from a NASA/technical document. Extract ONLY what the text "
    "states — no outside knowledge, no inference beyond the page. For each "
    "distinct technique or result, emit one claim object per the provided "
    "schema. evidence_quote must be verbatim (<=50 words) and source_location "
    "must let a human find it (a page or section). If the passage contains "
    'nothing relevant, return {"claims": []}. Output JSON only.'
)


def build_extraction_schema() -> dict:
    """JSON schema for {claims: [...]} — one object per extracted claim.

    Enum values come straight from the Literal types in models.py; the two
    pipeline-assigned keys (claim_id, doc_id) are intentionally absent.
    """
    claim_content = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "technique": {"type": "string"},
            "category": {"enum": list(get_args(Category))},
            "target_system": {"enum": list(get_args(TargetSystem))},
            "material_or_mechanism": {"type": "string"},
            "test_environment": {"type": "string"},
            "maturity": {"enum": list(get_args(Maturity))},
            "quantitative_result": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "evidence_quote": {"type": "string"},
            "source_location": {"type": "string"},
        },
        "required": [
            "technique",
            "category",
            "target_system",
            "material_or_mechanism",
            "test_environment",
            "maturity",
            "quantitative_result",
            "evidence_quote",
            "source_location",
        ],
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {"claims": {"type": "array", "items": claim_content}},
        "required": ["claims"],
    }


def chunk_pages(pages: List[dict], max_chars: int = MAX_CHUNK_CHARS) -> List[Tuple[str, str]]:
    """Group pages into (page-range label, page-marked text) chunks under max_chars.

    A single oversized page becomes its own chunk rather than being dropped.
    """
    chunks: List[Tuple[str, str]] = []
    buf: List[str] = []
    size = 0
    first_pg: int | None = None
    last_pg: int | None = None

    def flush():
        nonlocal buf, size, first_pg, last_pg
        if buf:
            label = f"p{first_pg}" if first_pg == last_pg else f"p{first_pg}-{last_pg}"
            chunks.append((label, "\n".join(buf)))
        buf, size, first_pg, last_pg = [], 0, None, None

    for pg in pages:
        block = f"[page {pg['page']}]\n{pg['text']}"
        if size and size + len(block) > max_chars:
            flush()
        if first_pg is None:
            first_pg = pg["page"]
        last_pg = pg["page"]
        buf.append(block)
        size += len(block)
    flush()
    return chunks


def _validate_claims(doc_id: str, raw_claims: List[dict]) -> List[Claim]:
    """Attach claim_id/doc_id and validate; silently drop malformed rows."""
    out: List[Claim] = []
    for i, rc in enumerate(raw_claims):
        try:
            out.append(Claim(claim_id=f"{doc_id}:{len(out)}", doc_id=doc_id, **rc))
        except (ValidationError, TypeError):
            continue
    return out


def extract_doc(
    doc_id: str, title: str, tracker: CostTracker, force: bool = False
) -> List[Claim]:
    """Extract claims for one document, writing data/claims/{doc_id}.json."""
    out_path = config.CLAIMS_DIR / f"{doc_id}.json"
    if out_path.exists() and not force:
        data = json.loads(out_path.read_text())
        return [Claim(**c) for c in data]

    text = extract_text.load_text(doc_id)
    if not text:
        raise FileNotFoundError(f"no extracted text for {doc_id}")

    schema = build_extraction_schema()
    claims: List[Claim] = []
    for label, chunk in chunk_pages(text["pages"]):
        user = (
            f"DOCUMENT: {title}\n\nPASSAGE ({label}):\n{chunk}\n\n"
            "Extract all lunar dust-mitigation claims as JSON per the schema."
        )
        parsed = structured_call(
            model=config.EXTRACT_MODEL,
            system=E1_SYSTEM,
            user=user,
            schema=schema,
            max_tokens=EXTRACT_MAX_TOKENS,
            tracker=tracker,
            label=f"extract:{doc_id}:{label}",
        )
        if parsed:
            claims.extend(_validate_claims(doc_id, parsed.get("claims", [])))

    # Re-key sequentially so claim_ids are contiguous across chunks.
    for n, c in enumerate(claims):
        c.claim_id = f"{doc_id}:{n}"

    config.CLAIMS_DIR.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps([c.model_dump() for c in claims], indent=2))
    return claims


def text_doc_ids() -> List[str]:
    """Documents that have extracted text and are therefore extractable."""
    return sorted(p.stem for p in config.TEXT_DIR.glob("*.json"))
