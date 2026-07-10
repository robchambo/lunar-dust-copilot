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
from .ingest import extract_text, ntrs
from .runstate import RunState
from .seeds import SEED_DOCS

console = Console()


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

    for name, step in (
        ("extract", "step 4 (per-document claim extraction)"),
        ("verify", "step 5 (adversarial verification)"),
        ("report", "step 6 (matrix + gap-map report)"),
        ("ask", "step 6 (grounded query)"),
    ):
        sp = sub.add_parser(name, help=step)
        sp.set_defaults(func=_not_yet(step))

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
