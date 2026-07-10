"""Pure-logic tests for matrix, gap map, retrieval, and HTML rendering. No API."""

from __future__ import annotations

from dustcopilot.models import KBEntry, Verdict
from dustcopilot.query.engine import retrieve
from dustcopilot.synthesize import matrix as mtx
from dustcopilot.synthesize import report as rpt


def _kb(cid, technique="electrodynamic dust shield", system="optics_sensors",
        category="active", maturity="lab_demo", verdict="CONFIRMED", quant=None,
        quote="removed dust"):
    return KBEntry(
        claim_id=cid, doc_id=cid.split(":")[0], technique=technique, category=category,
        target_system=system, material_or_mechanism="mechanism", test_environment="JSC-1A, vacuum",
        maturity=maturity, quantitative_result=quant, evidence_quote=quote, source_location="p. 5",
        verdict=Verdict(claim_id=cid, verdict=verdict, reason="r"),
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
    for token in ("Coverage matrix", "Gap map", "reject rate", "ntrs.nasa.gov", "electrodynamic dust shield"):
        assert token in html
