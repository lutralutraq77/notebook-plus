#!/usr/bin/env bash
# The one check for this project. Exit 0 means everything passed.
# GitHub runs the same commands as separate jobs (.github/workflows/test.yml).
set -euo pipefail
cd "$(dirname "$0")/.."

uv run ruff check .
uv run ruff format --check .
uv run python -m mypy .
uv run pytest -q tests/

cd frontend
npm run lint
npm run test
npm run build

echo "All checks passed"
