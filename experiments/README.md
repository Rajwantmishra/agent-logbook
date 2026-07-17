# Experiment run: memory vs. no memory

The raw materials behind the token-savings numbers quoted in the article and
README. Same task, run twice, six fresh sessions each — once with agent-logbook
wired in, once without.

- **[comparison-report.md](comparison-report.md)** — the results: per-session
  token counts, what each session actually built, and the final audit outcome
  for both tracks. Start here.
- **rules-engine-memory.zip** — the memory-enabled track: `rules.py`,
  `test_rules.py`, the session-by-session `RUNBOOK.md`, and the actual
  `.claude/memory.db` the agent read from and wrote to across all six sessions.
- **rules-engine-no-memory.zip** — the control track: same task, same
  `RUNBOOK.md` structure, no memory server — each session re-reads `rules.py`
  and `RULES.md` from scratch instead.

Unzip either one and open `RUNBOOK.md` to see the exact prompt used for each
session, in order. `memory.db` is a plain SQLite file — inspect it directly
with any SQLite browser, or point `agent-logbook-viewer` at it.

No credentials, API keys, or machine-specific paths are in either archive —
just the rules-engine source, tests, and the memory store's business-logic
content.
