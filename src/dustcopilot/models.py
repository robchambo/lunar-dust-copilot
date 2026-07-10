"""Pinned data models — the single source of truth for the pipeline's shapes.

These schemas are the contract between every stage. The extractor emits Claims,
the verifier attaches a Verdict, and a confirmed Claim+Verdict becomes a KBEntry.

Note (deviation from the build spec, justified by environment): the spec wrote
optional fields as ``str | None``. This machine only has Python 3.9, where PEP-604
union syntax is not evaluable at runtime, so we use ``Optional[str]`` plus
``from __future__ import annotations``. The shapes are identical.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel

# Vocabularies (closed sets keep the knowledge base pivotable).
Category = Literal["active", "passive", "operational", "characterization"]

# target_system: the nine Apollo dust-impact categories (Gaier, NASA-TM-2005-213610)
# distilled to spacecraft systems, plus landing_plume and a general catch-all.
TargetSystem = Literal[
    "seals",
    "radiators_thermal",
    "EVA_suits",
    "optics_sensors",
    "mechanisms",
    "solar_arrays",
    "habitat_airlock",
    "health_human",
    "landing_plume",
    "general",
]

Maturity = Literal[
    "concept",
    "lab_demo",
    "vacuum_demo",
    "flight_demo",
    "flown_operational",
    "unknown",
]

VerdictType = Literal["CONFIRMED", "REFUTED", "UNSUPPORTED"]


class Claim(BaseModel):
    """One structured engineering claim extracted from a single source document."""

    claim_id: str            # f"{doc_id}:{n}"
    doc_id: str
    technique: str           # e.g. "electrodynamic dust shield"
    category: Category
    target_system: TargetSystem
    material_or_mechanism: str
    test_environment: str    # simulant name, vacuum/ambient, gravity — verbatim-ish
    maturity: Maturity
    quantitative_result: Optional[str] = None
    evidence_quote: str      # <= 50 words, verbatim from source
    source_location: str     # page / section, so a human can find it


class Verdict(BaseModel):
    """The adversarial verifier's ruling on a single Claim."""

    claim_id: str
    verdict: VerdictType     # UNSUPPORTED = quote not found / garbled
    reason: str


class KBEntry(Claim):
    """A Claim with its Verdict attached — the unit stored in the knowledge base."""

    verdict: Verdict


# ---------------------------------------------------------------------------
# Extraction-tool schema helper.
#
# The E1 extraction agent (step 4) emits claim *content* without claim_id/doc_id,
# which the pipeline assigns. Exposing that reduced schema here keeps the tool
# definition in lock-step with Claim, so the two can never drift.
# ---------------------------------------------------------------------------
_ASSIGNED_BY_PIPELINE = {"claim_id", "doc_id"}


def extraction_tool_schema() -> dict:
    """JSON schema for a single extracted claim, minus pipeline-assigned keys."""
    schema = Claim.model_json_schema()
    for key in _ASSIGNED_BY_PIPELINE:
        schema.get("properties", {}).pop(key, None)
    schema["required"] = [
        k for k in schema.get("required", []) if k not in _ASSIGNED_BY_PIPELINE
    ]
    return schema
