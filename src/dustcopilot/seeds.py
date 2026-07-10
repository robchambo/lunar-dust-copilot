"""The pinned seed corpus.

These are the hand-verified anchor documents from the build spec. Every one was
confirmed reachable during design. Downloadable sources (NTRS + direct-URL PDFs)
are fetched and text-extracted; paywalled review papers are recorded as
metadata-only entries (title/citation) and never scraped.

doc_id values are short, stable slugs — they become the prefix of every
claim_id (f"{doc_id}:{n}"), so keep them terse and unique.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeedDoc:
    doc_id: str
    title: str
    kind: str          # "ntrs" | "url" | "metadata_only"
    ref: str           # NTRS citation id, direct PDF url, or citation string
    license_note: str


SEED_DOCS = [
    SeedDoc(
        doc_id="ROADMAP",
        title="NASA Dust Mitigation Technology Roadmap (Fall 2024)",
        kind="ntrs",
        ref="20240013978",
        license_note="NASA / NTRS — public domain (US Government work)",
    ),
    SeedDoc(
        doc_id="GAIER",
        title="The Effects of Lunar Dust on EVA Systems During the Apollo Missions "
        "(NASA-TM-2005-213610)",
        kind="url",
        ref="https://www.lpi.usra.edu/lunar/strategies/"
        "Gaier_NASA-TM-2005-213610_LunarDustEffectsEVAsystems.pdf",
        license_note="NASA Technical Memorandum — public domain (US Government work)",
    ),
    SeedDoc(
        doc_id="RAC",
        title="Evaluation of Materials and Surfaces for Lunar Regolith Adherence "
        "Characterization (RAC) Payload Samples",
        kind="ntrs",
        ref="20210024439",
        license_note="NASA / NTRS — public domain (US Government work)",
    ),
    SeedDoc(
        doc_id="TFAWS",
        title="Thermal Impacts of Lunar Dust for Rovers (TFAWS 2024)",
        kind="url",
        ref="https://tfaws.nasa.gov/wp-content/uploads/TFAWS2024-PT-4-Paper.pdf",
        license_note="NASA TFAWS proceedings — public domain (US Government work)",
    ),
    SeedDoc(
        doc_id="REGDB",
        title="An Open Database of Lunar Regolith and Simulants Properties "
        "(arXiv 2602.03829)",
        kind="url",
        ref="https://arxiv.org/pdf/2602.03829",
        license_note="arXiv preprint — check per-article license (typically CC-BY)",
    ),
    # Paywalled review papers: recorded for provenance, never full-text scraped.
    SeedDoc(
        doc_id="REV-CONVEYANCE",
        title="Working with lunar surface materials: Review and analysis of dust "
        "mitigation and regolith conveyance technologies (Acta Astronautica)",
        kind="metadata_only",
        ref="ScienceDirect S0094576522001965",
        license_note="Paywalled — metadata/abstract only; not ingested",
    ),
    SeedDoc(
        doc_id="REV-CURRENT",
        title="Current lunar dust mitigation techniques and future directions "
        "(Acta Astronautica)",
        kind="metadata_only",
        ref="ScienceDirect S0094576523004939",
        license_note="Paywalled — metadata/abstract only; not ingested",
    ),
]
