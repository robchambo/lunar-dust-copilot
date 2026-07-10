"""Q1 — grounded query over the verified knowledge base.

Answers ONLY from CONFIRMED entries, with inline citations, and refuses when the
corpus doesn't contain the answer. Retrieval is deliberately simple keyword
scoring (no embeddings / vector store) — a documented scaling path, not a
limitation to hide. Only this stage's answer step touches the API.
"""

from __future__ import annotations

import json
import re
from typing import List, Tuple

from .. import config
from ..llm import CostTracker, text_call
from ..models import KBEntry

ANSWER_MAX_TOKENS = 700
TOP_K = 12
REFUSAL = "Not in corpus — this may exist in literature not yet ingested."

Q1_SYSTEM = (
    "Answer ONLY from the provided CONFIRMED knowledge-base entries. Cite the "
    "claim_ids inline in square brackets, e.g. [ROADMAP:2]. If the entries do not "
    "contain the answer, respond with exactly this sentence and nothing else: "
    f'"{REFUSAL}" Never speculate or use outside knowledge.'
)

_WORD = re.compile(r"[a-z0-9]+")


def _tokens(s: str) -> List[str]:
    return _WORD.findall((s or "").lower())


def load_confirmed() -> List[KBEntry]:
    if not config.KB_PATH.exists():
        return []
    entries = [KBEntry(**e) for e in json.loads(config.KB_PATH.read_text())]
    return [e for e in entries if e.verdict.verdict == "CONFIRMED"]


def _entry_text(e: KBEntry) -> str:
    return " ".join(
        [e.technique, e.target_system, e.category, e.material_or_mechanism,
         e.test_environment, e.evidence_quote, e.quantitative_result or ""]
    )


def retrieve(entries: List[KBEntry], question: str, k: int = TOP_K) -> List[KBEntry]:
    """Rank confirmed entries by keyword overlap with the question."""
    q = set(_tokens(question))
    if not q:
        return []
    scored: List[Tuple[int, KBEntry]] = []
    for e in entries:
        toks = _tokens(_entry_text(e))
        overlap = sum(1 for t in toks if t in q)
        # small bonus if a question word appears in the technique or system name
        if any(t in _tokens(e.technique + " " + e.target_system) for t in q):
            overlap += 2
        if overlap:
            scored.append((overlap, e))
    scored.sort(key=lambda s: -s[0])
    return [e for _, e in scored[:k]]


def _format_context(entries: List[KBEntry]) -> str:
    lines = []
    for e in entries:
        lines.append(
            f"[{e.claim_id}] technique={e.technique}; system={e.target_system}; "
            f"maturity={e.maturity}; result={e.quantitative_result or 'n/a'}; "
            f'evidence="{e.evidence_quote}" ({e.source_location})'
        )
    return "\n".join(lines)


def answer(question: str, tracker: CostTracker) -> str:
    entries = load_confirmed()
    hits = retrieve(entries, question)
    if not hits:
        return REFUSAL
    user = (
        f"CONFIRMED KNOWLEDGE-BASE ENTRIES:\n{_format_context(hits)}\n\n"
        f"QUESTION: {question}"
    )
    return text_call(
        model=config.QUERY_MODEL,
        system=Q1_SYSTEM,
        user=user,
        max_tokens=ANSWER_MAX_TOKENS,
        tracker=tracker,
        label="ask",
        thinking={"type": "disabled"},
    ).strip()
