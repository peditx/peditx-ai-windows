# Git practices

## Branches

- `main`: protected, release line. Nobody commits or pushes to it. It changes only through a pull request **from `dev`**.
- `dev`: integration branch. Only receives PRs from topic branches and is the only branch that may be merged into `main`.
- Topic branches: `<type>/<kebab-name>`, branched from `dev`, merged **only into `dev`**.

| Type | Use |
| --- | --- |
| `feat/` | new behavior |
| `bug/` or `fix/` | bug fix |
| `chore/` | tooling, deps, housekeeping |
| `docs/` | documentation only |
| `refactor/` `test/` `ci/` `perf/` `style/` `build/` | as named |

Example: `feat/session-export`, `bug/ask-mode-path-check`.

## Flow

```bash
git switch dev && git pull
git switch -c feat/my-change
# work, run the static checks in CONTRIBUTING.md
git push -u origin feat/my-change
gh pr create --base dev
# release: PR dev -> main
gh pr create --base main --head dev
```

## Rules

- One logical change per PR; imperative commit subjects (`Add X`, `Fix Y`).
- No force-push to `main` or `dev`. Delete topic branches after merge.
- Never compile locally; the exe and installer come from GitHub Actions only (`docs/release.md`).

## Enforcement

1. **GitHub**: branch protection on `main` (PR required, no force-push/deletion) and the `branch-policy` workflow, which fails any PR into `main` not from `dev` and any PR into `dev` not from a typed branch.
2. **Claude Code hook**: `scripts/git-guard.py`, registered in `.claude/settings.local.json` (machine-local, gitignored). It blocks commits/merges on `main`, pushes to `main`, force-pushes to `dev`, badly named new branches, and `gh pr create` with a wrong base/head. Re-create the registration on a new machine:

```json
{"hooks":{"PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"python \"$CLAUDE_PROJECT_DIR/scripts/git-guard.py\""}]}]}}
```
