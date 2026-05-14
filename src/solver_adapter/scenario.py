from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from solver_adapter.errors import InvalidScenarioError
from solver_adapter.line_sizes import tokenize_flop_line
from solver_adapter.positions import hero_villain_seats_from_compact, ip_seat_heads_up
from solver_adapter.range_files import load_ip_oop_ranges

_EFF_STACK_BUCKETS_BB: tuple[int, ...] = (20, 40, 50, 60, 80, 100)


def _eff_stack_bb_from_hand(hand: Mapping[str, Any]) -> float:
    s = hand.get("s")
    if s == "all-in" or (isinstance(s, str) and str(s).strip().lower() == "all-in"):
        return 1.0
    return float(s)


def normalize_pot_bb(pot_bb: float) -> float:
    """Round pot (bb) to the nearest 0.5 bb for cache/script reuse."""
    return round(float(pot_bb) * 2.0) / 2.0


def normalize_eff_stack_bb(eff_stack_bb: float, *, raw_s: object) -> float:
    """
    Snap effective stack (bb) to the nearest bucket in ``_EFF_STACK_BUCKETS_BB``.
    Ties choose the smaller bucket. Skips the canonical all-in sentinel.
    """
    if isinstance(raw_s, str) and str(raw_s).strip().lower() in ("all-in", "allin"):
        return float(eff_stack_bb)
    if float(eff_stack_bb) <= 1.01:
        return float(eff_stack_bb)
    s = float(eff_stack_bb)
    best = _EFF_STACK_BUCKETS_BB[0]
    best_d = abs(s - best)
    for b in _EFF_STACK_BUCKETS_BB[1:]:
        d = abs(s - float(b))
        if d < best_d or (d == best_d and b < best):
            best = b
            best_d = d
    return float(best)


@dataclass
class Scenario:
    hand_id: str
    board_compact: str
    board_solver: str
    pot_bb: float
    eff_stack_bb: float
    pos: str
    hero_seat: str
    villain_seat: str
    hero_ip: bool
    ip_seat: str
    oop_seat: str
    hero_hh: str
    flop_line_raw: str | None
    flop_line_tokens: list[str] = field(default_factory=list)
    turn_line_raw: str | None = None
    turn_line_tokens: list[str] = field(default_factory=list)
    river_line_raw: str | None = None
    river_line_tokens: list[str] = field(default_factory=list)
    range_oop: str = ""
    range_ip: str = ""


def build_scenario_from_compact(
    hand: Mapping[str, Any],
    *,
    ranges_root: Path | str,
) -> Scenario:
    hid = str(hand.get("id") or "").strip() or "unknown"
    fl = hand.get("fl") or {}
    if not isinstance(fl, Mapping):
        raise InvalidScenarioError("hand.fl must be an object")
    bd = str(fl.get("bd") or "").strip()
    if len(bd) not in (6, 8, 10) or len(bd) % 2 != 0:
        raise InvalidScenarioError(f"expected 6, 8, or 10-char board, got {bd!r}")
    board_solver = ",".join([bd[i : i + 2] for i in range(0, len(bd), 2)])

    raw_s = hand.get("s")
    eff_raw = _eff_stack_bb_from_hand(hand)
    pot_raw = float(fl.get("p"))
    pot_bb = normalize_pot_bb(pot_raw)
    eff_stack_bb = normalize_eff_stack_bb(eff_raw, raw_s=raw_s)
    if eff_stack_bb <= 0:
        raise InvalidScenarioError("effective stack s must be > 0")
    if pot_bb <= 0:
        raise InvalidScenarioError("pot fl.p must be > 0")

    pos = str(hand.get("pos") or "").strip()
    hero_seat, villain_seat = hero_villain_seats_from_compact(hand)
    ip_seat = ip_seat_heads_up(hero_seat, villain_seat)
    oop_seat = villain_seat if ip_seat == hero_seat else hero_seat
    hero_ip = hero_seat == ip_seat

    ln = fl.get("ln")
    ln_s = str(ln).strip() if ln is not None else ""
    tokens = tokenize_flop_line(ln_s if ln_s else None)

    t_ln = fl.get("tln")
    t_ln_s = str(t_ln).strip() if t_ln is not None else ""
    turn_toks = tokenize_flop_line(t_ln_s if t_ln_s else None) if len(bd) >= 8 else []

    r_ln = fl.get("rln")
    r_ln_s = str(r_ln).strip() if r_ln is not None else ""
    river_toks = tokenize_flop_line(r_ln_s if r_ln_s else None) if len(bd) >= 10 else []

    rr = Path(ranges_root)
    roop, rip = load_ip_oop_ranges(ranges_root=rr, pos=pos, ip_seat=ip_seat, oop_seat=oop_seat)

    hh = str(hand.get("hh") or "").strip()
    if len(hh) != 4:
        raise InvalidScenarioError(f"expected 4-char hero hole cards, got {hh!r}")

    return Scenario(
        hand_id=hid,
        board_compact=bd,
        board_solver=board_solver,
        pot_bb=pot_bb,
        eff_stack_bb=eff_stack_bb,
        pos=pos,
        hero_seat=hero_seat,
        villain_seat=villain_seat,
        hero_ip=hero_ip,
        ip_seat=ip_seat,
        oop_seat=oop_seat,
        hero_hh=hh,
        flop_line_raw=ln_s or None,
        flop_line_tokens=tokens,
        turn_line_raw=((t_ln_s or None) if len(bd) >= 8 else None),
        turn_line_tokens=turn_toks,
        river_line_raw=((r_ln_s or None) if len(bd) >= 10 else None),
        river_line_tokens=river_toks,
        range_oop=roop,
        range_ip=rip,
    )
