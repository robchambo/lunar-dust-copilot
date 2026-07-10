"""`dustcopilot` command-line entry point.

Subcommands mirror the pipeline stages:
    ingest   download + text-extract the corpus       (implemented — step 2)
    extract  per-document claim extraction (E1)        (step 4)
    verify   adversarial claim verification (V1)        (step 5)
    report   build the matrix + gap-map report         (step 6)
    ask      grounded query over the knowledge base    (step 6)

Only `ingest` is wired up so far; the rest print a clear "not yet" message so
the surface is discoverable without pretending to do work it can't.
"""

from __future__ import annotations

import argparse
import sys

from rich.console import Console
from rich.table import Table

from . import config
from .extract import extractor, verifier
from .ingest import extract_text, ntrs
from .llm import BudgetExceeded, CostTracker
from .query import engine as query_engine
from .runstate import RunState
from .seeds import SEED_DOCS
from .synthesize import report as report_mod

console = Console()


def _title_for(doc_id: str) -> str:
    for e in ntrs.load_manifest():
        if e["doc_id"] == doc_id:
            return e.get("title", doc_id)
    return doc_id


def cmd_ingest(args: argparse.Namespace) -> int:
    if not args.seed:
        console.print(
            "[yellow]Only --seed ingestion is implemented (step 2). "
            "The broad NTRS sweep is step 3.[/yellow]"
        )
        return 2

    config.ensure_dirs()
    state = RunState.load(config.STATE_PATH)

    console.print(f"[bold]Ingesting seed corpus[/bold] ({len(SEED_DOCS)} documents)…")
    entries = ntrs.fetch_seed_corpus(SEED_DOCS)

    # Text-extract everything that downloaded.
    for entry in entries:
        if not entry.get("downloaded"):
            continue
        doc_id = entry["doc_id"]
        try:
            res = extract_text.extract_doc(doc_id)
            state.mark(doc_id, "ingested", True)
            state.mark(doc_id, "n_pages", res["n_pages"])
            state.mark(doc_id, "n_chars", res["n_chars"])
            entry["n_pages"] = res["n_pages"]
            entry["n_chars"] = res["n_chars"]
        except Exception as exc:  # noqa: BLE001
            entry["error"] = f"text-extract failed: {type(exc).__name__}: {exc}"
    ntrs.write_manifest(entries)  # persist page/char counts back into the manifest
    state.save()

    # Summary table.
    table = Table(title="Seed corpus", show_lines=False)
    table.add_column("doc_id", style="cyan", no_wrap=True)
    table.add_column("kind")
    table.add_column("status")
    table.add_column("pages", justify="right")
    table.add_column("chars", justify="right")
    for e in entries:
        if e["kind"] == "metadata_only":
            status = "[dim]metadata only[/dim]"
        elif e.get("downloaded"):
            status = "[green]ok[/green]"
        else:
            status = f"[red]FAIL[/red] {e.get('error','')}"
        table.add_row(
            e["doc_id"],
            e["kind"],
            status,
            str(e.get("n_pages", "")),
            f"{e.get('n_chars', 0):,}" if e.get("n_chars") else "",
        )
    console.print(table)

    # Acceptance checks from the build spec.
    ok = True
    roadmap_txt = extract_text.full_text("ROADMAP")
    gaier_txt = extract_text.full_text("GAIER").lower()
    if len(roadmap_txt.strip()) > 0:
        console.print("[green]✓[/green] ROADMAP text is non-empty "
                      f"({len(roadmap_txt):,} chars)")
    else:
        console.print("[red]✗[/red] ROADMAP text is empty")
        ok = False
    if "nine" in gaier_txt:
        console.print("[green]✓[/green] GAIER text contains \"nine\" "
                      "(the nine Apollo dust-impact categories)")
    else:
        console.print("[red]✗[/red] GAIER text does not contain \"nine\"")
        ok = False

    downloaded = sum(1 for e in entries if e.get("downloaded"))
    console.print(
        f"\n[bold]{downloaded}[/bold] documents downloaded + extracted, "
        f"manifest at [cyan]{config.CORPUS_PATH.name}[/cyan]."
    )
    return 0 if ok else 1


def _auth_note() -> None:
    if not config.ANTHROPIC_API_KEY:
        console.print(
            "[dim]No ANTHROPIC_API_KEY set — trying an `ant auth login` profile. "
            "If this errors, export your key first.[/dim]"
        )


def cmd_extract(args: argparse.Namespace) -> int:
    config.ensure_dirs()
    _auth_note()
    tracker = CostTracker(config.MAX_RUN_USD)
    doc_ids = extractor.text_doc_ids()
    if not doc_ids:
        console.print("[red]No ingested documents. Run `dustcopilot ingest --seed` first.[/red]")
        return 1

    table = Table(title="Extraction (E1 · Haiku)")
    table.add_column("doc_id", style="cyan")
    table.add_column("claims", justify="right")
    table.add_column("status")
    total = 0
    for doc_id in doc_ids:
        try:
            claims = extractor.extract_doc(doc_id, _title_for(doc_id), tracker, force=args.force)
            total += len(claims)
            table.add_row(doc_id, str(len(claims)), "[green]ok[/green]")
        except BudgetExceeded as exc:
            table.add_row(doc_id, "", f"[red]stopped[/red] {exc}")
            console.print(table)
            return 1
        except Exception as exc:  # noqa: BLE001 — isolate per-doc failure
            table.add_row(doc_id, "", f"[red]FAIL[/red] {type(exc).__name__}: {exc}")
    console.print(table)
    console.print(f"\n[bold]{total}[/bold] claims extracted · spend ${tracker.spent:.2f}")
    console.print("[dim]Next: spot-check ~10 claims in data/claims/ against the PDFs, then `dustcopilot verify`.[/dim]")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    config.ensure_dirs()
    _auth_note()
    tracker = CostTracker(config.MAX_RUN_USD)
    doc_ids = verifier.claim_doc_ids()
    if not doc_ids:
        console.print("[red]No claims. Run `dustcopilot extract` first.[/red]")
        return 1

    for doc_id in doc_ids:
        try:
            verifier.verify_doc(doc_id, tracker, force=args.force)
            console.print(f"[green]verified[/green] {doc_id}")
        except BudgetExceeded as exc:
            console.print(f"[red]stopped — {exc}[/red]")
            return 1
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]FAIL[/red] {doc_id}: {type(exc).__name__}: {exc}")

    stats = verifier.build_kb()
    table = Table(title="Verification (V1 · Sonnet) — knowledge base")
    table.add_column("metric")
    table.add_column("value", justify="right")
    table.add_row("total claims", str(stats["total_claims"]))
    table.add_row("[green]confirmed[/green]", str(stats["confirmed"]))
    table.add_row("[yellow]refuted[/yellow]", str(stats["refuted"]))
    table.add_row("[yellow]unsupported[/yellow]", str(stats["unsupported"]))
    table.add_row("[bold]reject rate[/bold]", f"{stats['reject_rate']:.0%}")
    console.print(table)
    console.print(f"[dim]knowledge base → {config.KB_PATH.relative_to(config.ROOT)} · spend ${tracker.spent:.2f}[/dim]")

    rr = stats["reject_rate"]
    if stats["total_claims"] and (rr == 0.0 or rr > 0.6):
        console.print(
            f"[yellow]⚠ reject rate {rr:.0%} is outside the healthy band — "
            "0% suggests the verifier is rubber-stamping, >60% suggests the extractor "
            "is over-producing. Inspect before trusting the numbers.[/yellow]"
        )
    return 0


def cmd_report(_args: argparse.Namespace) -> int:
    if not config.KB_PATH.exists():
        console.print("[red]No knowledge base. Run `dustcopilot verify` first.[/red]")
        return 1
    result = report_mod.build_report()
    s = result["stats"]
    console.print(
        f"[green]Report written[/green] → "
        f"[cyan]{(config.EXAMPLES_DIR / 'report.html').relative_to(config.ROOT)}[/cyan]"
    )
    console.print(
        f"  {s['confirmed']} confirmed · {result['n_techniques']} techniques · "
        f"{result['n_gaps']} roadmap gaps mapped · reject rate {s['reject_rate']:.0%}"
    )
    console.print("[dim]Commit examples/ so a reviewer sees results without running anything.[/dim]")
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    if not config.KB_PATH.exists():
        console.print("[red]No knowledge base. Run `dustcopilot verify` first.[/red]")
        return 1
    _auth_note()
    tracker = CostTracker(config.MAX_RUN_USD)
    try:
        ans = query_engine.answer(args.question, tracker)
    except BudgetExceeded as exc:
        console.print(f"[red]stopped — {exc}[/red]")
        return 1
    console.print(ans)
    console.print(f"\n[dim]— grounded in the confirmed KB · spend ${tracker.spent:.4f}[/dim]")
    return 0


def _not_yet(step: str):
    def _fn(_args: argparse.Namespace) -> int:
        console.print(f"[yellow]Not implemented yet — {step}.[/yellow]")
        return 2

    return _fn


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dustcopilot", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="download + text-extract the corpus")
    p_ingest.add_argument("--seed", action="store_true",
                          help="ingest the pinned seed corpus")
    p_ingest.set_defaults(func=cmd_ingest)

    p_extract = sub.add_parser("extract", help="extract structured claims (E1 · Haiku)")
    p_extract.add_argument("--force", action="store_true", help="re-extract docs already done")
    p_extract.set_defaults(func=cmd_extract)

    p_verify = sub.add_parser("verify", help="adversarially verify claims + build KB (V1 · Sonnet)")
    p_verify.add_argument("--force", action="store_true", help="re-verify docs already done")
    p_verify.set_defaults(func=cmd_verify)

    p_report = sub.add_parser("report", help="build the matrix + gap-map report (no API cost)")
    p_report.set_defaults(func=cmd_report)

    p_ask = sub.add_parser("ask", help="grounded question over the confirmed KB")
    p_ask.add_argument("question", help="natural-language question")
    p_ask.set_defaults(func=cmd_ask)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
