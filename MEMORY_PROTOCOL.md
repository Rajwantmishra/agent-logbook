# Memory protocol
<!-- Run `agent-logbook init` to install this automatically for Claude Code,
     Cursor, or GitHub Copilot. Otherwise, paste this section into your
     project's instructions file by hand. -->

This project has a long-term memory served by the `memory` MCP server. The context window is working memory only; durable knowledge lives in the memory store. Follow this protocol:

1. **At the start of every task**, call `recall(query)` with a few keywords describing the task, before doing any work. If `open_items_count` > 0 and you are planning, also call `list_open()`.

2. **After completing any work block** that produced a decision, a durable fact, a new task, or an open question, call `remember(type, content, entity)`. Rules for what you store:
   - `content` is ONE or TWO self-contained sentences, declarative, understandable without any conversation context. Distill — never paste transcript or code blocks.
   - `entity` is a short stable slug for the subject (e.g. `auth`, `db-choice`, `deploy-pipeline`). Reuse existing entity slugs when the subject is the same.
   - Types: `decision` (choices made and why), `fact` (durable truths about the project), `task` (work to do later), `question` (unresolved), `note` (everything else). Prefer decision/fact over note.

3. **If `remember` returns a conflict**, never force silently. If the new information clearly replaces the old, call `supersede(old_id, new_content)`. If it is genuinely ambiguous, ask the user which stands. Use `force=true` only when both memories are simultaneously true.

4. **When the user says "actually..." or changes a prior decision**, find the old memory (recall it if needed) and `supersede` it — do not create a parallel memory.

5. **When a task or question is resolved**, call `set_status(id, "done")`.

6. **Do not store**: secrets, API keys, credentials, personal data, transient debugging state, or anything the user asks to keep out of memory.

7. Memory is the source of truth for past decisions. If your recollection from context conflicts with a recalled memory, trust the memory or ask.
