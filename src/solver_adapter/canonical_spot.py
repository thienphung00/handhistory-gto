from __future__ import annotations

from typing import Any, Mapping

from solver_adapter.positions import hero_villain_seats_from_compact, ip_seat_heads_up

_RANKS = "23456789TJQKA"


def stack_bb_bucket(eff_stack_bb: float) -> str:
    """Bucket effective stacks (bb) for cache keys; 68bb → 65_75bb."""
    s = float(eff_stack_bb)
    edges = [20, 35, 45, 55, 65, 75, 90, 110, 150, 200]
    lo = 0.0
    for hi in edges:
        if s <= hi:
            li, h = int(lo), int(hi)
            return f"{li}_{h}bb"
        lo = hi
    return f"{int(lo)}_plus_bb"


def spot_type_from_pf(pf: str) -> str:
    if not (pf and str(pf).strip()):
        return "UNKNOWN"
    parts = [p for p in str(pf).strip().split("_") if p]
    r_count = sum(1 for p in parts if p.startswith("R"))
    if parts and parts[0] == "L" and r_count == 0:
        return "LIMP"
    if r_count <= 0:
        return "UNKNOWN"
    if r_count == 1:
        return "SRP"
    if r_count == 2:
        return "3BP"
    if r_count == 3:
        return "4BP"
    return "5BP_PLUS"


def _position_category(pos_label: str) -> str:
    if pos_label in ("UTG", "UTG1", "UTG2", "LJ"):
        return "EP"
    if pos_label in ("HJ", "CO"):
        return "LP"
    if pos_label == "BTN":
        return "BTN"
    if pos_label in ("SB", "BB"):
        return "BLINDS"
    return "UNK"


def _rank_index(ch: str) -> int:
    return _RANKS.index(ch)


def board_texture_bucket(bd: str) -> str:
    """
    Coarse flop texture for abstraction / cache keys (not solver-isomorphism).
    """
    b = str(bd).strip()
    if len(b) != 6:
        return "UNKNOWN"
    r0, s0, r1, s1, r2, s2 = b[0], b[1], b[2], b[3], b[4], b[5]
    ranks = [r0, r1, r2]
    suits = {s0, s1, s2}
    if len(suits) == 1:
        return "MONOTONE"

    def pair_rank() -> str | None:
        if r0 == r1 or r0 == r2:
            return r0
        if r1 == r2:
            return r1
        return None

    pr = pair_rank()
    if pr is not None:
        idx = _rank_index(pr)
        tier = "LOW" if idx <= _rank_index("8") else "HIGH"
        if len(suits) == 3:
            return f"{tier}_PAIRED_RAINBOW"
        return f"{tier}_PAIRED_TWOTONE"

    idxs = sorted(_rank_index(r) for r in ranks)
    span = idxs[2] - idxs[0]
    broadways = sum(1 for r in ranks if _rank_index(r) >= _rank_index("T"))
    if "A" in ranks and span >= 5 and len(suits) == 3:
        return "A_HIGH_DRY"
    if span <= 3 and max(idxs) <= _rank_index("9"):
        return "LOW_CONNECTED"
    if broadways >= 2 and len(suits) >= 2:
        return "BROADWAY_WET"
    if len(suits) == 3:
        return "RAINBOW_DRY"
    return "TWO_TONE"


def flop_role(
    *,
    hero_seat: str,
    villain_seat: str,
    initiative: str | None,
    hero_ip: bool,
) -> str:
    if not initiative or initiative in ("UNK", "NONE"):
        return "UNKNOWN"
    ini = str(initiative).strip()
    if ini == hero_seat:
        return "IP_AGGRESSOR" if hero_ip else "OOP_AGGRESSOR"
    if ini == villain_seat:
        return "IP_CALLER" if hero_ip else "OOP_CALLER"
    return "UNKNOWN"


def pos_abstract(*, hero_seat: str, villain_seat: str, hero_ip: bool) -> str:
    oop = villain_seat if hero_ip else hero_seat
    ip = hero_seat if hero_ip else villain_seat
    return f"OOP_{_position_category(oop)}__IP_{_position_category(ip)}"


def canonical_spot_id(hand: Mapping[str, Any]) -> str:
    parts = spot_metadata(hand)
    return str(parts["canonical_spot_id"])


def solve_cache_key(hand: Mapping[str, Any]) -> str:
    """Key for equilibrium cache: abstraction without raw hand id or exact board."""
    meta = spot_metadata(hand)
    return str(meta["solve_cache_key"])


def spot_metadata(hand: Mapping[str, Any]) -> dict[str, Any]:
    hid = str(hand.get("id") or "").strip() or "unknown"
    hero_seat, villain_seat = hero_villain_seats_from_compact(hand)
    ip_seat = ip_seat_heads_up(hero_seat, villain_seat)
    hero_ip = hero_seat == ip_seat

    pf = str(hand.get("pf") or "")
    stype = spot_type_from_pf(pf)
    fl = hand.get("fl") or {}
    bd = str(fl.get("bd") or "") if isinstance(fl, Mapping) else ""
    texture = board_texture_bucket(bd[:6] if len(bd) >= 6 else bd)
    try:
        s_raw = hand.get("s")
        if s_raw == "all-in" or (isinstance(s_raw, str) and str(s_raw).strip().lower() == "all-in"):
            sbb = 1.0
        else:
            sbb = float(s_raw)
    except (TypeError, ValueError):
        sbb = 0.0
    stack_b = stack_bb_bucket(sbb)

    ini = hand.get("pf-aggressor")
    if ini is None:
        ini = hand.get("initiative")
    ini_s = str(ini).strip() if ini is not None else ""
    if not ini_s:
        ini_s = ""
    role = flop_role(
        hero_seat=hero_seat,
        villain_seat=villain_seat,
        initiative=ini_s or None,
        hero_ip=hero_ip,
    )
    pabs = pos_abstract(hero_seat=hero_seat, villain_seat=villain_seat, hero_ip=hero_ip)

    raw_pos = str(hand.get("pos") or "").strip()
    spot_id = "__".join(
        [
            raw_pos or "UNK_POS",
            stype,
            role,
            stack_b,
            texture,
        ]
    )
    cache_key = "__".join([pabs, stype, role, stack_b, texture])

    return {
        "hand_id": hid,
        "spot_type": stype,
        "pf-aggressor": ini_s or None,
        "hero_ip": hero_ip,
        "players": 2,
        "pos_abstract": pabs,
        "flop_role": role,
        "stack_bb_bucket": stack_b,
        "board_texture": texture,
        "canonical_spot_id": spot_id,
        "solve_cache_key": cache_key,
    }
