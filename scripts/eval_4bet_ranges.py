"""
Range evaluation summary for data/ranges/8max_range_4bet.

Path encoding:
    {P1}/{size1}/{P2}/Call/                              -> open + flat (no 3-bet)
    {P1}/{size1}/{P2}/{size2}/{P1}/Call/                 -> 3-bet pot, RFI calls 3-bet
    {P1}/{size1}/{P2}/{size2}/{P1}/{size3}/{P2}/Call/    -> 4-bet pot, 3-bettor calls 4-bet

Range files in each terminal "Call" directory:
    open-call node:     {P1}_range.txt = open range, {P2}_range.txt = flat call range
    3-bet pot node:     {P2}_range.txt = 3-bet raising range, {P1}_range.txt = OOP defense (call)
    4-bet pot node:     {P1}_range.txt = OOP 4-bet range, {P2}_range.txt = 3-bettor's call-vs-4bet
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from game_tree_build.eightmax_fourbet_eval import (
    BLINDS,
    POS_RANK,
    collect_terminal_call_dirs,
    decode_fourbet_terminal,
    decode_threebet_terminal,
    fmt_row,
    hand_list,
    parse_range,
    range_pct_of_full_deck,
)

ROOT = _REPO_ROOT / "data" / "ranges" / "8max_range_4bet"


def main() -> int:
    terms = collect_terminal_call_dirs(ROOT)

    threebet_pot: list[tuple[object, Path]] = []
    fourbet_pot: list[tuple[object, Path]] = []
    for parts, d in terms:
        c = decode_threebet_terminal(parts)
        if c is not None:
            threebet_pot.append((c, d))
            continue
        c4 = decode_fourbet_terminal(parts)
        if c4 is not None:
            fourbet_pot.append((c4, d))

    blind_3b = [(c, d) for c, d in threebet_pot if c.threebettor in BLINDS]
    blind_3b.sort(key=lambda cd: (cd[0].threebettor, POS_RANK[cd[0].opener]))

    nonblind = [(c, d) for c, d in threebet_pot if c.threebettor not in BLINDS]
    nonblind.sort(key=lambda cd: (POS_RANK[cd[0].opener], POS_RANK[cd[0].threebettor]))

    fourbet_lookup: dict[tuple[str, str], Path] = {}
    for c, d in fourbet_pot:
        fourbet_lookup[(c.opener, c.threebettor)] = d

    lines: list[str] = []
    lines.append("=" * 96)
    lines.append("Range evaluation: data/ranges/8max_range_4bet  (8-max, 4-bet tree)")
    lines.append("=" * 96)
    lines.append("")
    lines.append("Range % is computed as (sum of combos*weight)/1326. Pairs=6, suited=4, offsuit=12.")
    lines.append("")

    lines.append("=" * 96)
    lines.append("SECTION 1 — SB / BB 3-BET RAISING RANGES  (blind 3-bettor, always OOP)")
    lines.append("=" * 96)
    lines.append(f"  {'Spot':<55s}  {'Range%':>6s}   {'Combos':>14s}")
    lines.append("-" * 96)

    for c, d in blind_3b:
        p1, p2, s1, s2 = c.opener, c.threebettor, c.open_size_bb, c.threebet_size_bb
        path_3b = d / f"{p2}_range.txt"
        if not path_3b.is_file():
            continue
        w = parse_range(path_3b)
        pct = range_pct_of_full_deck(w)
        combos = pct / 100.0 * 1326.0
        label = f"{p2} 3-bets to {s2}  vs  {p1} open {s1}"
        lines.append(fmt_row(label, pct, combos, hand_list(w, top=5)))

    lines.append("")

    lines.append("=" * 96)
    lines.append("SECTION 2 — NON-BLIND 3-BET (IP raise)  +  OOP DEFENSE (call)  +  OOP 4-BET")
    lines.append("=" * 96)
    lines.append("  Format per spot:")
    lines.append("    [a] IP 3-bet     — 3-bettor's raising range")
    lines.append("    [b] OOP call     — RFI's calling range vs the 3-bet")
    lines.append("    [c] OOP 4-bet    — RFI's 4-bet range (if a 4-bet pot exists for this spot)")
    lines.append("")

    for c, d in nonblind:
        p1, p2, s1, s2 = c.opener, c.threebettor, c.open_size_bb, c.threebet_size_bb
        ip_3b = parse_range(d / f"{p2}_range.txt")
        oop_call = parse_range(d / f"{p1}_range.txt")

        pct_3b = range_pct_of_full_deck(ip_3b)
        pct_call = range_pct_of_full_deck(oop_call)

        header = f"{p1} open {s1}  ->  {p2} 3-bets to {s2}"
        lines.append("-" * 96)
        lines.append(header)
        lines.append(fmt_row(f"[a] {p2} (IP) 3-bet range", pct_3b, pct_3b / 100.0 * 1326.0, hand_list(ip_3b, top=6)))
        lines.append(fmt_row(f"[b] {p1} (OOP) call vs 3-bet", pct_call, pct_call / 100.0 * 1326.0, hand_list(oop_call, top=6)))

        d4 = fourbet_lookup.get((p1, p2))
        if d4 is not None:
            f4_path = d4 / f"{p1}_range.txt"
            if f4_path.is_file():
                w4 = parse_range(f4_path)
                pct4 = range_pct_of_full_deck(w4)
                size3 = d4.parent.parent.name
                lines.append(
                    fmt_row(
                        f"[c] {p1} (OOP) 4-bet to {size3}",
                        pct4,
                        pct4 / 100.0 * 1326.0,
                        hand_list(w4, top=6),
                    )
                )
            else:
                lines.append(f"  [c] {p1} (OOP) 4-bet: <range file missing>")
        else:
            lines.append(f"  [c] {p1} (OOP) 4-bet: <no 4-bet node for this spot>")

    lines.append("")

    lines.append("=" * 96)
    lines.append("AGGREGATE AVERAGES")
    lines.append("=" * 96)

    def avg(pcts: list[float]) -> float:
        return sum(pcts) / len(pcts) if pcts else 0.0

    bb_3b_pcts = [range_pct_of_full_deck(parse_range(d / "BB_range.txt")) for c, d in blind_3b if c.threebettor == "BB"]
    sb_3b_pcts = [range_pct_of_full_deck(parse_range(d / "SB_range.txt")) for c, d in blind_3b if c.threebettor == "SB"]
    ip_3b_pcts = [range_pct_of_full_deck(parse_range(d / f"{c.threebettor}_range.txt")) for c, d in nonblind]
    oop_call_pcts = [range_pct_of_full_deck(parse_range(d / f"{c.opener}_range.txt")) for c, d in nonblind]
    oop_4b_pcts: list[float] = []
    for c, d in nonblind:
        d4 = fourbet_lookup.get((c.opener, c.threebettor))
        if d4 is not None:
            f4 = d4 / f"{c.opener}_range.txt"
            if f4.is_file():
                oop_4b_pcts.append(range_pct_of_full_deck(parse_range(f4)))

    lines.append(
        f"  BB 3-bet raising  (n={len(bb_3b_pcts)}):  avg {avg(bb_3b_pcts):.2f}%   "
        f"min {min(bb_3b_pcts, default=0):.2f}%   max {max(bb_3b_pcts, default=0):.2f}%"
    )
    lines.append(
        f"  SB 3-bet raising  (n={len(sb_3b_pcts)}):  avg {avg(sb_3b_pcts):.2f}%   "
        f"min {min(sb_3b_pcts, default=0):.2f}%   max {max(sb_3b_pcts, default=0):.2f}%"
    )
    lines.append(
        f"  IP 3-bet raising  (n={len(ip_3b_pcts)}):  avg {avg(ip_3b_pcts):.2f}%   "
        f"min {min(ip_3b_pcts, default=0):.2f}%   max {max(ip_3b_pcts, default=0):.2f}%"
    )
    lines.append(
        f"  OOP call vs 3-bet (n={len(oop_call_pcts)}):  avg {avg(oop_call_pcts):.2f}%   "
        f"min {min(oop_call_pcts, default=0):.2f}%   max {max(oop_call_pcts, default=0):.2f}%"
    )
    lines.append(
        f"  OOP 4-bet         (n={len(oop_4b_pcts)}):  avg {avg(oop_4b_pcts):.2f}%   "
        f"min {min(oop_4b_pcts, default=0):.2f}%   max {max(oop_4b_pcts, default=0):.2f}%"
    )

    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
