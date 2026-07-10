"""Pure synthesis: technique × target-system coverage matrix, and the diff of
that coverage against the NASA roadmap's stated gaps. No LLM, no I/O beyond
loading the tracked roadmap-gaps file.
"""

from __future__ import annotations

import json
from typing import Dict, List

from .. import config
from ..models import KBEntry

# Increasing capability maturity; "unknown" sits below everything.
MATURITY_ORDER = [
    "unknown", "concept", "lab_demo", "vacuum_demo", "flight_demo", "flown_operational",
]

# Coverage thresholds for the gap map.
THIN_MAX = 2  # 1-2 confirmed claims = thin; 0 = absent; 3+ = covered


def _max_maturity(values: List[str]) -> str:
    best = "unknown"
    for v in values:
        if MATURITY_ORDER.index(v) > MATURITY_ORDER.index(best):
            best = v
    return best


def confirmed_only(entries: List[KBEntry]) -> List[KBEntry]:
    return [e for e in entries if e.verdict.verdict == "CONFIRMED"]


def build_matrix(entries: List[KBEntry]) -> List[dict]:
    """Rows = technique (case-normalised), each with per-target-system cells.

    Only CONFIRMED entries contribute. Each cell carries the claim count, the
    highest maturity seen, and the claim_ids so the report can link to sources.
    """
    rows: Dict[str, dict] = {}
    for e in confirmed_only(entries):
        key = e.technique.strip().lower()
        row = rows.setdefault(key, {"technique": e.technique.strip(), "systems": {}, "total": 0})
        cell = row["systems"].setdefault(e.target_system, {"count": 0, "maturities": [], "claim_ids": []})
        cell["count"] += 1
        cell["maturities"].append(e.maturity)
        cell["claim_ids"].append(e.claim_id)
        row["total"] += 1

    out: List[dict] = []
    for row in rows.values():
        for sys, cell in row["systems"].items():
            cell["max_maturity"] = _max_maturity(cell.pop("maturities"))
        out.append(row)
    out.sort(key=lambda r: (-r["total"], r["technique"].lower()))
    return out


def load_roadmap_gaps() -> List[dict]:
    if not config.ROADMAP_GAPS_PATH.exists():
        return []
    return json.loads(config.ROADMAP_GAPS_PATH.read_text()).get("gaps", [])


def gap_map(entries: List[KBEntry], gaps: List[dict]) -> List[dict]:
    """For each roadmap gap, how much of THIS corpus addresses it.

    A confirmed claim addresses a gap if its target_system is in the gap's
    target_systems and (when the gap names a category) its category matches.
    Coverage in this seed corpus, not in all literature — see the report's limits.
    """
    confirmed = confirmed_only(entries)
    results: List[dict] = []
    for gap in gaps:
        systems = set(gap.get("target_systems", []))
        category = gap.get("category")
        hits = [
            e
            for e in confirmed
            if e.target_system in systems and (category is None or e.category == category)
        ]
        n = len(hits)
        flag = "absent" if n == 0 else ("thin" if n <= THIN_MAX else "covered")
        results.append(
            {
                "id": gap["id"],
                "area": gap["area"],
                "source": gap.get("source", ""),
                "page": gap.get("page"),
                "coverage": n,
                "flag": flag,
                "claim_ids": [e.claim_id for e in hits],
            }
        )
    # Surface the least-covered gaps first — that's the actionable signal.
    order = {"absent": 0, "thin": 1, "covered": 2}
    results.sort(key=lambda r: (order[r["flag"]], r["id"]))
    return results
