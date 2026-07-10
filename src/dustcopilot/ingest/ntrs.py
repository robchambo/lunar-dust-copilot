"""Download source documents into data/raw/ and build the corpus manifest.

Two fetch paths:
  * NTRS documents  — resolve the PDF download link from the public citations
    API (https://ntrs.nasa.gov/api/citations/{id}) then download it.
  * direct-URL PDFs — download the given URL as-is.

Paywalled/metadata-only seeds are recorded in the manifest with no local file.

The manifest (corpus.json) is the tracked, human-readable record of provenance:
one entry per document with id, title, source, sha256, licence and download state.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Iterable, List, Optional

import httpx

from .. import config
from ..seeds import SeedDoc

NTRS_CITATION_API = "https://ntrs.nasa.gov/api/citations/{id}"
NTRS_HOST = "https://ntrs.nasa.gov"


def _client() -> httpx.Client:
    return httpx.Client(
        follow_redirects=True,
        timeout=config.HTTP_TIMEOUT,
        headers={"User-Agent": config.USER_AGENT},
    )


def _resolve_ntrs_pdf_url(client: httpx.Client, ntrs_id: str) -> Optional[str]:
    """Return the absolute URL of the first PDF download for an NTRS citation."""
    resp = client.get(NTRS_CITATION_API.format(id=ntrs_id))
    resp.raise_for_status()
    meta = resp.json()
    for dl in meta.get("downloads", []):
        links = dl.get("links", {})
        rel = links.get("pdf") or links.get("original")
        name = (dl.get("name") or "").lower()
        if rel and (name.endswith(".pdf") or "pdf" in links):
            return rel if rel.startswith("http") else NTRS_HOST + rel
    return None


def _download(client: httpx.Client, url: str, dest: Path) -> int:
    """Download url to dest, returning byte count. Raises on HTTP error / oversize."""
    with client.stream("GET", url) as resp:
        resp.raise_for_status()
        total = 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("wb") as fh:
            for chunk in resp.iter_bytes():
                total += len(chunk)
                if total > config.MAX_PDF_BYTES:
                    raise ValueError(
                        f"exceeds MAX_PDF_BYTES ({config.MAX_PDF_BYTES} bytes)"
                    )
                fh.write(chunk)
    return total


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def fetch_seed(client: httpx.Client, doc: SeedDoc) -> dict:
    """Fetch one seed document; return its corpus-manifest entry.

    Never raises for an individual document — a failed fetch is recorded with
    downloaded=False and an error note, so one bad host does not abort the run.
    """
    entry = {
        "doc_id": doc.doc_id,
        "title": doc.title,
        "kind": doc.kind,
        "source_ref": doc.ref,
        "license_note": doc.license_note,
        "url": None,
        "path": None,
        "bytes": 0,
        "sha256": None,
        "downloaded": False,
        "error": None,
    }

    if doc.kind == "metadata_only":
        entry["note"] = "recorded for provenance; not ingested (paywalled)"
        return entry

    try:
        if doc.kind == "ntrs":
            url = _resolve_ntrs_pdf_url(client, doc.ref)
            if not url:
                raise ValueError("no PDF download found on NTRS citation")
        elif doc.kind == "url":
            url = doc.ref
        else:
            raise ValueError(f"unknown seed kind: {doc.kind}")

        dest = config.RAW_DIR / f"{doc.doc_id}.pdf"
        nbytes = _download(client, url, dest)
        entry.update(
            url=url,
            path=str(dest.relative_to(config.ROOT)),
            bytes=nbytes,
            sha256=_sha256(dest),
            downloaded=True,
        )
    except Exception as exc:  # noqa: BLE001 — deliberate: isolate per-doc failure
        entry["error"] = f"{type(exc).__name__}: {exc}"

    return entry


def fetch_seed_corpus(docs: Optional[Iterable[SeedDoc]] = None) -> List[dict]:
    """Fetch every seed document and write the corpus manifest. Returns entries."""
    from ..seeds import SEED_DOCS

    docs = list(docs) if docs is not None else list(SEED_DOCS)
    config.ensure_dirs()
    entries: List[dict] = []
    with _client() as client:
        for doc in docs:
            entries.append(fetch_seed(client, doc))
    write_manifest(entries)
    return entries


def write_manifest(entries: List[dict]) -> None:
    config.CORPUS_PATH.write_text(json.dumps({"documents": entries}, indent=2))


def load_manifest() -> List[dict]:
    if not config.CORPUS_PATH.exists():
        return []
    return json.loads(config.CORPUS_PATH.read_text()).get("documents", [])
