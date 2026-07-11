# Case study — lunar-dust-copilot

**Can you trust an LLM to read technical literature? I built a tool to answer that with a
number instead of an opinion — then had to catch my own tool being wrong three times before
the number was trustworthy.**

This document is the honest account of that process. The companion artifact,
[`examples/report.html`](examples/report.html), shows the results; this explains how they
were produced, what went wrong on the way, and why the detours are the point.

---

## What it is

A pipeline that reads public NASA lunar dust-mitigation documents and produces a **verified,
cited knowledge base**:

1. **Ingest** — download five public sources (NASA's Dust Mitigation Technology Roadmap,
   the Apollo dust-effects technical memorandum, the RAC materials-adherence payload paper,
   a TFAWS thermal-impacts paper, an open regolith-properties database), extract text
   page-by-page, record provenance (SHA-256, licence).
2. **Extract** — a fast model (Haiku) pulls structured claims against a fixed schema: the
   technique, the target system, the maturity, a verbatim evidence quote, and a page reference.
3. **Verify** — a second model (Sonnet) is shown **only each claim and the passage it cites —
   never the extractor's reasoning** — and must find that the passage actually supports the
   specific assertion. Contradicted or unverifiable claims are dropped, not displayed.
4. **Synthesise** — surviving claims become a technique × target-system coverage matrix and a
   gap map against the roadmap's own stated capability shortfalls (transcribed with page
   references from the roadmap PDF).
5. **Query** — a grounded `ask` command answers only from confirmed claims, cites them inline,
   and returns an explicit *"not in corpus"* rather than guessing.

Engineering around the models: a hard **$15 per-run cost cap** enforced from an on-disk spend
log (so it survives restarts), per-document checkpointing (interrupted runs resume without
re-paying for finished work), structured-output schemas derived from the validated data model
(so the wire contract can't drift), and a 28-test suite over all the pure logic. ~1,900 lines
of Python; the full pipeline over the demo corpus cost **$7.52 across 435 API calls** —
including every re-run described below.

**Scope, honestly:** this is a method demonstration on a deliberately small, fully public
corpus — five documents, chosen so nothing sensitive is anywhere near it. It is not a survey
of dust-mitigation research, and I am not a dust engineer. The method is corpus-agnostic: the
same verification layer applies to any body of technical documents an engineering team needs
to trust an LLM with.

## The result

From 107 extracted claims:

| Verdict | Count | Meaning |
|---|---:|---|
| Confirmed | **95** | faithful to their cited source |
| Refuted | **4** | their own source **contradicts** them |
| Unsupported | **8** | the cited quote isn't in the source |

**12 of 107 claims (11%) could not be trusted — and they were indistinguishable from the 95
that could.** Same confidence, same citations. The refuted ones are the dangerous kind, because
they're subtle:

- The model reported a mechanical brush as **"most effective among tested removal methods"** —
  its own cited passage ranks it **second**, behind the jet-and-plate.
- It reported that dust covers on suit wrist rings **"reduced stiffening"** — the source states
  the stiffening problem **persisted despite them**.
- It described a thermal model as **nonlinear** — the cited equations are explicitly **linear**
  combinations.

No plausibility filter catches these; a human skimming misses them. Checking each claim against
its own source is what separates them — which is the whole argument for the verification layer.

## The part that matters: I had to catch my own tool three times

The first number the pipeline produced was wrong. So were the next two. Each time, the built-in
sanity band (reject rates near 0% or above 60% trigger a warning) or a manual audit of the
verdicts exposed a different flaw in **my instrument, not the literature**:

| Run | Reject rate | What the audit found | Fix |
|---|---:|---|---|
| 1 | 75% | 33 of 37 "unsupported" quotes **were in the source** — the verifier's context window was centred on the extractor's cited page number, which drifts in long documents | Locate the verbatim quote in the document and centre the window on where it actually is |
| 2 | 52% | Over-refusal: verdict reasons literally began *"the quote is accurate…"* then rejected on missing nuance | Refute only nameable contradictions; confirm faithful-but-imprecise |
| 3 | 11% | Over-confirmation: with reasoning disabled to save cost, the judge pattern-matched "on-topic quote → confirm" — it confirmed the brush-ranking claim **while quoting the sentence that contradicts it** | Enable reasoning; require the passage to support the *specific* assertion (figure, ranking, direction) |
| 4 | **11%** | Audit of both piles: every refutation a genuine contradiction; spot-checked confirmations hold | — accepted |

Runs 3 and 4 report the same topline number. One is rubber-stamping; the other is real. **You
cannot tell which from the number** — only from auditing the verdicts underneath it. That is
the deepest lesson this project has to offer about putting LLMs in front of engineers, and it's
why I stopped tuning only after the audit passed in both directions, not when the number looked
good.

## Why I built it this way

I'm applying the same discipline I'd bring to an AI-enablement role: the barrier to engineers
adopting AI tools isn't capability, it's trust — and trust is earned with measurement,
verification, and honest failure reporting, not demos. Concretely, this project demonstrates:

- **Verification as architecture, not prompting** — a blind second judge, grounded in the cited
  passage, with drop-on-fail semantics and an auditable verdict log.
- **Eval discipline** — refusing to ship a metric until it survived adversarial checks against
  both failure modes (false rejection *and* false confirmation).
- **Cost governance** — model tiering (Haiku extracts, Sonnet judges), a hard budget cap wired
  to an on-disk ledger, resumable checkpoints. Total spend for everything: $7.52.
- **Honest reporting** — the report states its demo scope in the second paragraph, defines every
  verdict bucket, and shows the caught errors verbatim rather than asserting them.

## How it was built

The pipeline was designed spec-first — pinned schemas, prompts, model policy, and execution
order written before implementation — and then built by directing AI coding agents against that
spec, with every stage landed as a tested, committed checkpoint (13 commits, 28 tests). The
verification-tuning loop above was driven by manually auditing the tool's own outputs between
runs. Total wall-clock from empty directory to the final report: about a day of directed
sessions.

## Limits

Five public documents; paywalled reviews recorded as metadata only, never scraped. Retrieval in
the `ask` command is keyword-based (no embeddings) — a documented scaling path, not a hidden
weakness. Verdicts are themselves model judgments: the audit process above raises confidence,
it does not confer certainty. And the author is not a dust-mitigation engineer — this tool is
for the people who are.
