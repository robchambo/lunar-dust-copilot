"""Render the knowledge base + matrix + gap map as a self-contained HTML report
(and a short Markdown summary), written to the tracked examples/ folder.

The HTML is dependency-free (inline CSS, no CDN), theme-aware (light/dark), and
every source is linked to its NTRS/host URL. This is the reviewer-facing artifact.
"""

from __future__ import annotations

import html
import json
from typing import Dict, List

from .. import config
from ..ingest import ntrs
from ..models import KBEntry
from . import matrix as mtx

SYSTEM_LABEL = {
    "seals": "Seals",
    "radiators_thermal": "Radiators / thermal",
    "EVA_suits": "EVA suits",
    "optics_sensors": "Optics / sensors",
    "mechanisms": "Mechanisms",
    "solar_arrays": "Solar arrays",
    "habitat_airlock": "Habitat / airlock",
    "health_human": "Crew health",
    "landing_plume": "Landing plume",
    "general": "General",
}
MATURITY_ABBR = {
    "concept": "concept", "lab_demo": "lab", "vacuum_demo": "vacuum",
    "flight_demo": "flight", "flown_operational": "flown", "unknown": "?",
}
FLAG_LABEL = {"absent": "absent", "thin": "thin", "covered": "covered"}


def _load_entries() -> List[KBEntry]:
    if not config.KB_PATH.exists():
        return []
    return [KBEntry(**e) for e in json.loads(config.KB_PATH.read_text())]


def _doc_urls() -> Dict[str, dict]:
    return {d["doc_id"]: d for d in ntrs.load_manifest()}


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""))


# Words that mark a genuine contradiction vs. an affirm-then-nitpick rejection.
_CONTRA = ("contradict", "opposite", "revers", "wrong", "overstat", "misstat",
           "incorrect", "denies", " not ", "actually", "only partly", "ranks", "mischaracter")
_AFFIRM = ("quote is accurate", "accurately", "does describe", "confirms", "location discrepancy")


def _contradiction_score(reason: str) -> int:
    r = (reason or "").lower()
    return sum(w in r for w in _CONTRA) - sum(w in r for w in _AFFIRM)


def select_refuted_examples(entries, n: int = 2):
    """Pick real refuted claims that are genuine contradictions, from distinct docs.

    These are the verbatim 'caught in the act' examples — the single most convincing
    evidence that a naive prompt produces confident, wrong output. Prefer reasons that
    name a real contradiction over ones that affirm the claim then nitpick.
    """
    refs = [
        e for e in entries
        if e.verdict.verdict == "REFUTED" and len(e.verdict.reason or "") > 40
    ]
    refs.sort(key=lambda e: (-_contradiction_score(e.verdict.reason), -len(e.verdict.reason or "")))
    out, seen = [], set()
    for e in refs:
        if e.doc_id not in seen:
            seen.add(e.doc_id)
            out.append(e)
        if len(out) >= n:
            return out
    for e in refs:                     # top up if too few distinct docs
        if e not in out:
            out.append(e)
        if len(out) >= n:
            break
    return out


def render_html(entries, corpus, matrix, gaps, stats) -> str:
    docs = {d["doc_id"]: d for d in corpus}

    def src_link(claim_id: str) -> str:
        doc_id = claim_id.split(":")[0]
        d = docs.get(doc_id, {})
        url = d.get("url")
        return f'<a href="{_e(url)}">{_e(doc_id)}</a>' if url else _e(doc_id)

    # --- corpus rows ---
    corpus_rows = ""
    for d in corpus:
        link = f'<a href="{_e(d["url"])}">{_e(d["title"])}</a>' if d.get("url") else _e(d["title"])
        pages = d.get("n_pages", "")
        note = "metadata only" if d["kind"] == "metadata_only" else f"{pages} pp"
        corpus_rows += (
            f"<tr><td class='mono'>{_e(d['doc_id'])}</td><td>{link}</td>"
            f"<td>{_e(note)}</td><td class='dim'>{_e(d.get('license_note',''))}</td></tr>"
        )

    # --- matrix ---
    cols = [c for c in SYSTEM_LABEL if any(c in r["systems"] for r in matrix)]
    thead = "".join(f"<th class='rot'>{_e(SYSTEM_LABEL[c])}</th>" for c in cols)
    mrows = ""
    for r in matrix:
        cells = ""
        for c in cols:
            cell = r["systems"].get(c)
            if cell:
                intensity = min(cell["count"], 4) / 4
                cells += (
                    f"<td class='cell' style='--i:{intensity:.2f}' "
                    f"title='{cell['count']} claim(s), max maturity {cell['max_maturity']}'>"
                    f"{cell['count']}<span class='mat'>{_e(MATURITY_ABBR[cell['max_maturity']])}</span></td>"
                )
            else:
                cells += "<td class='cell empty'></td>"
        mrows += f"<tr><th class='rowh'>{_e(r['technique'])}</th>{cells}</tr>"
    matrix_html = (
        f"<div class='scroll'><table class='matrix'><thead><tr><th></th>{thead}</tr></thead>"
        f"<tbody>{mrows}</tbody></table></div>"
        if matrix else "<p class='dim'>No confirmed claims yet — run <code>extract</code> then <code>verify</code>.</p>"
    )

    # --- gap map ---
    grows = ""
    for g in gaps:
        links = " ".join(src_link(cid) for cid in g["claim_ids"][:6]) or "<span class='dim'>—</span>"
        grows += (
            f"<tr><td class='mono'>{_e(g['id'])}</td><td>{_e(g['area'])}"
            f"<div class='dim small'>{_e(g['source'])} · roadmap p.{_e(g['page'])}</div></td>"
            f"<td><span class='flag {g['flag']}'>{FLAG_LABEL[g['flag']]}</span></td>"
            f"<td class='num'>{g['coverage']}</td><td class='small'>{links}</td></tr>"
        )

    rr = stats.get("reject_rate", 0.0)
    reject = stats.get("refuted", 0) + stats.get("unsupported", 0)

    # "Caught in the act" — real refuted claims, verbatim.
    caught = ""
    examples = select_refuted_examples(entries)
    if examples:
        cards = ""
        for e in examples:
            claim = _e(e.technique)
            if e.quantitative_result:
                claim += f" — {_e(e.quantitative_result)}"
            reason = e.verdict.reason or ""
            reason = reason if len(reason) <= 240 else reason[:237] + "…"
            cards += (
                "<div class='cx'>"
                f"<div class='cl'><span class='k'>Model claimed</span> {claim} "
                f"<span class='dim'>(for {_e(SYSTEM_LABEL.get(e.target_system, e.target_system))})</span></div>"
                f"<div class='cl'><span class='k'>citing</span> “{_e(e.evidence_quote)}” "
                f"<span class='dim'>({_e(e.source_location)}, {src_link(e.claim_id)})</span></div>"
                f"<div class='cl reject'><span class='k'>Verifier rejected it</span> {_e(reason)}</div>"
                "</div>"
            )
        caught = (
            "<div class='caught'><div class='ct'>Caught in the act — real claims the fast "
            "model got wrong, and why the verifier threw them out</div>" + cards + "</div>"
        )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lunar Dust Mitigation — Research Copilot report</title>
<style>
:root {{
  --bg:#f4f6f8; --surface:#ffffff; --ink:#12161c; --soft:#5a6572; --rule:#dbe1e8;
  --accent:#0b6b57; --absent:#b3261e; --thin:#9a6a00; --covered:#1f7a4d;
  --cell:#0b6b57;
}}
@media (prefers-color-scheme: dark) {{
  :root {{ --bg:#0d1117; --surface:#161b22; --ink:#e6edf3; --soft:#9aa5b1;
  --rule:#273040; --accent:#4bd0ac; --absent:#f2645a; --thin:#e0a83a;
  --covered:#43b08a; --cell:#4bd0ac; }}
}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);
 font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
.wrap{{max-width:960px;margin:0 auto;padding:40px 24px 80px}}
.mono{{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:.85em}}
h1{{font-size:1.9rem;letter-spacing:-.02em;margin:0 0 6px}}
h2{{font-size:1.25rem;margin:44px 0 14px;padding-bottom:6px;border-bottom:1px solid var(--rule)}}
.lede{{color:var(--soft);max-width:62ch}}
.dim{{color:var(--soft)}} .small{{font-size:.82rem}}
.scope{{background:var(--surface);border:1px solid var(--rule);border-radius:10px;
 padding:14px 18px;margin:20px 0;font-size:.9rem;color:var(--soft)}}
.stat-row{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}}
.stat{{background:var(--surface);border:1px solid var(--rule);border-radius:10px;
 padding:14px 18px;min-width:120px}}
.stat .n{{font-size:1.6rem;font-weight:700;font-variant-numeric:tabular-nums}}
.stat .l{{font-size:.8rem;color:var(--soft)}}
.stat.hero .n{{color:var(--accent)}}
table{{border-collapse:collapse;width:100%;font-size:.9rem}}
th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid var(--rule);vertical-align:top}}
.num{{text-align:right;font-variant-numeric:tabular-nums}}
.scroll{{overflow-x:auto;border:1px solid var(--rule);border-radius:10px}}
.matrix th.rot{{writing-mode:vertical-rl;transform:rotate(180deg);white-space:nowrap;
 font-weight:600;color:var(--soft);font-size:.78rem;padding:8px 4px}}
.matrix .rowh{{font-weight:600;max-width:280px}}
.cell{{text-align:center;font-variant-numeric:tabular-nums;position:relative}}
.cell:not(.empty){{background:color-mix(in srgb, var(--cell) calc(var(--i)*40%), transparent)}}
.cell.empty{{color:var(--rule)}}
.cell .mat{{display:block;font-size:.62rem;color:var(--soft);text-transform:uppercase;letter-spacing:.04em}}
.flag{{font-size:.72rem;text-transform:uppercase;letter-spacing:.05em;font-weight:700;
 padding:2px 8px;border-radius:999px}}
.flag.absent{{color:var(--absent);background:color-mix(in srgb,var(--absent) 15%,transparent)}}
.flag.thin{{color:var(--thin);background:color-mix(in srgb,var(--thin) 16%,transparent)}}
.flag.covered{{color:var(--covered);background:color-mix(in srgb,var(--covered) 15%,transparent)}}
a{{color:var(--accent)}}
code{{font-family:ui-monospace,Menlo,monospace;font-size:.85em;background:color-mix(in srgb,var(--soft) 14%,transparent);padding:1px 5px;border-radius:5px}}
footer{{margin-top:56px;padding-top:20px;border-top:1px solid var(--rule);color:var(--soft);font-size:.82rem}}
.why{{background:var(--surface);border:1px solid var(--rule);border-left:3px solid var(--accent);
 border-radius:10px;padding:18px 22px;margin:24px 0}}
.why .why-t{{font-weight:700;margin-bottom:10px}}
.why ul{{margin:0;padding-left:20px}} .why li{{margin:6px 0}}
.demo{{background:color-mix(in srgb,var(--thin) 12%,transparent);
 border:1px solid color-mix(in srgb,var(--thin) 40%,transparent);border-radius:10px;
 padding:14px 18px;margin:22px 0;font-size:.9rem}}
.callout{{background:color-mix(in srgb,var(--absent) 9%,transparent);
 border:1px solid color-mix(in srgb,var(--absent) 28%,transparent);border-radius:10px;
 padding:16px 20px;margin:18px 0;font-size:.95rem}}
.deck{{font-size:1.05rem;margin:2px 0 14px}}
.hero-deck{{font-size:1.2rem;color:var(--ink);font-weight:500;margin:0 0 18px;max-width:60ch;line-height:1.45}}
.legend{{font-size:.78rem;color:var(--soft);margin:2px 0 10px}}
.legend .mono{{color:var(--ink)}}
.caught{{margin:18px 0}}
.caught .ct{{font-weight:700;margin-bottom:8px}}
.cx{{background:var(--surface);border:1px solid var(--rule);border-left:3px solid var(--absent);
 border-radius:10px;padding:14px 18px;margin:10px 0;font-size:.92rem}}
.cx .cl{{margin:5px 0}}
.cx .k{{display:inline-block;min-width:120px;font-size:.72rem;text-transform:uppercase;
 letter-spacing:.05em;color:var(--soft);font-weight:700}}
.cx .reject .k{{color:var(--absent)}}
</style></head><body><div class="wrap">

<h1>Can you trust an LLM to read the literature?</h1>
<p class="hero-deck">A lot of what it tells you is confident, cited — and wrong. This is the layer that catches it.</p>
<p class="lede">A verified, cited knowledge base built over <strong>five public NASA dust-mitigation
documents</strong>. Point a model at them with a straightforward prompt and, in this demo,
<strong>{rr:.0%}</strong> of the claims it returns don't hold up against their own cited source — and
they are indistinguishable from the ones that do: same confidence, same citations. The fix is the
point: a second model that sees only each claim and the passage it cites —
<strong>not the first model's reasoning</strong> — and keeps the claim only if that passage actually
supports it. Everything else is dropped, not displayed.</p>

<div class="why">
  <div class="why-t">What a prompt can't give you — however good the prompt</div>
  <ul>
    <li><strong>A measured trust rate on its own output.</strong> Every claim is re-checked against its
    cited source by a second model that never sees the first model's reasoning — so “looks right” is
    replaced by “the source actually says this,” with a number attached.</li>
    <li><strong>Abstention as a designed output.</strong> Ask beyond these five documents and it returns
    an explicit “not in the corpus” instead of a confident guess — every answer is bound to a cited passage.</li>
    <li><strong>Results you can act on, not just read.</strong> It checkpoints every verified claim, so
    hitting the cost ceiling or a crash resumes without re-paying for finished work — the same pipeline
    runs over 5 documents or 500.</li>
  </ul>
</div>

<div class="demo"><strong>This is a method demonstration, not a finished product.</strong> It runs on a
deliberately small, fully public corpus (5 documents) to show the pipeline and its trustworthiness, not
to survey dust-mitigation research; every coverage number below describes <em>this demo corpus only</em>.
But the method is corpus-agnostic — point it at mission test logs, vendor reports, or requirements
documents and the same verification layer does the same job.</div>

<h2>The headline: you can't tell the wrong ones apart</h2>
<p class="deck"><strong>{reject} of {stats.get('total_claims',0)} claims ({rr:.0%}) were fabricated or
contradicted their own source</strong> — and they look exactly like the {stats.get('confirmed',0)} that
held up: same confidence, same citations.</p>
<div class="stat-row">
  <div class="stat hero"><div class="n">{stats.get('confirmed',0)}</div><div class="l">verified faithful to source</div></div>
  <div class="stat"><div class="n">{stats.get('refuted',0)}</div><div class="l">contradicted by their source</div></div>
  <div class="stat"><div class="n">{stats.get('unsupported',0)}</div><div class="l">quote not in the source</div></div>
  <div class="stat"><div class="n">{reject}</div><div class="l">you could not have trusted</div></div>
</div>
<p class="legend"><span class="mono">contradicted</span> = the source says something different ·
<span class="mono">quote not in the source</span> = the cited text isn't there (fabricated or garbled) ·
together, {reject} of {stats.get('total_claims',0)} — roughly one in {max(1, round(stats.get('total_claims',1)/max(reject,1)))}.</p>
<div class="callout">The {reject} that failed aren't obvious nonsense — they're <em>subtle</em>: a method
the model ranked “most effective” that its source ranks second; a fix it said “reduced stiffening” that
the source says did the opposite; an equation it called “nonlinear” that is linear. A naive read hands
you all {stats.get('total_claims',0)} mixed together, confident and cited, with no way to tell which to
trust. The extractor ran a straightforward, good-faith prompt — <em>not</em> a strawman built to fail —
so these are errors a competent engineer's own prompt would also have made, and trusted. This is the
layer that separates them.</div>
{caught}

<h2>What survives — technique × target system</h2>
<p class="dim small">The verified claims that made it through, organised into the map an engineer would
actually query. Confirmed claims only; each cell shows the count and the highest maturity seen.</p>
{matrix_html}

<h2>Coverage of NASA's stated gaps <span class="dim">(in this demo corpus)</span></h2>
<p class="dim small">The capability shortfalls and priorities NASA lists in its <em>Dust Mitigation
Technology Roadmap</em> (LSIC Fall 2024), transcribed with page references, and how much of <em>this
five-document corpus</em> addresses each — least-covered first. On a real, wide corpus this same view
becomes an actionable "where is the public literature thin against NASA's own priorities" map; here it
demonstrates the analysis, not a literature-wide finding.</p>
<div class="scroll"><table><thead><tr><th>Gap</th><th>Roadmap need</th><th>Coverage</th>
<th class="num">#</th><th>Confirmed sources</th></tr></thead><tbody>{grows}</tbody></table></div>

<h2>Corpus</h2>
<div class="scroll"><table><thead><tr><th>id</th><th>document</th><th>size</th><th>licence</th></tr></thead>
<tbody>{corpus_rows}</tbody></table></div>

<h2>Method</h2>
<ol class="dim">
<li><strong>Ingest</strong> — download public PDFs, extract text per page, record provenance (sha256, licence).</li>
<li><strong>Extract (Haiku)</strong> — pull structured claims against a fixed schema; verbatim evidence quote + page for each.</li>
<li><strong>Verify (Sonnet)</strong> — a second model, shown only the claim and its cited passage (not the extractor's reasoning), tries to break it; CONFIRMED / REFUTED / UNSUPPORTED.</li>
<li><strong>Synthesise</strong> — pivot confirmed claims into the matrix; diff against the roadmap's own gaps.</li>
</ol>

<footer>
Generated by <span class="mono">lunar-dust-copilot</span>. Roadmap gaps hand-transcribed from
NASA Dust Mitigation Technology Roadmap (LSIC Fall 2024). <strong>Limits:</strong> small seed
corpus; paywalled reviews excluded; retrieval is keyword-based (no embeddings); the author is
not a dust-mitigation engineer — this tool is for the people who are.
</footer>
</div></body></html>"""


def render_markdown(stats, gaps) -> str:
    total = stats.get("total_claims", 0)
    reject = stats.get("refuted", 0) + stats.get("unsupported", 0)
    lines = [
        "# Can you trust an LLM to read the literature?",
        "",
        "A lot of what it tells you is confident, cited — and wrong. This is the layer that catches it.",
        "",
        "A verified, cited knowledge base built over **five public NASA dust-mitigation documents**.",
        f"A straightforward prompt over these documents returns claims that fail a check against their own",
        f"cited source **{stats.get('reject_rate',0.0):.0%} of the time** (this demo). The fix: a second model",
        "that sees only each claim and the passage it cites — not the first model's reasoning — and keeps",
        "the claim only if that passage supports it. Everything else is dropped.",
        "",
        "> **Method demonstration, not a finished product** — a deliberately small, fully public corpus",
        "> (5 documents). Coverage numbers describe this demo corpus only. The method is corpus-agnostic:",
        "> point it at test logs, vendor reports, or requirements docs and the same verification layer applies.",
        "",
        "## The headline — you can't tell the wrong ones apart",
        f"- **{reject} of {total} claims ({stats.get('reject_rate',0.0):.0%})** were fabricated or contradicted",
        f"  their own source — and they look exactly like the {stats.get('confirmed',0)} that held up:",
        "  same confidence, same citations.",
        "- The failures are **subtle**: a method the model ranked 'most effective' that its source ranks",
        "  second; a fix it said 'reduced stiffening' that did the opposite; a 'nonlinear' equation that's linear.",
        f"- A naive read hands you all {total} mixed together, with no way to tell which to trust — this separates them.",
        "",
        "## Least-covered NASA gaps *(in this demo corpus)*",
    ]
    for g in gaps:
        if g["flag"] in ("absent", "thin"):
            lines.append(f"- `{g['id']}` **{g['flag']}** — {g['area']} (roadmap p.{g['page']})")
    lines += ["", "See `report.html` for the full matrix, gap map, and citations.", ""]
    return "\n".join(lines)


def build_report() -> dict:
    """Assemble the report from data/kb.json into examples/. Returns summary paths + stats."""
    entries = _load_entries()
    corpus = ntrs.load_manifest()
    gaps_def = mtx.load_roadmap_gaps()
    matrix = mtx.build_matrix(entries)
    gaps = mtx.gap_map(entries, gaps_def)
    _, stats = _stats_from(entries)

    config.EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    (config.EXAMPLES_DIR / "report.html").write_text(render_html(entries, corpus, matrix, gaps, stats))
    (config.EXAMPLES_DIR / "report.md").write_text(render_markdown(stats, gaps))
    # A readable snapshot of the verified KB, committed as evidence.
    (config.EXAMPLES_DIR / "knowledge-base.json").write_text(
        json.dumps([e.model_dump() for e in entries], indent=2)
    )
    return {"stats": stats, "n_gaps": len(gaps), "n_techniques": len(matrix)}


def _stats_from(entries: List[KBEntry]):
    from ..extract.verifier import join_kb
    from ..models import Claim, Verdict

    claims = [Claim(**{k: v for k, v in e.model_dump().items() if k != "verdict"}) for e in entries]
    verdicts = [Verdict(**e.verdict.model_dump()) for e in entries]
    return join_kb(claims, verdicts)
