#!/usr/bin/env python3
"""Fail if multistreet solved summaries lack decision_points for observed streets."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _incomplete_reason(summary: dict) -> str | None:
    spot = summary.get("spot") or {}
    board = str(spot.get("board") or "").strip()
    dps = summary.get("decision_points")
    if not isinstance(dps, list):
        return "no decision_points array"
    streets = {d.get("street") for d in dps if isinstance(d, dict)}
    missing: list[str] = []
    if len(board) >= 8 and summary.get("turn_line") and "turn" not in streets:
        missing.append("turn")
    if len(board) >= 10 and summary.get("river_line") and "river" not in streets:
        missing.append("river")
    if missing:
        return f"missing={missing}"
    return None


def _scan(solved_dir: Path) -> list[str]:
    incomplete: list[str] = []
    for path in sorted(solved_dir.glob("*.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        reason = _incomplete_reason(summary)
        if reason:
            incomplete.append(f"{path.name}\t{reason}")
    return incomplete


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "solved_dir",
        type=Path,
        nargs="?",
        default=Path("data/may17_solved"),
        help="Directory of per-hand GTO summary JSON files",
    )
    args = p.parse_args()
    root: Path = args.solved_dir
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    incomplete = _scan(root)

    if incomplete:
        print(f"incomplete decision_points: {len(incomplete)}", file=sys.stderr)
        for line in incomplete:
            print(line, file=sys.stderr)
        return 1

    n = len(list(root.glob("*.json")))
    print(f"ok: {n} summaries, multistreet decision_points present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
