#!/usr/bin/env bash
#
# Solve every compact .json found under PARSED_ROOT (recursive) and emit GTO summaries
# into a single flat GTO_OUT directory (filenames are <hand_id>.json — ids should be unique).
#
# Requires TEXASSOLVER_BIN (unless everything hits CACHE_DIR).
#
#   PARSED_ROOT=… GTO_OUT=… CACHE_DIR=… ./scripts/rerun_solver_all_parsed.sh
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
export PYTHONPATH="${REPO_ROOT}/src"

PARSED_ROOT="${PARSED_ROOT:-${REPO_ROOT}/data/handhistory_parsed}"
GTO_OUT="${GTO_OUT:-${REPO_ROOT}/data/handhistory_solved/all_flat_gto_summary}"
RANGES_ROOT="${RANGES_ROOT:-${REPO_ROOT}/data/ranges/8max_range}"
CACHE_DIR="${CACHE_DIR:-${REPO_ROOT}/data/solver_cache}"
ITERATIONS="${ITERATIONS:-200}"
THREADS="${THREADS:-8}"

mkdir -p "$GTO_OUT" "$CACHE_DIR"

python scripts/precompute_solver_cache.py \
  --parsed-dir "$PARSED_ROOT" \
  --recursive \
  --ranges-root "$RANGES_ROOT" \
  --cache-dir "$CACHE_DIR" \
  --gto-out-dir "$GTO_OUT" \
  --iterations "$ITERATIONS" \
  --threads "$THREADS"
