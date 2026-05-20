#!/usr/bin/env bash
#
# Re-solve all compact JSON under data/may17_parsed → data/may17_solved.
# Uses scripts/precompute_solver_cache.py (cache + optional GTO summaries).
# Requires TEXASSOLVER_BIN unless every hand hits data/solver_cache.
#
#   export TEXASSOLVER_BIN=/path/to/console_solver
#   ./scripts/rerun_solver_may17.sh
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
export PYTHONPATH="${REPO_ROOT}/src"

PARSED_ROOT="${PARSED_ROOT:-data/may17_parsed}"
GTO_OUT="${GTO_OUT:-data/may17_solved}"
RANGES_ROOT="${RANGES_ROOT:-data/ranges/8max_range_4bet}"
CACHE_DIR="${CACHE_DIR:-data/solver_cache}"
ITERATIONS="${ITERATIONS:-200}"
THREADS="${THREADS:-8}"
PREFLIGHT_MAX_BOARD_CARDS="${PREFLIGHT_MAX_BOARD_CARDS:-5}"

exec python "${REPO_ROOT}/scripts/precompute_solver_cache.py" \
  --parsed-dir "${PARSED_ROOT}" \
  --recursive \
  --ranges-root "${RANGES_ROOT}" \
  --cache-dir "${CACHE_DIR}" \
  --gto-out-dir "${GTO_OUT}" \
  --iterations "${ITERATIONS}" \
  --threads "${THREADS}" \
  --preflight-max-board-cards "${PREFLIGHT_MAX_BOARD_CARDS}"
