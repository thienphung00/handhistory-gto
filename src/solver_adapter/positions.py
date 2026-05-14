from __future__ import annotations

import re
from typing import Any, Mapping

_VS_SPLIT = re.compile(r"vs", flags=re.IGNORECASE)


def parse_pos(pos: str) -> tuple[str, str]:
    """
    Parse compact spot label into (left_seat, right_seat) as written around ``vs``.

    Legacy compact files used ``HeroVsVillain`` order. Newer files may use preflop
    action order (earlier actor left); use :func:`hero_villain_seats_from_compact` for
    solver-facing hero/villain resolution.
    """
    s = (pos or "").strip()
    if not s:
        raise ValueError("empty pos")
    parts = _VS_SPLIT.split(s, maxsplit=1)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise ValueError(f"pos must look like HeroVsVillain, got {pos!r}")
    return _norm_seat(parts[0]), _norm_seat(parts[1])


def hero_villain_seats_from_compact(hand: Mapping[str, Any]) -> tuple[str, str]:
    """
    Resolve hero and villain seat labels from a compact hand dict.

    When ``hero_pos`` / ``villain_pos`` (or legacy ``hero_seat`` / ``villain_seat``)
    are present, use them (``pos`` may list the earlier preflop actor first).
    Otherwise fall back to ``parse_pos(pos)`` (legacy).
    """
    hs = hand.get("hero_pos")
    vs = hand.get("villain_pos")
    if hs is None:
        hs = hand.get("hero_seat")
    if vs is None:
        vs = hand.get("villain_seat")
    if hs is not None and str(hs).strip() and vs is not None and str(vs).strip():
        return _norm_seat(str(hs)), _norm_seat(str(vs))
    return parse_pos(str(hand.get("pos") or "").strip())


def _norm_seat(seat: str) -> str:
    t = seat.strip().upper()
    if not t:
        raise ValueError("empty seat in pos")
    return t


# Later street position wins IP when no BB / BTN / SB-BB special case applies.
_POSTFLOP_IP_RANK: dict[str, int] = {
    "BTN": 70,
    "CO": 60,
    "HJ": 50,
    "LJ": 40,
    "UTG1": 35,
    "UTG": 30,
    "SB": 20,
    "BB": 10,
}


def ip_seat_heads_up(hero: str, villain: str) -> str:
    """
    Deterministic IP seat for HU postflop (solver-correctness oriented rules).

    Rules (v2 — ring-game convention):
    - BTN is always IP when involved.
    - SB vs BB: BB is IP (acts second postflop in a ring game), SB is OOP.
    - BB vs any other single opponent: BB is OOP, the other seat is IP.
    - Otherwise (no BB): higher postflop rank wins IP.
    """
    h, v = _norm_seat(hero), _norm_seat(villain)
    seats = {h, v}
    if "BTN" in seats:
        return "BTN"
    if seats == {"SB", "BB"}:
        return "BB"
    if "BB" in seats:
        return h if v == "BB" else v
    try:
        rh = _POSTFLOP_IP_RANK[h]
        rv = _POSTFLOP_IP_RANK[v]
    except KeyError as e:
        raise ValueError(f"unknown seat label for IP/OOP derivation: {e.args[0]!r}") from e
    if rh == rv:
        raise ValueError(f"ambiguous IP for seats {h} vs {v}")
    return h if rh > rv else v


def is_hero_ip(pos: str, *, hero_seat: str | None = None) -> bool:
    """
    Whether the hero is in position (IP) on the flop.

    If ``hero_seat`` is set, it must match one side of ``pos`` (use when ``pos`` uses
    preflop action order instead of hero-left).
    """
    left, right = parse_pos(pos)
    if hero_seat is None:
        hero, villain = left, right
    else:
        hs = _norm_seat(str(hero_seat))
        if hs == left:
            hero, villain = left, right
        elif hs == right:
            hero, villain = right, left
        else:
            raise ValueError(f"hero_seat {hero_seat!r} not found in pos {pos!r}")
    return hero == ip_seat_heads_up(hero, villain)
