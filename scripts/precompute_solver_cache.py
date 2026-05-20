from __future__ import annotations

import argparse
import json
import time
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TextIO

from solver_adapter.api import solve_compact_hand
from solver_adapter.errors import SolverAdapterError, SpotPreflightSkippedError


def _iter_compact_files(root: Path, *, recursive: bool) -> list[Path]:
    if recursive:
        return sorted(root.rglob("*.json"))
    return sorted(root.glob("*.json"))


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _append_ledger_line(fp: TextIO, record: dict[str, Any]) -> None:
    fp.write(json.dumps(record, ensure_ascii=False) + "\n")
    fp.flush()


def _resume_hint(hand_id: str) -> str:
    return f"To resume after this hand: --resume-after-hand-id {hand_id}"


@dataclass(frozen=True)
class PrecomputeConfig:
    ranges_root: Path
    cache_dir: Path
    gto_out_dir: Path | None
    iterations: int
    accuracy: float
    threads: int
    isomorphism: int
    solver_timeout_s: float | None
    max_hands: int
    resume_after_hand_id: str | None
    failure_ledger: Path | None
    preflight_log: bool
    preflight_max_board_cards: int | None
    preflight_max_eff_stack_bb: float | None
    preflight_max_total_action_tokens: int | None


def _solve_with_sigabrt_retry(
    hand: dict[str, Any],
    cfg: PrecomputeConfig,
    *,
    print_fn: Callable[..., None],
) -> dict[str, Any]:
    """Invoke solve_compact_hand; retry once on transient TexasSolver SIGABRT."""
    kwargs = dict(
        ranges_root=cfg.ranges_root,
        output_json=None,
        solver_timeout_s=cfg.solver_timeout_s,
        iterations=cfg.iterations,
        accuracy=cfg.accuracy,
        threads=cfg.threads,
        isomorphism=cfg.isomorphism,
        cache_dir=cfg.cache_dir,
        preflight_log=cfg.preflight_log,
        preflight_max_board_cards=cfg.preflight_max_board_cards,
        preflight_max_eff_stack_bb=cfg.preflight_max_eff_stack_bb,
        preflight_max_total_action_tokens=cfg.preflight_max_total_action_tokens,
    )
    try:
        return solve_compact_hand(hand, **kwargs)
    except SolverAdapterError as e:
        if "SIGABRT" not in str(e):
            raise
        print_fn("[solve] SIGABRT — retrying once after brief pause")
        time.sleep(2.0)
        return solve_compact_hand(hand, **kwargs)


@dataclass
class PrecomputeStats:
    total: int = 0
    solved: int = 0
    cached: int = 0
    failed: int = 0
    skipped_resume: int = 0
    skipped_preflight: int = 0
    last_err: str | None = None
    last_hand_id: str | None = None

    def print_progress(self, fp_name: str, t0: float, *, print_fn: Callable[..., None]) -> None:
        dt = max(1e-6, time.time() - t0)
        r = self.total / dt
        print_fn(
            f"[{fp_name}] hands={self.total} solved={self.solved} cache_hits={self.cached} "
            f"failed={self.failed} skipped_preflight={self.skipped_preflight} "
            f"rate={r:.2f}/s"
        )
        if self.last_err:
            print_fn("  last_error:")
            for line in self.last_err.rstrip().splitlines()[-8:]:
                print_fn(f"    {line}")


def run_precompute(
    files: list[Path],
    cfg: PrecomputeConfig,
    t0: float,
    *,
    print_fn: Callable[..., None] = print,
) -> PrecomputeStats:
    """
    Core batch loop (separated for tests). Writes optional JSONL ledger append-only.
    """
    stats = PrecomputeStats()
    ledger_fp: TextIO | None = None
    if cfg.failure_ledger is not None:
        cfg.failure_ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger_fp = cfg.failure_ledger.open("a", encoding="utf-8")

    try:
        resume_mode = cfg.resume_after_hand_id is not None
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
                    stats.skipped_resume += 1
                    if hid == cfg.resume_after_hand_id:
                        resume_mode = False
                    continue

                stats.total += 1
                stats.last_hand_id = hid or stats.last_hand_id
                try:
                    print_fn(
                        f"[solve] hand_id={hid} file={fp.name} "
                        f"iterations={cfg.iterations} accuracy={cfg.accuracy} threads={cfg.threads}"
                    )
                    summary = _solve_with_sigabrt_retry(
                        h,
                        cfg,
                        print_fn=print_fn,
                    )
                    stats.solved += 1
                    if summary.get("solve", {}).get("cache_hit") is True:
                        stats.cached += 1
                    if cfg.gto_out_dir is not None:
                        out_path = cfg.gto_out_dir / f"{hid}.json"
                        out_path.write_text(
                            json.dumps(summary, indent=2) + "\n",
                            encoding="utf-8",
                        )
                except SpotPreflightSkippedError as e:
                    stats.skipped_preflight += 1
                    stats.last_err = traceback.format_exc(limit=8)
                    print_fn(_resume_hint(hid))
                    if ledger_fp is not None:
                        _append_ledger_line(
                            ledger_fp,
                            {
                                "ts": _utc_now_iso(),
                                "status": "skipped_preflight",
                                "hand_id": hid,
                                "source_file": fp.name,
                                "reason": e.reason,
                                "message": str(e),
                                "metrics": e.metrics,
                            },
                        )
                except SolverAdapterError:
                    stats.failed += 1
                    stats.last_err = traceback.format_exc(limit=8)
                    print_fn(_resume_hint(hid))
                    if ledger_fp is not None:
                        _append_ledger_line(
                            ledger_fp,
                            {
                                "ts": _utc_now_iso(),
                                "status": "failed",
                                "hand_id": hid,
                                "source_file": fp.name,
                                "error": stats.last_err,
                            },
                        )
                except Exception:
                    stats.failed += 1
                    stats.last_err = traceback.format_exc(limit=8)
                    print_fn(_resume_hint(hid))
                    if ledger_fp is not None:
                        _append_ledger_line(
                            ledger_fp,
                            {
                                "ts": _utc_now_iso(),
                                "status": "failed",
                                "hand_id": hid,
                                "source_file": fp.name,
                                "error": stats.last_err,
                            },
                        )

                if stats.total % 25 == 0:
                    stats.print_progress(fp.name, t0, print_fn=print_fn)

                if cfg.max_hands and stats.total >= cfg.max_hands:
                    break

            if cfg.max_hands and stats.total >= cfg.max_hands:
                break
    finally:
        if ledger_fp is not None:
            ledger_fp.close()

    return stats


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
    p.add_argument(
        "--threads",
        type=int,
        default=2,
        help=(
            "TexasSolver set_thread_num (default: 2). Higher values use more RAM; "
            "use 1 on memory-tight machines when precomputing cache."
        ),
    )
    p.add_argument("--isomorphism", type=int, default=1)
    p.add_argument("--timeout-s", type=float, default=None)
    p.add_argument("--max-hands", type=int, default=0, help="0 = no limit")
    p.add_argument(
        "--resume-after-hand-id",
        type=str,
        default=None,
        help="Skip all hands until after this hand id is seen (useful for resuming).",
    )
    p.add_argument(
        "--failure-ledger",
        type=Path,
        default=None,
        help=(
            "Append JSONL rows for failures and preflight skips (default: "
            "<cache-dir>/precompute_failures.jsonl). Use an absolute path to place elsewhere."
        ),
    )
    p.add_argument(
        "--no-failure-ledger",
        action="store_true",
        help="Disable writing the JSONL failure ledger.",
    )
    p.add_argument(
        "--preflight-log",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Log one [preflight] line per hand before solving (default: true).",
    )
    p.add_argument(
        "--preflight-max-board-cards",
        type=int,
        default=4,
        help=(
            "Skip solving when the board has more than this many cards (default: 4, i.e. skip "
            "river runouts / 5-card boards). Set 5 to allow solving river trees (highest RAM use)."
        ),
    )
    p.add_argument(
        "--preflight-max-eff-stack-bb",
        type=float,
        default=None,
        help=(
            "Skip when normalized effective stack (bb) is strictly greater than this value. "
            "Unset = disabled. Example: 80 avoids very deep trees on laptops."
        ),
    )
    p.add_argument(
        "--preflight-max-action-tokens",
        type=int,
        default=None,
        help="Skip when flop+turn+river line token count exceeds this (unset = disabled).",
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

    if args.no_failure_ledger:
        ledger_path: Path | None = None
    elif args.failure_ledger is not None:
        ledger_path = args.failure_ledger.expanduser().resolve()
    else:
        ledger_path = cache_dir / "precompute_failures.jsonl"

    cfg = PrecomputeConfig(
        ranges_root=ranges_root.resolve(),
        cache_dir=cache_dir.resolve(),
        gto_out_dir=gto_out.resolve() if gto_out is not None else None,
        iterations=args.iterations,
        accuracy=args.accuracy,
        threads=args.threads,
        isomorphism=args.isomorphism,
        solver_timeout_s=args.timeout_s,
        max_hands=args.max_hands,
        resume_after_hand_id=args.resume_after_hand_id,
        failure_ledger=ledger_path,
        preflight_log=args.preflight_log,
        preflight_max_board_cards=args.preflight_max_board_cards,
        preflight_max_eff_stack_bb=args.preflight_max_eff_stack_bb,
        preflight_max_total_action_tokens=args.preflight_max_action_tokens,
    )

    t0 = time.time()
    stats = run_precompute(files, cfg, t0)
    dt = max(1e-6, time.time() - t0)
    r = stats.total / dt
    parts = [
        f"Done. hands={stats.total} solved={stats.solved} cache_hits={stats.cached} "
        f"failed={stats.failed} skipped_preflight={stats.skipped_preflight}",
    ]
    if stats.skipped_resume:
        parts[0] += f" skipped_resume={stats.skipped_resume}"
    parts[0] += f" elapsed_s={dt:.1f} rate={r:.2f}/s cache_dir={cache_dir}"
    print(parts[0])
    if ledger_path is not None:
        print(f"failure_ledger={ledger_path}")
    if stats.last_err:
        print("last_error:")
        for line in stats.last_err.rstrip().splitlines()[-12:]:
            print(f"  {line}")


if __name__ == "__main__":
    main()
