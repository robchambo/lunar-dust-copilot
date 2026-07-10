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

Under construction, by design step. **Implemented:** corpus ingestion (download +
per-page text extraction) and the pinned data models, with a green test suite.
**Next:** claim extraction (E1), adversarial verification (V1), synthesis + report,
and the grounded query CLI.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                       # pure-logic tests (no network / no API key needed)
dustcopilot ingest --seed    # downloads the pinned seed corpus into data/
```

`ingest --seed` fetches the hand-verified anchor documents (NASA Dust Mitigation
Roadmap, the Apollo EVA dust-effects TM, the RAC payload evaluation, a TFAWS
thermal-impacts paper, and an open regolith-properties database), extracts their
text page-by-page, and writes a provenance manifest to `corpus.json`. Paywalled
review papers are recorded for provenance but never scraped.

Later stages (`extract`, `verify`, `report`, `ask`) require an
`ANTHROPIC_API_KEY` and run cheap models (Haiku for extraction, Sonnet for
verification/query) under a `$15` per-run cost cap.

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
