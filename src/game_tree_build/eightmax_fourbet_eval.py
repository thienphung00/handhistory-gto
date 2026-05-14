"""
Decode ``8max_range_4bet`` folder paths and compute combo-weighted range %.

Combo counts match ``range_tree_validation.combos_for_hand`` (pairs 6, suited 4, offsuit 12).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from game_tree_build.range_tree_validation import combos_for_hand, parse_range_file

DECK_COMBOS = 1326.0
POS_ORDER = ("UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB", "BB")
POS_RANK: dict[str, int] = {p: i for i, p in enumerate(POS_ORDER)}
BLINDS = frozenset({"SB", "BB"})


def range_pct_of_full_deck(weights: Mapping[str, float]) -> float:
    mass = sum(combos_for_hand(str(h)) * float(w) for h, w in weights.items())
    return 100.0 * mass / DECK_COMBOS


def parse_range(path: Path) -> dict[str, float]:
    return parse_range_file(path)


def collect_terminal_call_dirs(root: Path) -> list[tuple[tuple[str, ...], Path]]:
    out: list[tuple[tuple[str, ...], Path]] = []
    if not root.is_dir():
        return out
    for p in root.rglob("Call"):
        if not p.is_dir():
            continue
        out.append((tuple(p.relative_to(root).parts), p))
    return out


@dataclass(frozen=True)
class ThreeBetPotSpot:
    opener: str
    open_size_bb: str
    threebettor: str
    threebet_size_bb: str


@dataclass(frozen=True)
class FourBetPotSpot:
    opener: str
    open_size_bb: str
    threebettor: str
    threebet_size_bb: str
    fourbet_size_bb: str


def decode_threebet_terminal(parts: tuple[str, ...]) -> ThreeBetPotSpot | None:
    """Terminal rel parts ``…/P1/s1/P2/s2/P1/Call`` (length 6)."""

    if len(parts) != 6 or parts[-1] != "Call":
        return None
    p1, s1, p2, s2, p1b = parts[:-1]
    if p1 != p1b:
        return None
    return ThreeBetPotSpot(p1, s1, p2, s2)


def decode_fourbet_terminal(parts: tuple[str, ...]) -> FourBetPotSpot | None:
    """Terminal rel parts ``…/P1/s1/P2/s2/P1/s3/P2/Call`` (length 8)."""

    if len(parts) != 8 or parts[-1] != "Call":
        return None
    p1, s1, p2, s2, p1b, s3, p2b = parts[:-1]
    if p1 != p1b or p2 != p2b:
        return None
    return FourBetPotSpot(p1, s1, p2, s2, s3)


def hand_list(weights: Mapping[str, float], top: int = 6) -> str:
    items = sorted(weights.items(), key=lambda kv: -kv[1])
    parts: list[str] = []
    for h, w in items[:top]:
        s = f"{h}:{w:.2f}".rstrip("0").rstrip(".")
        parts.append(s)
    extra = "" if len(items) <= top else f", +{len(items) - top} more"
    return ", ".join(parts) + extra


def fmt_row(label: str, pct: float, n_combos: float, sample: str = "") -> str:
    s = f"  {label:<55s}  {pct:6.2f}%   ({n_combos:6.2f} combos)"
    if sample:
        s += f"   top: {sample}"
    return s


def blind_threebet_spots(root: Path) -> list[tuple[ThreeBetPotSpot, Path]]:
    out: list[tuple[ThreeBetPotSpot, Path]] = []
    for parts, d in collect_terminal_call_dirs(root):
        c = decode_threebet_terminal(parts)
        if c is None or c.threebettor not in BLINDS:
            continue
        out.append((c, d))
    out.sort(key=lambda x: (x[0].threebettor, POS_RANK[x[0].opener]))
    return out


def nonblind_threebet_spots(root: Path) -> list[tuple[ThreeBetPotSpot, Path]]:
    out: list[tuple[ThreeBetPotSpot, Path]] = []
    for parts, d in collect_terminal_call_dirs(root):
        c = decode_threebet_terminal(parts)
        if c is None or c.threebettor in BLINDS:
            continue
        out.append((c, d))
    out.sort(key=lambda x: (POS_RANK[x[0].opener], POS_RANK[x[0].threebettor]))
    return out


def fourbet_lookup(root: Path) -> dict[tuple[str, str], Path]:
    m: dict[tuple[str, str], Path] = {}
    for parts, d in collect_terminal_call_dirs(root):
        c = decode_fourbet_terminal(parts)
        if c is None:
            continue
        m[(c.opener, c.threebettor)] = d
    return m


def nonblind_ip_threebet_oop_call_fourbet(
    root: Path, opener: str, threebettor: str
) -> tuple[float, float, float | None]:
    """
    Return (ip_3bet_pct, oop_call_pct, oop_4bet_pct_or_none) for ``opener`` open vs ``threebettor`` 3-bet
    using default export sizes (2.1bb / 7.5bb / 19.0bb).
    """

    d = root / opener / "2.1bb" / threebettor / "7.5bb" / opener / "Call"
    if not d.is_dir():
        return (0.0, 0.0, None)
    ip = range_pct_of_full_deck(parse_range_file(d / f"{threebettor}_range.txt"))
    oop_c = range_pct_of_full_deck(parse_range_file(d / f"{opener}_range.txt"))
    fbd = fourbet_lookup(root).get((opener, threebettor))
    if fbd is None:
        return (ip, oop_c, None)
    p4 = fbd / f"{opener}_range.txt"
    oop_4 = range_pct_of_full_deck(parse_range_file(p4)) if p4.is_file() else None
    return (ip, oop_c, oop_4)
