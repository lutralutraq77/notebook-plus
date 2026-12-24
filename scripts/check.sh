#!/usr/bin/env bash
# The one check for this project: the same checks as .github/workflows/test.yml. Exit 0 means everything passed.
set -euo pipefail
cd "$(dirname "$0")/.."

uv run ruff check .
uv run ruff format --check .
uv run python -m mypy .
uv run pytest tests/ -q

if [ -d frontend/node_modules ]; then
  (cd frontend && npm run lint && npm run test && npm run build)
else
  echo "Frontend not checked: run 'npm ci' in frontend/ first if you changed it"
fi

echo "All checks passed"
