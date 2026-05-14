from __future__ import annotations

from pathlib import Path

from game_tree_build.range_consistency import validate_range_consistency


def _write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_detects_premium_hand_pure_called_vs_utg_open(tmp_path: Path) -> None:
    """
    Behavior: Detect a premium hand incorrectly placed in BTN flat-call vs UTG open (2.1bb).

    Given:
      - BTN_call file contains `AA:1.0`
      - BTN_3bet file exists but does not contain AA

    Expect:
      - One violation:
          hand = AA
          reason = "premium hand should not be pure-called vs UTG open"
    """
    root = tmp_path / "ranges"
    btn_call = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "Call" / "BTN_range.txt"
    btn_3bet = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "BTN_range.txt"

    _write(btn_call, "AA:1.0\n")
    # Include other premium hands so the test isolates the AA pure-call violation.
    _write(btn_3bet, "KK:1.0 QQ:1.0 AKs:1.0 AKo:1.0\n")

    violations = validate_range_consistency(str(root))
    assert len(violations) == 1
    v = violations[0]
    assert v.hand == "AA"
    assert v.frequency == 1.0
    assert v.reason == "premium hand should not be pure-called vs UTG open"


def test_reports_missing_3bet_allocation_for_premium_hand(tmp_path: Path) -> None:
    """
    Behavior: Missing 3-bet allocation.

    Given:
      - Premium hand removed from BTN call range vs UTG open
      - And also missing from BTN 3-bet range

    Expect:
      - A violation is reported for that premium hand, pointing at the 3-bet file.
    """
    root = tmp_path / "ranges"
    btn_call = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "Call" / "BTN_range.txt"
    btn_3bet = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "BTN_range.txt"

    _write(btn_call, "AJs:1.0\n")  # AA intentionally missing; avoid other premium triggers
    _write(
        btn_3bet,
        "KQs:1.0 KK:1.0 QQ:1.0 AKs:1.0 AKo:1.0\n",  # AA intentionally missing
    )

    violations = validate_range_consistency(str(root))
    assert len(violations) == 1
    v = violations[0]
    assert v.file_path == str(btn_3bet)
    assert v.hand == "AA"
    assert v.frequency == 0.0
    assert v.reason == "premium hand missing from 3-bet line vs UTG open"


def test_allows_mixed_strategy_in_btn_call_vs_utg_open(tmp_path: Path) -> None:
    """
    Behavior: Allow mixed strategies.

    Given:
      - BTN call contains `AA:0.3`
      - BTN 3-bet omits AA (we are only forbidding *pure-calls*)

    Expect:
      - No violation for AA.
    """
    root = tmp_path / "ranges"
    btn_call = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "Call" / "BTN_range.txt"
    btn_3bet = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "BTN_range.txt"

    _write(btn_call, "AA:0.3 AJs:1.0\n")
    _write(btn_3bet, "KK:1.0 QQ:1.0 AKs:1.0 AKo:1.0\n")

    violations = validate_range_consistency(str(root))
    assert not [v for v in violations if v.hand == "AA"]


def test_valid_redistribution_of_premium_from_call_to_3bet(tmp_path: Path) -> None:
    """
    Behavior: Valid redistribution.

    Given:
      - `AA:1.0` removed from call
      - `AA:1.0` appears in 3-bet

    Expect:
      - No violation for AA.
    """
    root = tmp_path / "ranges"
    btn_call = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "Call" / "BTN_range.txt"
    btn_3bet = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "BTN_range.txt"

    _write(btn_call, "AJs:1.0\n")
    _write(btn_3bet, "AA:1.0 KK:1.0 QQ:1.0 AKs:1.0 AKo:1.0\n")

    violations = validate_range_consistency(str(root))
    assert not violations


def test_non_premium_hands_may_be_pure_called(tmp_path: Path) -> None:
    """
    Behavior: Non-premium hands can be in call at any frequency.
    """
    root = tmp_path / "ranges"
    btn_call = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "Call" / "BTN_range.txt"
    btn_3bet = root / "8max_range" / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "BTN_range.txt"

    _write(btn_call, "AJs:1.0 KQs:1.0\n")
    _write(btn_3bet, "AA:1.0 KK:1.0 QQ:1.0 AKs:1.0 AKo:1.0\n")

    violations = validate_range_consistency(str(root))
    assert not violations

