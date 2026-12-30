#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

config="${1:-config/mockingbird.mock.toml}"
uv run mockingbird --config "$config" doctor
