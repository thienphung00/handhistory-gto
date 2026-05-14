from __future__ import annotations

from pathlib import Path

from solver_adapter.errors import UnsupportedRangeSpotError
from solver_adapter.positions import parse_pos


def _norm_seat(seat: str) -> str:
    return seat.strip().upper()


_PREFLOP_ORDER_8MAX: list[str] = ["UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
_PREFLOP_RANK_8MAX: dict[str, int] = {p: i for i, p in enumerate(_PREFLOP_ORDER_8MAX)}


def range_call_directory(*, ranges_root: Path, pos: str) -> Path:
    """
    Resolve the 8max precomputed static range folder (shallow v1).

    Supported HU labels:
    - SBvsBB (or BBvsSB): SB/3.5bb/BB/Call
    - *vsBB (or BBvs*): {opener}/2.1bb/BB/Call (opener ≠ BB; SB opener uses 3.5bb)
    - *vsSB with no BB (e.g. UTGvsSB): {opener}/2.1bb/SB/Call (opener ≠ SB)
    """
    hero, villain = parse_pos(pos)
    h, v = _norm_seat(hero), _norm_seat(villain)
    if h not in _PREFLOP_RANK_8MAX or v not in _PREFLOP_RANK_8MAX:
        raise UnsupportedRangeSpotError(f"unknown seat labels for v1 static ranges: {h!r} vs {v!r}")

    # We only have "open → call" ranges in v1 static ranges. Approximate any HU spot
    # as: earlier position opened, later position called.
    opener, caller = (h, v) if _PREFLOP_RANK_8MAX[h] < _PREFLOP_RANK_8MAX[v] else (v, h)
    open_size = "3.5bb" if opener == "SB" else "2.1bb"
    d = ranges_root / opener / open_size / caller / "Call"
    if not d.is_dir():
        raise UnsupportedRangeSpotError(f"missing v1 static call directory for pos {pos!r}: {d}")
    return d


def load_seat_range_compact(*, ranges_root: Path, pos: str, seat: str) -> str:
    """
    Load one seat's range string (AA:1.0,...) from 8max_range call folders.
    """
    d = range_call_directory(ranges_root=ranges_root, pos=pos)
    seat_n = _norm_seat(seat)
    path = d / f"{seat_n}_range.txt"
    if not path.is_file():
        raise FileNotFoundError(f"missing range file: {path}")
    return path.read_text(encoding="utf-8").strip()


def load_ip_oop_ranges(*, ranges_root: Path, pos: str, ip_seat: str, oop_seat: str) -> tuple[str, str]:
    """
    Returns (range_oop, range_ip) as expected by TexasSolver set_range_oop / set_range_ip.
    """
    oop_s = load_seat_range_compact(ranges_root=ranges_root, pos=pos, seat=oop_seat)
    ip_s = load_seat_range_compact(ranges_root=ranges_root, pos=pos, seat=ip_seat)
    return oop_s, ip_s
