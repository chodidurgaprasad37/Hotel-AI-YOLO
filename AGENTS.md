# Repository rules for AI agents

These rules are mandatory for any AI agent or assistant working in this repository.

## Commit attribution: none

**Do not add AI attribution of any kind to commits, pull requests, or code comments.**

- No `Co-Authored-By:` trailer naming an AI or coding assistant.
- No `Generated with ...`, `Made by ...`, `Assisted by ...` lines.
- No robot/emoji footers (`🤖`), no tool names, no "Codebuff", "Claude", "Copilot",
  "ChatGPT" or similar in commit messages.
- Do not mention that code was AI-generated in the message body, PR description, or
  inline comments.
- The commit message ends on its own last content line. Nothing is appended after it.
- Attribute the work to the human author who ran the session. Standard trailers that
  are NOT AI attribution (reviewed-by, refs, etc.) are fine.

The `Commit attribution` job in `.github/workflows/ci.yml` fails a PR or push when a
new commit message matches these patterns, so this rule is enforced, not just advisory.

Example of a compliant commit:

```
fix: close cleaning tasks when a guest is seated at a dirty table

Otherwise tasks stayed open forever when staff skipped the dashboard.
```

## Before committing

- Run the checks that CI runs:
  - `cd backend && ruff check app tests && pytest`
  - `cd detector && pytest`
  - `cd frontend && npm run build`
- Commit only files related to the change. Never stage `.env`, model weights
  (`*.pt`, `*.onnx`), `node_modules/`, `.venv/`, `dist/`, or `__pycache__/`.
- Use a prefixed message: `feat:`, `fix:`, `test:`, `docs:`, `ci:`, `chore:`,
  `refactor:`.

## Working in this repo

- Read `CONTRIBUTING.md` for setup, architecture and conventions; `docs/architecture.md`
  and `docs/api.md` for the system design and API contract.
- Keep changes minimal and scoped to the request. Do not add unrequested features,
  dependencies, or refactors.
- Four services of change are separate: `backend/` (FastAPI), `detector/`
  (YOLO/PyTorch), `frontend/` (React). Do not bypass the backend: the detector never
  writes to the database, and the browser never talks to the detector.
- The detector may only produce `OCCUPIED`, `DIRTY` or `EMPTY`. `CLEAN` is set
  exclusively by a staff action.
- Any state change must broadcast on the WebSocket (`manager.broadcast`) or the
  dashboards will show stale data.
- Schema changes: see "Change the database schema" in `CONTRIBUTING.md` (add Alembic
  migrations; do not edit live tables by hand).
