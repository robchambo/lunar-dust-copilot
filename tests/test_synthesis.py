"""Pure-logic tests for matrix, gap map, retrieval, and HTML rendering. No API."""

from __future__ import annotations

from dustcopilot.models import KBEntry, Verdict
from dustcopilot.query.engine import retrieve
from dustcopilot.synthesize import matrix as mtx
from dustcopilot.synthesize import report as rpt


def _kb(cid, technique="electrodynamic dust shield", system="optics_sensors",
        category="active", maturity="lab_demo", verdict="CONFIRMED", quant=None,
        quote="removed dust", reason="r"):
    return KBEntry(
        claim_id=cid, doc_id=cid.split(":")[0], technique=technique, category=category,
        target_system=system, material_or_mechanism="mechanism", test_environment="JSC-1A, vacuum",
        maturity=maturity, quantitative_result=quant, evidence_quote=quote, source_location="p. 5",
        verdict=Verdict(claim_id=cid, verdict=verdict, reason=reason),
    )


def test_build_matrix_uses_confirmed_only_and_max_maturity():
    entries = [
        _kb("A:0", maturity="concept"),
        _kb("A:1", maturity="vacuum_demo"),          # same technique+system → merges
        _kb("A:2", verdict="REFUTED"),               # excluded
        _kb("A:3", technique="brush", system="seals", maturity="lab_demo"),
    ]
    matrix = mtx.build_matrix(entries)
    eds = next(r for r in matrix if r["technique"] == "electrodynamic dust shield")
    cell = eds["systems"]["optics_sensors"]
    assert cell["count"] == 2                          # the two confirmed EDS claims
    assert cell["max_maturity"] == "vacuum_demo"       # highest of concept/vacuum_demo
    assert matrix[0]["total"] >= matrix[-1]["total"]   # sorted by coverage desc


def test_gap_map_flags_and_ordering():
    entries = [_kb(f"A:{i}", system="optics_sensors", category="active") for i in range(3)]
    gaps = [
        {"id": "COV", "area": "covered gap", "category": "active",
         "target_systems": ["optics_sensors"], "source": "s", "page": 1},
        {"id": "ABS", "area": "absent gap", "category": "passive",
         "target_systems": ["seals"], "source": "s", "page": 2},
        {"id": "THIN", "area": "thin gap", "category": "active",
         "target_systems": ["optics_sensors"], "source": "s", "page": 3,
         "_note": "category active but only via a 1-claim subset"},
    ]
    # make THIN genuinely thin: 1 claim on solar_arrays
    entries.append(_kb("B:0", system="solar_arrays", category="active"))
    gaps[2]["target_systems"] = ["solar_arrays"]
    res = mtx.gap_map(entries, gaps)
    flags = {r["id"]: r["flag"] for r in res}
    assert flags["COV"] == "covered"      # 3 hits
    assert flags["ABS"] == "absent"       # 0 hits
    assert flags["THIN"] == "thin"        # 1 hit
    assert res[0]["flag"] == "absent"     # least-covered first


def test_retrieve_ranks_relevant_and_refuses_on_empty_question():
    entries = [
        _kb("A:0", technique="electrodynamic dust shield", system="optics_sensors"),
        _kb("A:1", technique="mechanical brush", system="seals"),
    ]
    hits = retrieve(entries, "how do electrodynamic shields clear optics?")
    assert hits and hits[0].technique == "electrodynamic dust shield"
    assert retrieve(entries, "") == []


def test_render_html_smoke_contains_sections():
    entries = [_kb("ROADMAP:0")]
    corpus = [{"doc_id": "ROADMAP", "title": "NASA Roadmap", "kind": "ntrs",
               "url": "https://ntrs.nasa.gov/x", "n_pages": 27, "license_note": "public domain"}]
    matrix = mtx.build_matrix(entries)
    gaps = mtx.gap_map(entries, [
        {"id": "SF-1", "area": "a gap", "category": "active",
         "target_systems": ["optics_sensors"], "source": "STMD", "page": 5}])
    stats = {"total_claims": 1, "confirmed": 1, "refuted": 0, "unsupported": 0, "reject_rate": 0.0}
    html = rpt.render_html(entries, corpus, matrix, gaps, stats)
    assert html.startswith("<!doctype html>")
    for token in (
        "Can you trust an LLM",         # hero question
        "the layer that catches it",    # hero deck
        "method demonstration",         # honest demo framing
        "corpus-agnostic",              # Blue-Origin-relevant value line
        "verified faithful to source",  # reliability headline tile
        "Coverage of NASA's stated gaps",
        "ntrs.nasa.gov",                # citation link
        "electrodynamic dust shield",   # a claim
    ):
        assert token in html, token


def test_select_refuted_examples_picks_distinct_docs_with_real_reasons():
    entries = [
        _kb("A:0", verdict="CONFIRMED"),
        _kb("A:1", verdict="REFUTED", reason="the source says 90% of particles above 10 microns, not 90% overall"),
        _kb("B:0", verdict="REFUTED", reason="the passage names EVA suits, not the radiator system claimed here"),
        _kb("C:0", verdict="REFUTED", reason="short"),  # reason too short → skipped
    ]
    picks = rpt.select_refuted_examples(entries, n=2)
    assert {p.doc_id for p in picks} == {"A", "B"}     # distinct docs, substantive reasons


def test_render_html_shows_caught_in_the_act_example():
    entries = [
        _kb("ROADMAP:0", verdict="CONFIRMED"),
        _kb("GAIER:0", technique="boot brushing", quant="90% removal", verdict="REFUTED",
            quote="crews brushed the suits", reason="the passage says brushing was only partly effective and left fines embedded"),
    ]
    corpus = [{"doc_id": "GAIER", "title": "Apollo TM", "kind": "url",
               "url": "https://example.gov/gaier", "n_pages": 74, "license_note": "public domain"}]
    html = rpt.render_html(entries, corpus, mtx.build_matrix(entries), [], {
        "total_claims": 2, "confirmed": 1, "refuted": 1, "unsupported": 0, "reject_rate": 0.5})
    assert "Caught in the act" in html
    assert "Verifier rejected it" in html
    assert "only partly effective" in html   # the real reason is shown verbatim
