from __future__ import annotations

import argparse
import json
import time
import traceback
from pathlib import Path
from typing import Any

from solver_adapter.api import solve_compact_hand
from solver_adapter.errors import SolverAdapterError


def _iter_compact_files(root: Path, *, recursive: bool) -> list[Path]:
    if recursive:
        return sorted(root.rglob("*.json"))
    return sorted(root.glob("*.json"))


def main() -> None:
    p = argparse.ArgumentParser(
        description=(
            "Warm the TexasSolver result cache by solving every hand in compact handhistory JSON files."
        )
    )
    p.add_argument(
        "--compact-json",
        type=Path,
        default=None,
        help="Solve every hand inside this single compact JSON file (alternative to scanning --parsed-dir).",
    )
    p.add_argument(
        "--parsed-dir",
        type=Path,
        default=Path("data/handhistory_parsed"),
        help="Directory containing compact handhistory JSON files (default: data/handhistory_parsed)",
    )
    p.add_argument(
        "--recursive",
        action="store_true",
        help="With --parsed-dir: include **/*.json in subdirectories (default: top-level *.json only).",
    )
    p.add_argument(
        "--ranges-root",
        type=Path,
        default=Path("data/ranges/8max_range"),
        help="Ranges root (default: data/ranges/8max_range)",
    )
    p.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("data/solver_cache"),
        help="Cache directory to populate (default: data/solver_cache)",
    )
    p.add_argument(
        "--gto-out-dir",
        type=Path,
        default=None,
        help=(
            "If set, write each successful hand's GTO summary as <hand_id>.json "
            "(indent=2) into this directory."
        ),
    )
    p.add_argument("--iterations", type=int, default=200)
    p.add_argument("--accuracy", type=float, default=0.5)
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--isomorphism", type=int, default=1)
    p.add_argument("--timeout-s", type=float, default=None)
    p.add_argument("--max-hands", type=int, default=0, help="0 = no limit")
    p.add_argument(
        "--resume-after-hand-id",
        type=str,
        default=None,
        help="Skip all hands until after this hand id is seen (useful for resuming).",
    )
    args = p.parse_args()

    parsed_dir: Path = args.parsed_dir
    ranges_root: Path = args.ranges_root
    cache_dir: Path = args.cache_dir

    compact_one: Path | None = args.compact_json
    if compact_one is not None:
        fp = compact_one.resolve()
        if not fp.is_file():
            raise SystemExit(f"not a file: {fp}")
        files = [fp]
    else:
        if not parsed_dir.is_dir():
            raise SystemExit(f"not a directory: {parsed_dir}")
        files = _iter_compact_files(parsed_dir.resolve(), recursive=args.recursive)

    if not ranges_root.exists():
        raise SystemExit(f"ranges_root not found: {ranges_root}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    gto_out: Path | None = args.gto_out_dir
    if gto_out is not None:
        gto_out.mkdir(parents=True, exist_ok=True)

    if not files:
        hint = parsed_dir if compact_one is None else compact_one.parent
        raise SystemExit(f"no .json files found under {hint}")

    total = solved = cached = failed = skipped = 0
    t0 = time.time()
    resume_mode = args.resume_after_hand_id is not None
    last_err: str | None = None

    for fp in files:
        data: dict[str, Any] = json.loads(fp.read_text(encoding="utf-8"))
        hands = data.get("hands")
        if not isinstance(hands, list):
            continue

        for h in hands:
            if not isinstance(h, dict):
                continue
            hid = str(h.get("id") or "")
            if resume_mode:
                skipped += 1
                if hid == args.resume_after_hand_id:
                    resume_mode = False
                continue

            total += 1
            try:
                print(
                    f"[solve] hand_id={hid} file={fp.name} "
                    f"iterations={args.iterations} accuracy={args.accuracy} threads={args.threads}"
                )
                summary = solve_compact_hand(
                    h,
                    ranges_root=ranges_root,
                    output_json=None,
                    solver_timeout_s=args.timeout_s,
                    iterations=args.iterations,
                    accuracy=args.accuracy,
                    threads=args.threads,
                    isomorphism=args.isomorphism,
                    cache_dir=cache_dir,
                )
                solved += 1
                if summary.get("solve", {}).get("cache_hit") is True:
                    cached += 1
                if gto_out is not None:
                    out_path = gto_out / f"{hid}.json"
                    out_path.write_text(
                        json.dumps(summary, indent=2) + "\n",
                        encoding="utf-8",
                    )
            except SolverAdapterError:
                failed += 1
                last_err = traceback.format_exc(limit=5)
            except Exception:
                failed += 1
                last_err = traceback.format_exc(limit=5)

            if total % 25 == 0:
                dt = max(1e-6, time.time() - t0)
                r = total / dt
                print(
                    f"[{fp.name}] hands={total} solved={solved} cache_hits={cached} "
                    f"failed={failed} rate={r:.2f}/s"
                )
                if last_err:
                    print("  last_error:")
                    for line in last_err.rstrip().splitlines()[-8:]:
                        print(f"    {line}")

            if args.max_hands and total >= args.max_hands:
                break

        if args.max_hands and total >= args.max_hands:
            break

    dt = max(1e-6, time.time() - t0)
    r = total / dt
    print(
        f"Done. hands={total} solved={solved} cache_hits={cached} failed={failed} skipped={skipped} "
        f"elapsed_s={dt:.1f} rate={r:.2f}/s cache_dir={cache_dir}"
    )
    if last_err:
        print("last_error:")
        for line in last_err.rstrip().splitlines()[-12:]:
            print(f"  {line}")


if __name__ == "__main__":
    main()

