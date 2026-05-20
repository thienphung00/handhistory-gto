#!/bin/bash
set -euo pipefail

cd /Users/macos/Downloads/AIWorkflow
export PYTHONPATH="${PWD}/src"
export TEXASSOLVER_BIN="${PWD}/external_solver/TexasSolver-master/TexasSolver-v0.2.0-MacOs/console_solver"

find data/may17_parsed -name "*.json" -print0 | sort -z | while IFS= read -r -d '' file; do
    echo "=================================================="
    echo "Solving $file"
    echo "=================================================="

    if ! python scripts/precompute_solver_cache.py \
        --compact-json "$file" \
        --ranges-root data/ranges/8max_range_4bet \
        --cache-dir data/solver_cache \
        --gto-out-dir data/may17_solved \
        --iterations 100 \
        --threads 1 \
        --preflight-max-board-cards 5; then
        echo "WARNING: failed on $file (continuing)" >&2
    fi
done