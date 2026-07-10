"""Central configuration: paths, model policy, cost caps.

Everything the rest of the package needs to locate data or talk to the API is
resolved here, so there is a single place to change it.
"""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths. ROOT is the repository root (…/src/dustcopilot/config.py -> parents[2]).
# All regenerable pipeline data lives under data/ (gitignored). The corpus
# manifest is tracked at the repo root.
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"          # downloaded source PDFs
TEXT_DIR = DATA_DIR / "text"        # extracted per-page text, {doc_id}.json
CLAIMS_DIR = DATA_DIR / "claims"    # extractor output, {doc_id}.json (step 4)

CORPUS_PATH = ROOT / "corpus.json"  # tracked manifest of every source document
ROADMAP_GAPS_PATH = ROOT / "roadmap_gaps.json"  # tracked, hand-transcribed from the roadmap PDF
KB_PATH = DATA_DIR / "kb.json"      # verified knowledge base (step 5)
STATE_PATH = DATA_DIR / "state.json"    # per-doc pipeline checkpoints
COSTS_PATH = DATA_DIR / "costs.jsonl"   # per-call token/cost log

# Tracked evidence artifacts a reviewer can read without running the pipeline.
EXAMPLES_DIR = ROOT / "examples"

# ---------------------------------------------------------------------------
# Model policy (see build spec). Cheap models run the pipeline itself; the
# expensive models are never used here.
# ---------------------------------------------------------------------------
EXTRACT_MODEL = "claude-haiku-4-5-20251001"   # E1 per-document extraction
VERIFY_MODEL = "claude-sonnet-5"              # V1 adversarial verification
QUERY_MODEL = "claude-sonnet-5"               # Q1 grounded query answering

# Hard ceiling on a single pipeline run's spend. The extract/verify stages
# check accumulated spend against this and stop politely if exceeded.
MAX_RUN_USD = float(os.environ.get("DUSTCOPILOT_MAX_RUN_USD", "15"))

# Corpus sweep bounds (used in step 3).
CORPUS_DOC_CAP = 150
MAX_PDF_BYTES = 25 * 1024 * 1024

# Network
HTTP_TIMEOUT = 60.0
USER_AGENT = "lunar-dust-copilot/0.1 (research; contact via GitHub)"

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")


def ensure_dirs() -> None:
    """Create the data directories if they do not exist. Safe to call often."""
    for d in (DATA_DIR, RAW_DIR, TEXT_DIR, CLAIMS_DIR):
        d.mkdir(parents=True, exist_ok=True)
