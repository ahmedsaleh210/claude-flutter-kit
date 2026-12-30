#!/bin/sh
# PreToolUse hook for Bash: notes when a shell command starts, so format_dart_bash.py
# can tell the .dart files that command wrote from the ones that were already there.
# Shell, not Python: it runs before every command and must cost next to nothing.
# Always exits 0 with no output — it never takes part in the permission decision.

input=$(cat)
field() {
  printf '%s' "$input" | sed -n "s/.*\"$1\" *: *\"\([A-Za-z0-9_.-]*\)\".*/\1/p" | head -n 1
}
session=$(field session_id)
call=$(field tool_use_id)
[ -n "$session" ] && [ -n "$call" ] || exit 0

dir="${TMPDIR:-/tmp}/flutter-kit-format/$session"
mkdir -p "$dir" 2>/dev/null && : > "$dir/$call"
exit 0
