# Developing PeDitX-AI for Windows

PeDitX-AI for Windows is a standalone fork of the Linux project. Keep application code, web UI, assets, packaging, and release documentation here.

## Run from source

```powershell
cd PeDitX-AI-windows
$env:PYTHONPATH="src"; python -m peditx_ai        # web UI on http://127.0.0.1:8765
$env:PYTHONPATH="src"; python -m peditx_ai --cli  # terminal chat
```

The app uses only the Python standard library and opens a browser on a loopback-only HTTP service. `install\install.ps1` copies the files to `%LOCALAPPDATA%\peditx-ai` and creates Start Menu shortcuts; `packaging\build.ps1` produces the single-file exe and NSIS installer inputs.

## Project layout

- `src/peditx_ai/`: the backend package, one responsibility per module:
  - `main.py` (argument parsing), `cli.py` (terminal chat), `services.py` (composition root)
  - `web/`: `server.py` (loopback HTTP), `api.py` (one method per endpoint), `static.py` (page and PWA files)
  - `config.py`, `settings_service.py`, `workspace.py`, `paths.py`: settings and locations
  - `model_client.py`, `api_errors.py`, `history.py`, `prompts.py`, `tool_schemas.py`: the model conversation
  - `tools/`: `runner.py` dispatch, `local.py`, `ssh.py`, `smb.py`, `policy.py` (path rules per access mode)
  - `sessions.py`, `attachments.py`, `documents.py`, `persona.py`, `skills.py`, `remote_sync.py`, `git_utils.py`: storage and sync
- `src/run_peditx_ai.py`: launcher used by the installers and the PyInstaller build.
- `web/index.html`: English desktop UI.
- `assets/peditx-ai.png`: app icon and logo (`peditx-ai.ico` is the same image in ICO form).
- `install/install.ps1`: per-user PowerShell installer with Start Menu shortcuts and an uninstaller registry entry.
- `packaging/build.ps1`: PyInstaller single-file build.
- `packaging/installer.nsi`: NSIS per-user installer.
- `.github/workflows/build.yml`: CI build and release.
- `docs/`: design notes and release/integration decisions.

## Portability direction

Keep platform-specific behavior behind `os.name` checks or clearly separated functions inside one module; do not scatter `nt`/`posix` branches through shared logic. Remote SSH payloads stay POSIX because the remote host is a Linux router. The web UI must remain loopback-only until remote authentication and transport protections are implemented. Read `docs/platform-support.md` before adding platform-specific behavior.

## Static checks before pushing

```bash
python3 -m compileall -q src/peditx_ai
python3 scripts/check-errors.py
python3 scripts/test-trim-history.py
node scripts/check-render.js
```

Never compile locally. The exe and installer are produced only by GitHub Actions; see `docs/release.md`.
