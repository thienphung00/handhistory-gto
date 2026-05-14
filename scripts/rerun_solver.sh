#!/usr/bin/env bash
#
# Run TexasSolver via the bundled adapter for compact parsed JSON and write GTO
# summaries (--gto-out-dir). Requires TEXASSOLVER_BIN in the environment unless
# you only use cached results.
#
# Single session file (typical layout under data/handhistory_parsed/<session>/…):
#
#   ./scripts/rerun_solver.sh \
#     "data/handhistory_parsed/GG20260508-1130_Bounty_Hunters_2.50_7Max/GG20260508-1130.json" \
#     "data/handhistory_solved/GG20260508-1130_Bounty_Hunters_2.50_7Max/gto_summary"
#
# All compact JSON anywhere under handhistory_parsed/ (recursive; flat gto-out):
#
#   ./scripts/rerun_solver_all_parsed.sh
#   # or manually:
#   ./scripts/precompute_solver_cache.py --recursive --parsed-dir … --gto-out-dir …
#
# Override knobs with env vars: RANGES_ROOT, CACHE_DIR, ITERATIONS, THREADS
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
export PYTHONPATH="${REPO_ROOT}/src"

COMPACT_JSON="${1:-}"
GTO_SUMMARY_DIR="${2:-}"

if [[ -z "$COMPACT_JSON" ]] || [[ -z "$GTO_SUMMARY_DIR" ]]; then
  echo "Usage: $0 COMPACT_JSON GTO_SUMMARY_OUT_DIR"
  echo "  Writes one TM*.json per hand id into GTO_SUMMARY_OUT_DIR via scripts/precompute_solver_cache.py."
  exit 1
fi

RANGES_ROOT="${RANGES_ROOT:-${REPO_ROOT}/data/ranges/8max_range}"
CACHE_DIR="${CACHE_DIR:-${REPO_ROOT}/data/solver_cache}"
ITERATIONS="${ITERATIONS:-200}"
THREADS="${THREADS:-8}"

python scripts/precompute_solver_cache.py \
  --compact-json "$COMPACT_JSON" \
  --ranges-root "$RANGES_ROOT" \
  --cache-dir "$CACHE_DIR" \
  --gto-out-dir "$GTO_SUMMARY_DIR" \
  --iterations "$ITERATIONS" \
  --threads "$THREADS"
