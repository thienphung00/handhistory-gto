from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from game_tree_build.range_tree_validation import parse_range_file


@dataclass(frozen=True)
class Violation:
    file_path: str
    hand: str
    frequency: float
    reason: str


def validate_range_consistency(root_path: str) -> list[Violation]:
    """
    Validate BTN range consistency vs a UTG 2.1bb open.

    Rule (initial scope only):
      - Premium hands must not be pure-called (frequency == 1.0) by BTN vs UTG open.
      - Such pure-calls should be allocated to the 3-bet line (BTN -> 7.5bb).
    """
    root = Path(root_path)

    btn_call_path = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "Call" / "BTN_range.txt"
    btn_3bet_path = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "BTN_range.txt"

    call = parse_range_file(btn_call_path)
    threebet = parse_range_file(btn_3bet_path)

    premium: set[str] = {"AA", "KK", "QQ", "AKs", "AKo"}
    eps = 1e-9

    violations: list[Violation] = []
    for h in sorted(premium):
        cw = call.get(h, 0.0)
        if abs(cw - 1.0) <= eps:
            tw = threebet.get(h, 0.0)
            if tw <= eps:
                violations.append(
                    Violation(
                        file_path=str(btn_call_path),
                        hand=h,
                        frequency=cw,
                        reason="premium hand should not be pure-called vs UTG open",
                    )
                )
        elif cw <= eps:
            # If BTN never flats the hand at this node, it must show up somewhere in the 3-bet line
            # (given our current "premium set" modeling assumptions).
            tw = threebet.get(h, 0.0)
            if tw <= eps:
                violations.append(
                    Violation(
                        file_path=str(btn_3bet_path),
                        hand=h,
                        frequency=0.0,
                        reason="premium hand missing from 3-bet line vs UTG open",
                    )
                )
    return violations

