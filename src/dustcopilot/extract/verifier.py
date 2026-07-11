"""V1 — adversarial claim verification (Sonnet) + knowledge-base assembly.

Each extracted claim is re-checked against ONLY the source passage around its
source_location by a skeptical reviewer. A claim enters the knowledge base with
its verdict attached; the confirm / refute / unsupported split is the headline
honesty metric — it proves the verification layer discriminates rather than
rubber-stamps.

Verdicts are written per-document (data/verdicts/{doc_id}.json) so the pass is
resumable; the final knowledge base is data/kb.json.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List, Tuple

from pydantic import ValidationError

from .. import config
from ..ingest import extract_text
from ..llm import CostTracker, structured_call
from ..models import Claim, KBEntry, Verdict

VERIFY_MAX_TOKENS = 1024
CONTEXT_PAGES = 2          # ± this many pages around the cited page
MAX_CONTEXT_CHARS = 12_000  # bound cost on huge pages

VERDICT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "verdict": {"enum": ["CONFIRMED", "REFUTED", "UNSUPPORTED"]},
        "reason": {"type": "string"},
    },
    "required": ["verdict", "reason"],
}

V1_SYSTEM = (
    "You are a careful technical reviewer. You are given one extracted claim and the "
    "source passage it cites. Decide whether the passage supports the claim, and return "
    "one verdict with a specific reason.\n"
    "CONFIRMED — the passage supports the claim. Confirm even if the claim is less "
    "detailed than the passage, omits caveats or specifics, or the cited page is slightly "
    "off — as long as the passage does not contradict it. Faithful-but-imprecise is "
    "CONFIRMED, not REFUTED.\n"
    "REFUTED — the passage CONTRADICTS the claim: a wrong number, a reversed direction or "
    "cause/effect, the wrong target system or material, or an effectiveness the source "
    "explicitly denies or ranks lower. Use REFUTED only for a genuine contradiction you can "
    "point to in the passage — never merely for missing detail, omitted nuance, or a "
    "citation-page discrepancy.\n"
    "UNSUPPORTED — the claim's evidence quote is not present in the passage at all "
    "(fabricated or garbled), so there is nothing to check.\n"
    "Check the SPECIFIC assertion the claim makes — its figure, ranking, direction, or "
    "effectiveness — against the passage. If the passage states a different value for that "
    "same attribute (e.g. the claim says a method was 'most effective' but the passage ranks "
    "it second), that is a contradiction — REFUTE, even though the quote is on-topic. It is not "
    "enough for the quote to be present and roughly relevant; the passage must actually support "
    "the specific thing the claim asserts.\n"
    "When the passage neither clearly supports nor clearly contradicts, prefer CONFIRMED if "
    "the quote is present and consistent; reserve REFUTED for a contradiction you can name."
)


def _page_number(source_location: str) -> int | None:
    m = re.search(r"\d+", source_location or "")
    return int(m.group()) if m else None


def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def locate_quote_page(pages: List[dict], quote: str) -> int | None:
    """Find the page that actually contains the verbatim evidence quote.

    Progressively shorter normalised prefixes tolerate minor whitespace/OCR
    differences. Returns the true page, which is authoritative — the model's
    cited page number is not (it drifts, especially in long documents).
    """
    q = _normalize(quote)
    for length in (80, 50, 30):
        needle = q[:length]
        if len(needle) < 12:
            continue
        for p in pages:
            if needle in _normalize(p["text"]):
                return p["page"]
    return None


def select_context(pages: List[dict], claim: Claim) -> str:
    """Return the ±CONTEXT_PAGES window centred on where the quote actually is.

    Priority: the page containing the verbatim quote > the cited page number >
    the opening pages. Centring on the located quote fixes false "unsupported"
    verdicts caused by drifted page citations.
    """
    if not pages:
        return ""
    by_num = {p["page"]: p for p in pages}
    center = locate_quote_page(pages, claim.evidence_quote)
    if center is None:
        center = _page_number(claim.source_location)
    if center is None:
        center = pages[0]["page"]

    lo, hi = center - CONTEXT_PAGES, center + CONTEXT_PAGES
    window = [by_num[n] for n in range(lo, hi + 1) if n in by_num]
    if not window:
        window = pages[:3]
    text = "\n".join(f"[page {p['page']}]\n{p['text']}" for p in window)
    return text[:MAX_CONTEXT_CHARS]


def verify_claim(claim: Claim, pages: List[dict], tracker: CostTracker) -> Verdict:
    """Verify one claim; any failure degrades to UNSUPPORTED rather than crashing."""
    context = select_context(pages, claim)
    payload = {
        "technique": claim.technique,
        "target_system": claim.target_system,
        "maturity": claim.maturity,
        "quantitative_result": claim.quantitative_result,
        "evidence_quote": claim.evidence_quote,
        "source_location": claim.source_location,
    }
    user = (
        f"CLAIM:\n{json.dumps(payload, indent=2)}\n\n"
        f"SOURCE PASSAGE:\n{context}\n\n"
        "Rule the claim CONFIRMED, REFUTED, or UNSUPPORTED with a reason."
    )
    try:
        parsed = structured_call(
            model=config.VERIFY_MODEL,
            system=V1_SYSTEM,
            user=user,
            schema=VERDICT_SCHEMA,
            max_tokens=VERIFY_MAX_TOKENS,
            tracker=tracker,
            label=f"verify:{claim.claim_id}",
            # A faithfulness judge must reason, not pattern-match. Light reasoning lets it
            # actually compare the claim's specific assertion against the passage (catching
            # e.g. "most effective" vs "second") without the earlier pedantry.
            thinking={"type": "adaptive"},
        )
    except ValueError:
        parsed = None
    if not parsed:
        return Verdict(claim_id=claim.claim_id, verdict="UNSUPPORTED",
                       reason="verifier returned no parseable verdict")
    try:
        return Verdict(claim_id=claim.claim_id, **parsed)
    except (ValidationError, TypeError):
        return Verdict(claim_id=claim.claim_id, verdict="UNSUPPORTED",
                       reason="verdict failed schema validation")


def verify_doc(doc_id: str, tracker: CostTracker, force: bool = False) -> List[Verdict]:
    """Verify every claim in one document, writing data/verdicts/{doc_id}.json."""
    out_path = config.DATA_DIR / "verdicts" / f"{doc_id}.json"
    if out_path.exists() and not force:
        return [Verdict(**v) for v in json.loads(out_path.read_text())]

    claims_path = config.CLAIMS_DIR / f"{doc_id}.json"
    if not claims_path.exists():
        return []
    claims = [Claim(**c) for c in json.loads(claims_path.read_text())]
    text = extract_text.load_text(doc_id)
    pages = text["pages"] if text else []

    verdicts = [verify_claim(c, pages, tracker) for c in claims]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps([v.model_dump() for v in verdicts], indent=2))
    return verdicts


def join_kb(
    claims: List[Claim], verdicts: List[Verdict]
) -> Tuple[List[KBEntry], Dict[str, object]]:
    """Pure join of claims + verdicts → KB entries and summary stats.

    Only CONFIRMED claims are considered part of the usable knowledge base; the
    full entry set (with verdicts) is returned so the report can show what was
    rejected and why.
    """
    vmap = {v.claim_id: v for v in verdicts}
    entries: List[KBEntry] = []
    counts = {"CONFIRMED": 0, "REFUTED": 0, "UNSUPPORTED": 0}
    for c in claims:
        v = vmap.get(c.claim_id) or Verdict(
            claim_id=c.claim_id, verdict="UNSUPPORTED", reason="no verdict recorded"
        )
        counts[v.verdict] += 1
        entries.append(KBEntry(**c.model_dump(), verdict=v))

    total = len(entries)
    rejected = counts["REFUTED"] + counts["UNSUPPORTED"]
    stats = {
        "total_claims": total,
        "confirmed": counts["CONFIRMED"],
        "refuted": counts["REFUTED"],
        "unsupported": counts["UNSUPPORTED"],
        "reject_rate": round(rejected / total, 3) if total else 0.0,
    }
    return entries, stats


def build_kb() -> Dict[str, object]:
    """Assemble data/kb.json from all per-doc claims + verdicts. Returns stats."""
    all_claims: List[Claim] = []
    all_verdicts: List[Verdict] = []
    for cp in sorted(config.CLAIMS_DIR.glob("*.json")):
        all_claims.extend(Claim(**c) for c in json.loads(cp.read_text()))
    vdir = config.DATA_DIR / "verdicts"
    for vp in sorted(vdir.glob("*.json")) if vdir.exists() else []:
        all_verdicts.extend(Verdict(**v) for v in json.loads(vp.read_text()))

    entries, stats = join_kb(all_claims, all_verdicts)
    config.KB_PATH.write_text(
        json.dumps([e.model_dump() for e in entries], indent=2)
    )
    return stats


def claim_doc_ids() -> List[str]:
    return sorted(p.stem for p in config.CLAIMS_DIR.glob("*.json"))
