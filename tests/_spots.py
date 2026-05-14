from __future__ import annotations

from game_tree_build.builder import PREFLOP_ACT_ORDER_8MAX, Position


ALL_POSITIONS_8MAX: tuple[Position, ...] = tuple(PREFLOP_ACT_ORDER_8MAX)
ALL_OPENERS_8MAX: tuple[Position, ...] = tuple(p for p in ALL_POSITIONS_8MAX if p != "BB")
ALL_DEFENDERS_8MAX: tuple[Position, ...] = tuple(ALL_POSITIONS_8MAX)


def uncapped_open_spots_8max() -> list[tuple[Position, Position]]:
    """
    Spots where an opener makes a standard open, and a later position can defend (call / 3bet).

    This intentionally avoids hardcoding one-off pairs like "UTG vs BB" in individual tests.
    """
    out: list[tuple[Position, Position]] = []
    for i, opener in enumerate(PREFLOP_ACT_ORDER_8MAX):
        if opener == "BB":
            continue
        for defender in PREFLOP_ACT_ORDER_8MAX[i + 1 :]:
            out.append((opener, defender))
    return out

