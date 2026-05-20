#!/usr/bin/env bash
# Remove solver cache entries for all hands under data/may17_parsed (and keys
# referenced in data/may17_solved). Uses the same script knobs as rerun_solver_may17.sh.
#
#   ./scripts/clear_may17_solver_cache.sh
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
export PYTHONPATH="${REPO_ROOT}/src"
export REPO_ROOT

export PARSED_ROOT="${PARSED_ROOT:-data/may17_parsed}"
export SOLVED_DIR="${GTO_OUT:-data/may17_solved}"
export RANGES_ROOT="${RANGES_ROOT:-data/ranges/8max_range_4bet}"
export CACHE_DIR="${CACHE_DIR:-data/solver_cache}"
export ITERATIONS="${ITERATIONS:-200}"
export THREADS="${THREADS:-8}"

exec python3 - <<'PY'
import json
import os
import sys
from pathlib import Path

from solver_adapter.scenario import build_scenario_from_compact
from solver_adapter.script import build_solver_script
from solver_adapter.solve_cache import solve_script_cache_key

repo = Path(os.environ.get("REPO_ROOT", ".")).resolve()
parsed_root = repo / os.environ["PARSED_ROOT"]
solved_dir = repo / os.environ["SOLVED_DIR"]
cache_dir = repo / os.environ["CACHE_DIR"]
ranges_root = repo / os.environ["RANGES_ROOT"]
if not ranges_root.is_dir():
    ranges_root = repo / "data/ranges/8max_range"

iterations = int(os.environ.get("ITERATIONS", "200"))
threads = int(os.environ.get("THREADS", "8"))

keys: set[str] = set()
for fp in sorted(parsed_root.rglob("*.json")):
    data = json.loads(fp.read_text(encoding="utf-8"))
    for h in data.get("hands") or []:
        if not isinstance(h, dict):
            continue
        sc = build_scenario_from_compact(h, ranges_root=ranges_root)
        script = build_solver_script(
            sc,
            output_json=Path("/tmp/out.json"),
            max_iteration=iterations,
            accuracy=0.5,
            threads=threads,
            use_isomorphism=1,
        )
        keys.add(solve_script_cache_key(script))

if solved_dir.is_dir():
    for p in solved_dir.glob("*.json"):
        s = json.loads(p.read_text(encoding="utf-8"))
        ck = (s.get("solve") or {}).get("cache_key")
        if isinstance(ck, str) and ck:
            keys.add(ck)

deleted = 0
for k in keys:
    path = cache_dir / f"{k}.json"
    if path.is_file():
        path.unlink()
        deleted += 1

print(f"Removed {deleted} cache file(s) for {len(keys)} may17 key(s) under {cache_dir}")
if deleted == 0:
    sys.exit(0)
PY
