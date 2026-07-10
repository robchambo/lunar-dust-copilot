# Lunar Dust Research Copilot

An agentic pipeline over the **public** lunar dust-mitigation literature. It
ingests NASA/technical documents, uses LLM agents to extract structured
engineering claims, **adversarially verifies each claim against its own source
passage**, and synthesises a citation-linked knowledge base plus a coverage/gap
map versus NASA's Dust Mitigation Technology Roadmap.

It does **not** invent mitigation techniques or make engineering claims of its
own. It structures and fact-checks what the published literature already says —
so a domain expert spends minutes, not hours, finding and cross-referencing prior
results. Public sources only; nothing proprietary.

> Built as a worked demonstration of applied AI engineering: multi-agent
> extraction, adversarial verification to suppress hallucinated findings, honest
> "not in corpus" answering, checkpointed/resumable runs, and a hard cost cap.

## Status

Full pipeline implemented — ingest → extract → verify → synthesise → query — with a
green test suite (pure logic; the LLM stages are exercised on your own credentials).

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                       # pure-logic tests (no network / no API key needed)

dustcopilot ingest --seed    # download + text-extract the pinned corpus (no API)
export ANTHROPIC_API_KEY=sk-ant-...
dustcopilot extract          # E1 (Haiku): structured claims  — seed corpus ≈ pennies
dustcopilot verify           # V1 (Sonnet): adversarial check + build the knowledge base
dustcopilot report           # matrix + gap map → examples/report.html   (no API cost)
dustcopilot ask "how is dust removed from optics?"   # grounded answer over confirmed claims
```

`ingest --seed` fetches the hand-verified anchor documents (NASA Dust Mitigation
Roadmap, the Apollo EVA dust-effects TM, the RAC payload evaluation, a TFAWS
thermal-impacts paper, and an open regolith-properties database), extracts their
text page-by-page, and writes a provenance manifest to `corpus.json`. Paywalled
review papers are recorded for provenance but never scraped.

The LLM stages (`extract`, `verify`, `ask`) authenticate with **your own**
credentials — an `ANTHROPIC_API_KEY`, or an `ant auth login` profile — and run
cheap models (Haiku for extraction, Sonnet for verification/query) under a `$15`
per-run cost cap that survives resumes. No key is ever committed.

### Evidence you can read without running anything

`dustcopilot report` writes a self-contained, citation-linked `examples/report.html`
(plus `report.md` and a `knowledge-base.json` snapshot). Those committed artifacts
show the results — the verified matrix, the roadmap gap map, and the headline
reject rate — so a reader never has to run the pipeline. `roadmap_gaps.json` is
hand-transcribed from the roadmap PDF (STMD shortfalls + priorities, with page refs).

## Design notes

- **Python 3.9-compatible** (this build targets the interpreter available on the
  author's machine); pydantic v2 for all schemas.
- **Every source claim is verified before it enters the knowledge base.** The
  refute/unsupported rate of that pass is reported as a headline honesty metric.
- **Grounded answers only** — the query stage answers from confirmed knowledge-base
  entries with inline citations, or says the answer is not in the corpus.
- Retrieval is deliberately simple (keyword scoring, no vector store) for v1; the
  scaling path is noted rather than prematurely built.

## Sources

All documents are public. See `corpus.json` after ingestion for the full list
with licences (NASA/NTRS works are public domain; the regolith database is an
arXiv preprint).
