"""Pure-logic tests for the pinned data models. No network, no API."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from dustcopilot.models import Claim, KBEntry, Verdict, extraction_tool_schema


def _valid_claim_kwargs() -> dict:
    return dict(
        claim_id="ROADMAP:1",
        doc_id="ROADMAP",
        technique="electrodynamic dust shield",
        category="active",
        target_system="optics_sensors",
        material_or_mechanism="travelling-wave electric field on transparent electrodes",
        test_environment="JSC-1A simulant, vacuum, 1g",
        maturity="lab_demo",
        quantitative_result="~90% dust removal",
        evidence_quote="the shield removed approximately 90% of deposited dust",
        source_location="p. 12",
    )


def test_valid_claim_constructs():
    claim = Claim(**_valid_claim_kwargs())
    assert claim.claim_id == "ROADMAP:1"
    assert claim.category == "active"


def test_quantitative_result_is_optional():
    kw = _valid_claim_kwargs()
    kw.pop("quantitative_result")
    claim = Claim(**kw)
    assert claim.quantitative_result is None


def test_invalid_category_rejected():
    kw = _valid_claim_kwargs()
    kw["category"] = "magic"
    with pytest.raises(ValidationError):
        Claim(**kw)


def test_invalid_target_system_rejected():
    kw = _valid_claim_kwargs()
    kw["target_system"] = "warp_core"
    with pytest.raises(ValidationError):
        Claim(**kw)


def test_invalid_maturity_rejected():
    kw = _valid_claim_kwargs()
    kw["maturity"] = "shipped"
    with pytest.raises(ValidationError):
        Claim(**kw)


def test_verdict_literal_enforced():
    with pytest.raises(ValidationError):
        Verdict(claim_id="ROADMAP:1", verdict="MAYBE", reason="unsure")


def test_kbentry_requires_verdict():
    kw = _valid_claim_kwargs()
    with pytest.raises(ValidationError):
        KBEntry(**kw)  # missing verdict
    entry = KBEntry(**kw, verdict=Verdict(
        claim_id="ROADMAP:1", verdict="CONFIRMED", reason="quote matches p.12"
    ))
    assert entry.verdict.verdict == "CONFIRMED"
    assert entry.technique == "electrodynamic dust shield"


def test_extraction_schema_drops_pipeline_assigned_keys():
    schema = extraction_tool_schema()
    props = schema["properties"]
    assert "claim_id" not in props
    assert "doc_id" not in props
    # A content field survives and stays required.
    assert "technique" in props
    assert "technique" in schema["required"]
    assert "claim_id" not in schema["required"]
