"""Pure-logic tests for the extract/verify pipeline. No network, no API."""

from __future__ import annotations

from types import SimpleNamespace
from typing import get_args

from dustcopilot.extract.extractor import build_extraction_schema, chunk_pages
from dustcopilot.extract.verifier import join_kb, select_context
from dustcopilot.llm import _usd_for
from dustcopilot.models import Category, Claim, Maturity, TargetSystem, Verdict


# --- extraction schema -----------------------------------------------------

def test_extraction_schema_excludes_pipeline_keys_and_matches_literals():
    schema = build_extraction_schema()
    item = schema["properties"]["claims"]["items"]
    props = item["properties"]
    assert "claim_id" not in props and "doc_id" not in props
    assert set(item["required"]) == set(props)  # every field required
    assert props["category"]["enum"] == list(get_args(Category))
    assert props["target_system"]["enum"] == list(get_args(TargetSystem))
    assert props["maturity"]["enum"] == list(get_args(Maturity))
    # optional field is nullable, not dropped
    assert props["quantitative_result"] == {"anyOf": [{"type": "string"}, {"type": "null"}]}


# --- chunking --------------------------------------------------------------

def _pages(n, size):
    return [{"page": i, "text": "x" * size} for i in range(1, n + 1)]


def test_chunk_pages_groups_under_limit_with_labels():
    chunks = chunk_pages(_pages(5, 100), max_chars=250)
    assert len(chunks) >= 2
    for label, text in chunks:
        assert text.startswith("[page ")
        assert len(text) <= 250 or text.count("[page ") == 1  # single oversized page ok
    assert chunks[0][0].startswith("p1")


def test_chunk_pages_oversized_single_page_is_its_own_chunk():
    chunks = chunk_pages(_pages(2, 500), max_chars=200)
    assert len(chunks) == 2
    assert chunks[0][0] == "p1" and chunks[1][0] == "p2"


# --- verifier context selection -------------------------------------------

def _claim(**kw):
    base = dict(
        claim_id="D:0", doc_id="D", technique="t", category="active",
        target_system="seals", material_or_mechanism="m", test_environment="e",
        maturity="lab_demo", evidence_quote="the shield removed dust",
        source_location="p. 5",
    )
    base.update(kw)
    return Claim(**base)


def test_select_context_windows_around_cited_page():
    pages = [{"page": i, "text": f"content page {i}"} for i in range(1, 11)]
    ctx = select_context(pages, _claim(source_location="p. 5"))
    assert "[page 3]" in ctx and "[page 7]" in ctx
    assert "[page 2]" not in ctx and "[page 8]" not in ctx


def test_select_context_falls_back_to_quote_page_when_no_number():
    pages = [{"page": i, "text": f"page {i} filler"} for i in range(1, 6)]
    pages[3]["text"] = "here the shield removed dust effectively"
    ctx = select_context(pages, _claim(source_location="section on shields"))
    assert "[page 4]" in ctx


def test_select_context_caps_length():
    pages = [{"page": 1, "text": "z" * 50_000}]
    ctx = select_context(pages, _claim(source_location="p. 1"))
    assert len(ctx) <= 12_000


def test_select_context_quote_location_beats_drifted_citation():
    # The quote really lives on page 8, but the model mis-cited "p. 2".
    pages = [{"page": i, "text": f"page {i} filler"} for i in range(1, 11)]
    pages[7]["text"] = "the shield removed dust from the radiator surface"
    ctx = select_context(
        pages, _claim(source_location="p. 2", evidence_quote="the shield removed dust")
    )
    assert "[page 8]" in ctx        # centred on the true quote page
    assert "[page 2]" not in ctx    # not on the drifted citation


# --- knowledge-base join ---------------------------------------------------

def test_join_kb_counts_and_reject_rate():
    claims = [_claim(claim_id=f"D:{i}") for i in range(4)]
    verdicts = [
        Verdict(claim_id="D:0", verdict="CONFIRMED", reason="ok"),
        Verdict(claim_id="D:1", verdict="REFUTED", reason="wrong number"),
        Verdict(claim_id="D:2", verdict="UNSUPPORTED", reason="quote missing"),
        # D:3 has no verdict → treated as UNSUPPORTED
    ]
    entries, stats = join_kb(claims, verdicts)
    assert len(entries) == 4
    assert stats == {
        "total_claims": 4, "confirmed": 1, "refuted": 1,
        "unsupported": 2, "reject_rate": 0.75,
    }


def test_join_kb_empty():
    _, stats = join_kb([], [])
    assert stats["total_claims"] == 0 and stats["reject_rate"] == 0.0


# --- cost math -------------------------------------------------------------

def test_usd_for_haiku_and_default():
    usage = SimpleNamespace(input_tokens=1_000_000, output_tokens=1_000_000,
                            cache_read_input_tokens=0, cache_creation_input_tokens=0)
    # Haiku: $1 in + $5 out per M
    assert abs(_usd_for("claude-haiku-4-5-20251001", usage) - 6.0) < 1e-9
    # unknown model → conservative default $3/$15
    assert abs(_usd_for("something-else", usage) - 18.0) < 1e-9


def test_usd_for_includes_cache_tokens():
    usage = SimpleNamespace(input_tokens=0, output_tokens=0,
                            cache_read_input_tokens=1_000_000, cache_creation_input_tokens=0)
    assert abs(_usd_for("claude-sonnet-5", usage) - 3.0) < 1e-9
