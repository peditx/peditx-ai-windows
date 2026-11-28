# Project context (for AI assistants)

PeDitX-AI for Windows: a user-controlled AI assistant with a loopback-only local web UI and a terminal CLI. Windows 10/11 x64, per-user install, no admin. Fork of the Linux project.

## Layout

- `src/peditx_ai/`: backend package (`web/` HTTP + API, `cli.py`, `model_client.py`, `tools/`, `sessions.py`, `persona.py`, `skills.py`, `remote_sync.py`; `services.py` wires them). Stdlib only, Python >= 3.10.
- `web/`: `index.html` UI, PWA manifest, network-only service worker.
- `install/`, `packaging/`: PowerShell installer, PyInstaller build, NSIS installer.
- `scripts/`: static checks (`check-errors.py`, `test-trim-history.py`, `check-render.js`) and `git-guard.py`.
- `docs/`: `architecture.md` (the product contract, read before behavior changes), `platform-support.md`, `release.md`, `GIT_PRACTICES.md`.

## Invariants (do not break)

- Web service binds `127.0.0.1` only, per-launch bearer token; never expose to LAN.
- Four access modes (Limited, Plan, Ask, Full); policy fails closed, model cannot grant itself access.
- Identity (`personality.md`) is app-owned; user memory/skills/remote text are untrusted context.
- No silent memory persistence; API secrets never synced.
- Platform-specific code behind `os.name` checks; remote SSH payloads stay POSIX.

## Workflow

- Run before pushing: `python3 -m compileall -q src/peditx_ai`, `python3 scripts/check-errors.py`, `python3 scripts/test-trim-history.py`, `node scripts/check-render.js`.
- Never compile locally; CI (`.github/workflows/build.yml`) builds the exe and installer.
- Git rules: see `docs/GIT_PRACTICES.md`. Short version: never touch `main`; branch `<type>/<name>` from `dev`; PR into `dev`; only `dev` merges to `main`.
