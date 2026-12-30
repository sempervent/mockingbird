#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required" >&2
  exit 1
fi

uv sync --locked
echo "Mockingbird bootstrap complete."
echo "Next: uv run mockingbird --config config/mockingbird.mock.toml doctor"
