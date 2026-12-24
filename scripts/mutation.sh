#!/usr/bin/env bash
# Mutation testing: makes small deliberate bugs ("mutants") in your code and checks the tests catch them.
# Green tests that miss most mutants are weak tests.
# Usage:  bash scripts/mutation.sh            only code changed since the main branch (fast; what PRs run)
#         bash scripts/mutation.sh <base>     only code changed since <base>, e.g. origin/develop
#         bash scripts/mutation.sh --all      the whole project (slow; CI runs this weekly)
# Pass mark: at least MUTATION_MIN percent of mutants caught (default 80).
set -euo pipefail
cd "$(dirname "$0")/.."
MIN="${MUTATION_MIN:-80}"
KILLED=0
SURVIVED=0
if [ "${1:-}" = "--all" ]; then
  SCOPE=all
  CHANGED=""
else
  SCOPE=diff
  # The branch to compare with: the one given, else the repository's main branch, whatever it is called
  default_base() {
    local b
    b="$(git symbolic-ref -q --short refs/remotes/origin/HEAD || true)"
    for b in $b origin/main origin/master; do
      if git rev-parse -q --verify "$b^{commit}" >/dev/null; then echo "$b"; return; fi
    done
    echo origin/main
  }
  BASE="${1:-$(default_base)}"
  if ! MB="$(git merge-base "$BASE" HEAD 2>/dev/null)"; then
    echo "MUTATION CHECK FAILED TO START: can't find $BASE. Run: git fetch origin"
    exit 2
  fi
  # Committed, uncommitted and new untracked files since the branch point; deleted files left out
  CHANGED="$(git diff --name-only --diff-filter=AMR "$MB"; git ls-files --others --exclude-standard)"
fi
# Python: mutmut. With a src/ layout it finds the code itself; otherwise add to pyproject.toml:
#   [tool.mutmut]
#   paths_to_mutate = ["your_package/"]
set -f # keep the * in module patterns literal
NAMES=""
if [ "$SCOPE" = diff ]; then
  for f in $(printf '%s\n' "$CHANGED" | grep -E '\.py$' | grep -vE '(^|/)(tests?/|conftest\.py$|test_[^/]*\.py$|[^/]*_test\.py$)' || true); do
    m="${f#src/}"; m="${m%.py}"; m="${m%/__init__}"; NAMES="$NAMES ${m//\//.}*"
  done
  if [ -z "$NAMES" ]; then echo "No changed Python code to mutate."; exit 0; fi
fi
rm -rf mutants
trap 'rm -rf mutants' EXIT # stops leftovers confusing ruff and pytest
uv run --with mutmut mutmut run $NAMES
uv run --with mutmut mutmut results || true
uv run --with mutmut mutmut export-cicd-stats >/dev/null
# uv's Python, not python3: on Windows python3 can be a Microsoft Store placeholder. tr drops Windows line endings.
read -r KILLED SURVIVED < <(uv run python -c "import json; d = json.load(open('mutants/mutmut-cicd-stats.json')); print(d['killed'] + d['timeout'], d['survived'] + d['no_tests'])" | tr -d '\r')
set +f
TOTAL=$((KILLED + SURVIVED))
if [ "$TOTAL" -eq 0 ]; then
  echo "No mutants to test in the changed code. Mutation check passed."
  exit 0
fi
SCORE=$((100 * KILLED / TOTAL))
echo "Mutation score: $SCORE% ($KILLED of $TOTAL mutants caught; pass mark $MIN%)"
if [ "$SCORE" -lt "$MIN" ]; then
  echo "MUTATION CHECK FAILED: the tests miss too many deliberate bugs. Add or strengthen tests; never weaken the code or the check."
  exit 1
fi
echo "Mutation check passed"
