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
</style></head><body><div class="wrap">

<h1>Lunar dust mitigation — corpus map &amp; gap analysis</h1>
<p class="lede">A verified, cited knowledge base built from the public lunar dust-mitigation
literature, and its coverage measured against NASA's Dust Mitigation Technology Roadmap.</p>

<div class="scope"><strong>Scope &amp; honesty.</strong> Public sources only. This tool does not
invent mitigation techniques or make engineering claims of its own — it structures and
fact-checks what the published literature states. Every claim below was extracted by one model
and then <em>independently re-checked against its own source passage</em> by a second, skeptical
model; only confirmed claims populate the matrix and gap map. "Coverage" means coverage
<em>in this seed corpus</em>, not in all of the literature.</div>

<h2>Verification</h2>
<div class="stat-row">
  <div class="stat hero"><div class="n">{stats.get('confirmed',0)}</div><div class="l">confirmed claims</div></div>
  <div class="stat"><div class="n">{stats.get('refuted',0)}</div><div class="l">refuted</div></div>
  <div class="stat"><div class="n">{stats.get('unsupported',0)}</div><div class="l">unsupported</div></div>
  <div class="stat"><div class="n">{rr:.0%}</div><div class="l">reject rate</div></div>
</div>
<p class="dim small">The reject rate is the headline integrity metric: it is the share of extracted
claims the adversarial verifier threw out. A rate near 0% would mean the verifier is
rubber-stamping; a very high rate would mean the extractor is over-producing.</p>

<h2>Coverage matrix — technique × target system</h2>
<p class="dim small">Confirmed claims only. Each cell shows the claim count and the highest maturity seen.</p>
{matrix_html}

<h2>Gap map — roadmap priorities vs corpus coverage</h2>
<p class="dim small">Each NASA roadmap gap, and how much of this corpus addresses it.
Least-covered first.</p>
<div class="scroll"><table><thead><tr><th>Gap</th><th>Roadmap need</th><th>Coverage</th>
<th class="num">#</th><th>Confirmed sources</th></tr></thead><tbody>{grows}</tbody></table></div>

<h2>Corpus</h2>
<div class="scroll"><table><thead><tr><th>id</th><th>document</th><th>size</th><th>licence</th></tr></thead>
<tbody>{corpus_rows}</tbody></table></div>

<h2>Method</h2>
<ol class="dim">
<li><strong>Ingest</strong> — download public PDFs, extract text per page, record provenance (sha256, licence).</li>
<li><strong>Extract (Haiku)</strong> — pull structured claims against a fixed schema; verbatim evidence quote + page for each.</li>
<li><strong>Verify (Sonnet)</strong> — an adversarial reviewer re-checks each claim against only its source passage; CONFIRMED / REFUTED / UNSUPPORTED.</li>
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
    lines = [
        "# Lunar Dust Mitigation — Research Copilot",
        "",
        "Verified, cited knowledge base over the public lunar dust-mitigation literature,",
        "mapped against NASA's Dust Mitigation Technology Roadmap. Public sources only.",
        "",
        "## Verification",
        f"- Confirmed: **{stats.get('confirmed',0)}**",
        f"- Refuted: {stats.get('refuted',0)} · Unsupported: {stats.get('unsupported',0)}",
        f"- **Reject rate: {stats.get('reject_rate',0.0):.0%}** (headline integrity metric)",
        "",
        "## Least-covered roadmap gaps (this corpus)",
    ]
    for g in gaps:
        if g["flag"] in ("absent", "thin"):
            lines.append(f"- `{g['id']}` **{g['flag']}** — {g['area']} (roadmap p.{g['page']})")
    lines += ["", "See `report.html` for the full matrix and citations.", ""]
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
