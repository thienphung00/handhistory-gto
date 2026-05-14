#!/usr/bin/env bash
#
# GG raw hand history -> compact parsed JSON (--compact schema).
#
# Usage:
#   ./scripts/rerun_parser.sh INPUT.txt OUTPUT.json
#   ./scripts/rerun_parser.sh "data/handhistory_2/session.txt"
#      (writes session.txt.json next to the input if OUTPUT is omitted — usually you want OUTPUT set)
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
export PYTHONPATH="${REPO_ROOT}/src"

INPUT="${1:?Usage: $0 INPUT.txt [OUTPUT.json (compact)]}"
OUTPUT="${2:-}"

if [[ -z "$OUTPUT" ]]; then
  OUTPUT="${INPUT%.txt}.json"
fi

mkdir -p "$(dirname "$OUTPUT")"

python -m parser "$INPUT" --compact -o "$OUTPUT"
