#!/usr/bin/env python3
"""PostToolUse hook for Bash: formats the .dart files a shell command wrote.

Claude often edits through the shell (heredocs, small scripts), and format_dart.sh
only sees the Edit and Write tools. This hook covers the rest: mark_bash_start.sh
notes when a command starts, and this script, when it ends, runs `dart format` on the
hand-written .dart files that git reports as changed and that were written since then.
It tells Claude which ones it reformatted, so it re-reads them before its next
search-and-replace.

It leaves alone: generated files, files written before the command started (someone
else's work), conflicted files, and everything while a merge, rebase or cherry-pick is
under way or when the command itself moves the tree with git (merge, stash, checkout…)
— those bring in code this session didn't write.

Always exits 0 and never blocks a command.
"""

import json
import os
import re
import subprocess
import sys
import time

SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]+$")
GENERATED = (".g.dart", ".freezed.dart", ".gen.dart", ".config.dart", ".mocks.dart")
# git subcommands that write files this session didn't author. Matched right after
# `git` and its own options, so a commit message that says "apply" or "merge" isn't one.
TREE_MOVING = re.compile(
    r"\bgit\s+(?:-[Cc]\s+\S+\s+|--?[\w-]+(?:=\S+)?\s+)*"
    r"(merge|rebase|cherry-pick|revert|stash|checkout|switch|restore|reset|pull|apply|am)\b"
)
CD_TARGET = re.compile(r"""(?:^|[;&|(\n])\s*cd\s+(?:"([^"\n]+)"|'([^'\n]+)'|([^\s;&|)]+))""")
IN_PROGRESS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "rebase-merge", "rebase-apply")
UNMERGED = {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}
MAX_FILES = 300  # more than that is a bulk rewrite, not an edit
STALE_AFTER = 24 * 60 * 60


def started_at(payload: dict):
    """Returns the command's start time and removes its marker; None if there is none.

    The marker is an empty file mark_bash_start.sh creates: its modification time is
    the start. Same folder and same naming there.
    """
    session, call = str(payload.get("session_id") or ""), str(payload.get("tool_use_id") or "")
    if not (SAFE_ID.match(session) and SAFE_ID.match(call)):
        return None
    folder = os.path.join(os.environ.get("TMPDIR") or "/tmp", "flutter-kit-format", session)
    path = os.path.join(folder, call)
    try:
        started = os.path.getmtime(path)
    except OSError:
        return None
    try:
        os.remove(path)
        for name in os.listdir(folder):  # markers of commands that never finished
            other = os.path.join(folder, name)
            if time.time() - os.path.getmtime(other) > STALE_AFTER:
                os.remove(other)
    except OSError:
        pass
    return started


def git(folder: str, *args: str):
    try:
        done = subprocess.run(["git", "-C", folder, *args], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def repositories(cwd: str, command: str) -> list:
    """Git roots the command may have written to: the session's folder and any `cd` target."""
    folders = [cwd] if cwd else []
    for match in CD_TARGET.finditer(command):
        target = os.path.expanduser(next(group for group in match.groups() if group))
        folders.append(target if os.path.isabs(target) else os.path.join(cwd or "", target))
    roots = []
    for folder in folders:
        folder = os.path.realpath(folder)
        if not os.path.isdir(folder) or any(folder == root or folder.startswith(root + os.sep) for root, _ in roots):
            continue
        answer = git(folder, "rev-parse", "--show-toplevel", "--absolute-git-dir")
        lines = answer.splitlines() if answer else []
        if len(lines) == 2 and lines[0] not in [root for root, _ in roots]:
            roots.append((lines[0], lines[1]))
    return roots


def written_dart_files(root: str, started: float) -> list:
    listing = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", "*.dart")
    if not listing:
        return []
    files, entries, index = [], listing.split("\0"), 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        state, name = entry[:2], entry[3:]
        if "R" in state or "C" in state:
            index += 1  # the next entry is the path it was renamed or copied from
        if state in UNMERGED or name.endswith(GENERATED) or not name.endswith(".dart"):
            continue
        path = os.path.join(root, name)
        try:
            if os.path.islink(path) or os.path.getmtime(path) < started:
                continue
        except OSError:
            continue  # deleted
        files.append(path)
    return files


def read_bytes(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return b""


def post(payload: dict) -> None:
    started = started_at(payload)
    command = (payload.get("tool_input") or {}).get("command") or ""
    if started is None or TREE_MOVING.search(command):
        return
    reformatted = []
    for root, git_dir in repositories(payload.get("cwd") or "", command):
        if any(os.path.exists(os.path.join(git_dir, name)) for name in IN_PROGRESS):
            continue
        files = written_dart_files(root, started)
        if not files or len(files) > MAX_FILES:
            continue
        before = {path: read_bytes(path) for path in files}
        try:
            subprocess.run(["dart", "format", *files], cwd=root, capture_output=True, timeout=25)
        except (OSError, subprocess.SubprocessError):
            continue
        reformatted += [os.path.relpath(path, root) for path in files if read_bytes(path) != before[path]]
    if not reformatted:
        return
    shown = ", ".join(reformatted[:10]) + (f" and {len(reformatted) - 10} more" if len(reformatted) > 10 else "")
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": payload.get("hook_event_name") or "PostToolUse",
            "additionalContext": (
                f"dart format reformatted {len(reformatted)} file(s) this command wrote: {shown}. "
                "The text on disk now differs from what you wrote: re-read a file before the next "
                "search-and-replace on it. Formatting is automatic — don't run `dart format` yourself."
            ),
        }
    }))


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        if payload.get("tool_name", "Bash") == "Bash":
            post(payload)
    except Exception:  # a formatting hiccup must never get in the way of a command
        pass


if __name__ == "__main__":
    main()
    sys.exit(0)
