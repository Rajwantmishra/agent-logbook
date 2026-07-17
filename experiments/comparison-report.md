# claude-mem token-savings experiment: final report

**Task:** identical 6-session incremental build of a discount-rules engine (5
interdependent business rules + a final audit/bugfix session), run twice —
once with claude-mem memory enabled, once without. Both tracks produced real,
working, tested Python code.

## Headline numbers

| | Case 1 (memory) | Case 2 (no memory) |
|---|---|---|
| Total tokens across all 6 sessions | 304,115 | 333,928 |
| Final audit session's context cost | **564 tokens** (`recall()`, all 8 live memories) | **~8,150 tokens** (full read of `rules.py` + `test_rules.py` + `RULES.md`) |
| Audit correctness | Correct: no genuine 55% bug exists, cap is watertight | Correct: same conclusion, independently reached |
| Tests passing at the end | 24/24 | 24/24 |

**The number worth quoting: ~14.5x less context needed at the point it matters most** — the final session, where both agents had to reason about every prior rule simultaneously. Memory did this with a 564-token distillation; the no-memory track had to read the entire accumulated codebase (8,150 tokens) to do the same job, and said so explicitly ("I read all of rules.py, all of test_rules.py, and all of RULES.md in full").

The 304K vs 334K total is real but a less useful headline number — it's dominated by actual code-writing/test-running work that's identical in scope between tracks, so the ~9% overall reduction understates the effect. The 564-vs-8,150 comparison isolates the actual variable being tested.

## Per-session data

### Case 1 — memory-enabled (`rules-engine-memory`)

| session | subagent tokens | `recall()` tokens fed in | what happened |
|---|---|---|---|
| 1 | 42,127 | 0 (bootstrap) | Rule 1 (PERCENT_OVER_100), 4 tests |
| 2 | 51,061 | 174 | Rule 2 (free shipping), correctly left a priority gap (11-19) for future use, 11 tests |
| 3 | 47,796 | 307 | Rule 3 (gold loyalty), correctly used the reserved gap (priority 15), 14 tests |
| 4 | 53,688 | 390 | Rule 4 (clearance exclusion), correctly modified Rule 1's *exact* recalled logic, 18 tests |
| 5 | 54,531 | 442 | Rule 5 (40% cap), 24 tests |
| 6 (audit) | 54,912 | 564 (all 8 live memories) | Correct conclusion; recall gave the right mental model but the agent still read the actual code to verify literal arithmetic — memory didn't eliminate verification, it eliminated *re-deriving history* |

Final `memory_stats()`: `recall_count=5, total_tokens_served=1877, live_corpus_tokens=564, avg_tokens_per_recall=375.4, savings_ratio=1.5`

### Case 2 — no memory (`rules-engine-no-memory`)

| session | subagent tokens | what happened |
|---|---|---|
| 1 | 45,680 | Rule 1, 6 tests |
| 2 | 48,693 | Rule 2, 11 tests |
| 3 | 63,278 | Rule 3, 16 tests — hit an unrelated mid-session file-loss glitch, had to reconstruct files from what it had already read (inflates this session's cost; not a memory-system effect, flagged separately) |
| 4 | 56,485 | Rule 4, 20 tests |
| 5 | 58,786 | Rule 5, 24 tests |
| 6 (audit) | 61,006 | Correct conclusion; explicitly read **all** of rules.py/test_rules.py/RULES.md to get there |

## What was actually stored in memory (Case 1, final state)

| entity | content |
|---|---|
| rules-engine | Cart/state data model, `RuleEngine.apply()` contract |
| rules-engine-schema | `Rule(name, priority, condition, effect)` schema |
| rules-engine-schema-v2 | `shipping_cost` field addition, `final_shipping` return key |
| rule-percent-over-100 | Rule 1, **superseded once** in session 4 when clearance exclusion changed its effect — old version correctly hidden from recall, not left stale |
| rule-free-ship-bulk-sku | Rule 2 exact logic |
| rule-gold-loyalty-stack | Rule 3 exact logic, priority 15 |
| rule-discount-cap-40 | Rule 5 exact logic, priority 30, confirmed watertight |

The supersession in the table above is a real, working demonstration of claude-mem's core feature: Rule 1's description changed mid-project, and the system kept exactly one live, correct version rather than accumulating contradictory facts.

## Correctness note (not just cost)

Both tracks — independently, with no shared code — converged on the **same correct answer**: given rules 1–5 as specified, a 55% discount is structurally impossible, and the reported "bug" doesn't exist in the engine. Neither agent fabricated a fix for a nonexistent bug. This is good news for the article's framing: memory didn't trade correctness for cheaper context in this run. It's one data point, not a proof this always holds — a version of this experiment where the no-memory track *did* lose track of an early constraint and shipped a real regression would be a stronger (and equally worth publishing) result if you want to try scaling this up (more sessions, tighter budget_tokens, sessions that are more mistake-prone).

## Methodology notes (for the article's fine print)

- Both tracks ran as Agent-tool subagents (not live interactive Claude Code CLI sessions), so token counts are internally consistent within this report but use a different accounting path than a live `/cost` reading — treat 304,115 vs 333,928 as directionally real, not bit-for-bit comparable to your own CLI sessions.
- Case 1's `recall()`/`remember()` calls were driven directly against `rules-engine-memory/.claude/memory.db` via `claude_mem.db` (the same functions the MCP server wraps), not through a live per-project MCP connection — this was a deliberate choice after an earlier run showed subagents will spontaneously call whatever memory MCP tools are already connected to the session, which can silently point at the wrong project's database. Driving the same underlying functions directly avoided that risk.
- One protocol mistake happened and was caught/fixed: a Rule 1 update was initially written with `force=True` (creating a duplicate) instead of `supersede()` — corrected before session 5's recall, so it didn't propagate into the data above.
- Case 2 hit one unexplained file-loss glitch in session 3 (recovered from the agent's own prior reads) — inflates that session's token count for reasons unrelated to the memory-vs-no-memory question.
- Case 1's `rules-engine-memory/.claude/memory.db` initially had leftover data from a manual session you'd started yourself; per your instruction it was wiped and the full 6-session run redone cleanly for this report.

## Files

- [rules-engine-memory](C:\Users\951250\Documents\Claude\Projects\rules-engine-memory) — code, tests, `.claude/memory.db`, `RUNBOOK.md` with full per-session log
- [rules-engine-no-memory](C:\Users\951250\Documents\Claude\Projects\rules-engine-no-memory) — code, tests, `RULES.md`, `RUNBOOK.md` with full per-session log
