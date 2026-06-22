#!/bin/bash
# SessionStart hook: install dependencies so tests run in Claude Code on the web.
# Synchronous (no async JSON) so deps are guaranteed ready before the session starts.
set -euo pipefail

# Only run in the remote (web) environment; local sessions manage their own envs.
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

# CLAUDE_PROJECT_DIR is provided by the harness; fall back to the repo root
# (two levels up from this script) so the hook also runs when invoked directly.
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
cd "$PROJECT_DIR"

# Editable install pulls in runtime deps (PyYAML) + the [dev] extra (pytest).
# Idempotent and cache-friendly: safe to re-run, reuses cached container state.
python3 -m pip install --quiet -e ".[dev]"

echo "session-start: dependencies installed (bbrain + pytest)."
