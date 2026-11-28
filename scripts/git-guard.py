#!/usr/bin/env python3
"""Claude Code PreToolUse hook: enforce docs/GIT_PRACTICES.md on Bash git/gh commands.

Reads the hook JSON on stdin; exit 2 (reason on stderr) blocks the command.
"""
import json, re, shlex, subprocess, sys

PREFIXES = "feat|bug|fix|chore|docs|refactor|test|ci|perf|style|build"
BRANCH_RE = re.compile(rf"^(?:{PREFIXES})/[a-z0-9][a-z0-9._-]*$")
PROTECTED = {"main", "dev"}


def block(msg):
    print(f"git-guard: {msg} (see docs/GIT_PRACTICES.md)", file=sys.stderr)
    sys.exit(2)


def current_branch(cwd):
    r = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip()


def opt(args, *names):
    for i, a in enumerate(args):
        for n in names:
            if a == n and i + 1 < len(args):
                return args[i + 1]
            if a.startswith(n + "="):
                return a.split("=", 1)[1]
    return None


def check(seg, branch, cwd):
    try:
        t = shlex.split(seg)
    except ValueError:
        return
    while t and t[0] == "sudo":
        t = t[1:]
    # drop `git -C path` style global options
    if t[:1] == ["git"]:
        t = ["git"] + [a for i, a in enumerate(t[1:], 1) if not (a == "-C" or t[i - 1] == "-C")]
    if len(t) < 2:
        return
    cmd, sub, rest = t[0], t[1], t[2:]
    pos = [a for a in rest if not a.startswith("-")]

    if cmd == "git":
        if sub in ("commit", "merge", "rebase", "cherry-pick", "revert", "am") and branch == "main":
            block(f"`git {sub}` on main is not allowed; branch off dev and open a PR")
        if sub == "push":
            force = any(a in ("-f", "--force") or a.startswith("--force=") for a in rest)
            refs = pos[1:] if len(pos) > 1 else []
            dests = [r.split(":")[-1].removeprefix("refs/heads/") for r in refs] or [branch]
            if "--delete" in rest or "-d" in rest:
                dests = pos[1:]
            for d in dests:
                if d == "main":
                    block("pushing to main is not allowed; main only changes via a PR from dev")
                if d == "dev" and force:
                    block("force-pushing dev is not allowed")
            if "--all" in rest or "--mirror" in rest:
                block("`git push --all/--mirror` could touch main")
        names = []
        if sub in ("checkout", "switch"):
            names = [opt(rest, "-b", "-B", "-c", "-C", "--orphan")]
        elif sub == "branch" and pos and not any(a in rest for a in ("-d", "-D", "-m", "-M", "--list", "-l")):
            names = [pos[0]]
        for n in filter(None, names):
            if n != "dev" and not BRANCH_RE.match(n):
                block(f"branch '{n}' must match <{PREFIXES}>/<kebab-name>")
    elif cmd == "gh" and sub == "pr" and pos[:1] == ["create"]:
        base = opt(rest, "--base", "-B")
        head = (opt(rest, "--head", "-H") or branch).split(":")[-1]
        if not base:
            block("pass --base explicitly (dev, or main only from dev)")
        if base == "main" and head != "dev":
            block(f"PR into main must come from dev, not '{head}'")
        if base == "dev" and (head in PROTECTED or not BRANCH_RE.match(head)):
            block(f"PR into dev must come from a <{PREFIXES}>/ branch, not '{head}'")
        if base not in PROTECTED:
            block("PRs must target dev (or main from dev)")


def main():
    data = json.load(sys.stdin)
    if data.get("tool_name") != "Bash":
        return
    cwd = data.get("cwd") or "."
    command = data["tool_input"].get("command", "")
    branch = current_branch(cwd)
    # heredoc bodies are data, not commands
    command = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?\n\s*\1\b", "", command, flags=re.S)
    for seg in re.split(r"&&|\|\||[;|\n]", command):
        seg = seg.strip()
        if re.match(r"(sudo\s+)?(git|gh)\s", seg):
            check(seg, branch, cwd)


if __name__ == "__main__":
    main()
