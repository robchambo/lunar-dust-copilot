# Can you trust an LLM to read the literature?

A lot of what it tells you is confident, cited — and wrong. This is the layer that catches it.

A verified, cited knowledge base built over **five public NASA dust-mitigation documents**.
A straightforward prompt over these documents returns claims that fail a check against their own
cited source **11% of the time** (this demo). The fix: a second model
that sees only each claim and the passage it cites — not the first model's reasoning — and keeps
the claim only if that passage supports it. Everything else is dropped.

> **Method demonstration, not a finished product** — a deliberately small, fully public corpus
> (5 documents). Coverage numbers describe this demo corpus only. The method is corpus-agnostic:
> point it at test logs, vendor reports, or requirements docs and the same verification layer applies.

## The headline — you can't tell the wrong ones apart
- **12 of 107 claims (11%)** were fabricated or contradicted
  their own source — and they look exactly like the 95 that held up:
  same confidence, same citations.
- The failures are **subtle**: a method the model ranked 'most effective' that its source ranks
  second; a fix it said 'reduced stiffening' that did the opposite; a 'nonlinear' equation that's linear.
- A naive read hands you all 107 mixed together, with no way to tell which to trust — this separates them.

## Least-covered NASA gaps *(in this demo corpus)*
- `OBS-ENV` **absent** — Lunar dust environment poorly understood; significant data gap; simulants are imperfect analogs (roadmap p.4)
- `PRI-1` **absent** — Acquire actual lunar-surface dust measurements (lander, mobility, EVA) to anchor ground-test data (roadmap p.3)
- `PRI-4` **absent** — Dust monitoring for crew exposure tracking and health standards (roadmap p.3)
- `OBS-EDS` **thin** — Active solutions beyond the Electrodynamic Dust Shield remain low-TRL and few (roadmap p.4)
- `SF-1561` **thin** — Advanced modeling & test capabilities to characterize dust effects on hardware (roadmap p.5)

See `report.html` for the full matrix, gap map, and citations.
