from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from solver_adapter.scenario import build_scenario_from_compact
from solver_adapter.script import build_solver_script
from solver_adapter.errors import SolverAdapterError


def _select_hand(data: dict, hand_id: str | None) -> dict:
    hands = data["hands"]
    if not hands:
        raise SystemExit("compact JSON has no hands")
    if hand_id:
        for h in hands:
            if isinstance(h, dict) and str(h.get("id")) == hand_id:
                return h
        raise SystemExit(f"hand id not found: {hand_id}")
    h0 = hands[0]
    if not isinstance(h0, dict):
        raise SystemExit("hand entry must be an object")
    return h0


def main() -> None:
    p = argparse.ArgumentParser(
        description="TexasSolver bridge for compact hand JSON: emit a parameter script, or run a full solve (--solve)."
    )
    p.add_argument("compact_json", type=Path, help="Path to parsed_sample_compact.json (or same schema)")
    p.add_argument("--hand-id", type=str, default=None, help="Hand id; default first hand in file")
    p.add_argument(
        "--ranges-root",
        type=Path,
        default=None,
        help="Path to data/ranges/8max_range (default: <repo>/data/ranges/8max_range)",
    )
    p.add_argument(
        "--solve",
        action="store_true",
        help=(
            "Run TexasSolver and print GTO summary JSON (uses TEXASSOLVER_BIN / TEXASSOLVER_VER_BIN, "
            "or bundled external_solver/TexasSolver-v0.2.0-MacOs/console_solver when present)"
        ),
    )
    p.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="With --solve, also write the GTO summary JSON to this path",
    )
    p.add_argument(
        "--solver-dump",
        type=Path,
        default=None,
        help="With --solve, write raw solver strategy JSON here (default: temp dir only)",
    )
    p.add_argument(
        "--solver-timeout",
        type=float,
        default=None,
        metavar="SEC",
        help=(
            "With --solve, subprocess time limit in seconds (<=0 = no limit). "
            "Default: SOLVER_ADAPTER_TIMEOUT_S env or 3600."
        ),
    )
    p.add_argument(
        "--cache-dir",
        type=Path,
        default=None,
        help="With --solve, directory for exact script-hash result cache (re-use identical solves).",
    )
    args = p.parse_args()

    if not args.compact_json.is_file():
        print(f"not a file: {args.compact_json}", file=sys.stderr)
        raise SystemExit(2)

    repo = Path(__file__).resolve().parents[2]
    ranges_root = args.ranges_root or (repo / "data" / "ranges" / "8max_range")

    if args.solve:
        from solver_adapter.api import solve_compact_hand_file

        try:
            summary = solve_compact_hand_file(
                args.compact_json,
                hand_id=args.hand_id,
                ranges_root=ranges_root,
                output_json=args.solver_dump,
                solver_timeout_s=args.solver_timeout,
                cache_dir=args.cache_dir,
            )
        except SolverAdapterError as e:
            # Keep batch runs moving: emit a structured error JSON instead of a traceback.
            summary = {
                "hand_id": args.hand_id,
                "error": {"type": type(e).__name__, "message": str(e)},
            }
        except Exception as e:
            summary = {
                "hand_id": args.hand_id,
                "error": {"type": type(e).__name__, "message": str(e)},
            }

        text = json.dumps(summary, indent=2) + "\n"
        sys.stdout.write(text)
        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(text, encoding="utf-8")
        return

    data = json.loads(args.compact_json.read_text(encoding="utf-8"))
    hand = _select_hand(data, args.hand_id)
    scenario = build_scenario_from_compact(hand, ranges_root=ranges_root)
    script = build_solver_script(scenario, output_json=Path("/tmp/output_result.json"))
    print(script, end="")


if __name__ == "__main__":
    main()
