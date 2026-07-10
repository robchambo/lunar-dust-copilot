"""Anthropic API access: client, cost tracking, and structured-output calls.

The client uses the SDK's default credential resolution — it works with an
``ANTHROPIC_API_KEY`` env var OR an ``ant auth login`` OAuth profile, so whoever
runs the pipeline authenticates with their own credentials. No key is ever
shipped in the repo.

Cost is tracked against a hard per-run cap (config.MAX_RUN_USD). Spend is
seeded from the on-disk cost log so the cap survives resumes.
"""

from __future__ import annotations

import json
from typing import Any, Optional

import anthropic

from . import config

# Per-model pricing, $/million tokens (input, output). Conservative: standard
# rates, not intro rates, so the cap can only stop us early, never late.
PRICING = {
    "claude-haiku-4-5-20251001": (1.0, 5.0),
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-sonnet-5": (3.0, 15.0),
}
_DEFAULT_RATE = (3.0, 15.0)


class BudgetExceeded(Exception):
    """Raised when the accumulated spend has reached MAX_RUN_USD."""


def _usd_for(model: str, usage: Any) -> float:
    rin, rout = PRICING.get(model, _DEFAULT_RATE)
    in_tok = (
        usage.input_tokens
        + (getattr(usage, "cache_read_input_tokens", 0) or 0)
        + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
    )
    return in_tok / 1e6 * rin + usage.output_tokens / 1e6 * rout


class CostTracker:
    """Accumulates spend, logs every call, and enforces the run cap."""

    def __init__(self, cap_usd: float, costs_path=config.COSTS_PATH):
        self.cap = cap_usd
        self.path = costs_path
        self.spent = self._load_prior()

    def _load_prior(self) -> float:
        if not self.path.exists():
            return 0.0
        total = 0.0
        for line in self.path.read_text().splitlines():
            line = line.strip()
            if line:
                try:
                    total += float(json.loads(line).get("usd", 0.0))
                except (ValueError, json.JSONDecodeError):
                    continue
        return total

    def guard(self) -> None:
        if self.spent >= self.cap:
            raise BudgetExceeded(
                f"run cap reached: ${self.spent:.2f} >= ${self.cap:.2f} "
                f"(raise DUSTCOPILOT_MAX_RUN_USD to continue)"
            )

    def record(self, model: str, usage: Any, label: str = "") -> float:
        usd = _usd_for(model, usage)
        self.spent += usd
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as fh:
            fh.write(
                json.dumps(
                    {
                        "label": label,
                        "model": model,
                        "input_tokens": usage.input_tokens,
                        "output_tokens": usage.output_tokens,
                        "usd": round(usd, 6),
                        "cumulative_usd": round(self.spent, 6),
                    }
                )
                + "\n"
            )
        return usd


_client: Optional[anthropic.Anthropic] = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        # Bare constructor → resolves ANTHROPIC_API_KEY or an ant auth profile.
        # max_retries covers the spec's "3 attempts on 429/5xx" transparently.
        _client = anthropic.Anthropic(max_retries=3)
    return _client


def structured_call(
    model: str,
    system: str,
    user: str,
    schema: dict,
    max_tokens: int,
    tracker: CostTracker,
    label: str = "",
    thinking: Optional[dict] = None,
) -> Optional[dict]:
    """One structured-output call. Returns the parsed JSON object, or None on refusal.

    Raises BudgetExceeded before the call if the cap is hit, and ValueError if the
    model's JSON can't be parsed (caller isolates per-item failures).
    """
    tracker.guard()
    kwargs: dict = dict(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"format": {"type": "json_schema", "schema": schema}},
    )
    if thinking is not None:
        kwargs["thinking"] = thinking

    resp = get_client().messages.create(**kwargs)
    tracker.record(model, resp.usage, label=label)

    if resp.stop_reason == "refusal":
        return None

    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        # Structured output rarely truncates; if it did (max_tokens), surface it.
        raise ValueError(
            f"unparseable model JSON (stop_reason={resp.stop_reason}): {exc}"
        ) from exc


def text_call(
    model: str,
    system: str,
    user: str,
    max_tokens: int,
    tracker: CostTracker,
    label: str = "",
    thinking: Optional[dict] = None,
) -> str:
    """One plain-text call (used by the grounded query stage). Returns the text."""
    tracker.guard()
    kwargs: dict = dict(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    if thinking is not None:
        kwargs["thinking"] = thinking
    resp = get_client().messages.create(**kwargs)
    tracker.record(model, resp.usage, label=label)
    return next((b.text for b in resp.content if b.type == "text"), "")
