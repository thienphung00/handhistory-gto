from __future__ import annotations

from pathlib import Path

from game_tree_build.gameplay_exporter import GameplayExportConfig, export_8max_range_from_gameplay


GG_8MAX_THREE_HANDS = """
Poker Hand #TM1: Tournament #1, Test Hold'em No Limit - Level1(50/100(10)) - 2026/01/01 12:00:00
Table 'T' 8-max Seat #1 is the button
Seat 1: P1 (10000 in chips)
Seat 2: P2 (10000 in chips)
Seat 3: P3 (10000 in chips)
Seat 4: UTGPlayer (10000 in chips)
Seat 5: P5 (10000 in chips)
Seat 6: P6 (10000 in chips)
Seat 7: P7 (10000 in chips)
Seat 8: Hero (10000 in chips)
P2: posts small blind 50
P3: posts big blind 100
Hero: posts the ante 10
UTGPlayer: posts the ante 10
P2: posts the ante 10
P3: posts the ante 10
*** HOLE CARDS ***
Dealt to Hero [Ah Kd]
UTGPlayer: raises 100 to 200
Hero: calls 200
P2: folds
P3: folds

Poker Hand #TM2: Tournament #1, Test Hold'em No Limit - Level1(50/100(10)) - 2026/01/01 12:00:01
Table 'T' 8-max Seat #1 is the button
Seat 1: P1 (10000 in chips)
Seat 2: P2 (10000 in chips)
Seat 3: P3 (10000 in chips)
Seat 4: UTGPlayer (10000 in chips)
Seat 5: P5 (10000 in chips)
Seat 6: P6 (10000 in chips)
Seat 7: P7 (10000 in chips)
Seat 8: Hero (10000 in chips)
P2: posts small blind 50
P3: posts big blind 100
Hero: posts the ante 10
UTGPlayer: posts the ante 10
P2: posts the ante 10
P3: posts the ante 10
*** HOLE CARDS ***
Dealt to Hero [As Ks]
UTGPlayer: raises 100 to 200
Hero: raises 550 to 750
UTGPlayer: folds

Poker Hand #TM3: Tournament #1, Test Hold'em No Limit - Level1(50/100(10)) - 2026/01/01 12:00:02
Table 'T' 8-max Seat #1 is the button
Seat 1: P1 (10000 in chips)
Seat 2: P2 (10000 in chips)
Seat 3: P3 (10000 in chips)
Seat 4: UTGPlayer (10000 in chips)
Seat 5: P5 (10000 in chips)
Seat 6: P6 (10000 in chips)
Seat 7: P7 (10000 in chips)
Seat 8: Hero (10000 in chips)
P2: posts small blind 50
P3: posts big blind 100
Hero: posts the ante 10
UTGPlayer: posts the ante 10
P2: posts the ante 10
P3: posts the ante 10
*** HOLE CARDS ***
Dealt to Hero [2c Qd]
UTGPlayer: raises 100 to 200
Hero: folds
"""


def test_exports_hero_actions_vs_open_into_8max_tree(tmp_path: Path) -> None:
    hh_dir = tmp_path / "handhistory"
    hh_dir.mkdir(parents=True, exist_ok=True)
    (hh_dir / "one.txt").write_text(GG_8MAX_THREE_HANDS, encoding="utf-8")

    out_dir = tmp_path / "out"
    export_8max_range_from_gameplay(cfg=GameplayExportConfig(handhistory_dir=hh_dir, out_dir=out_dir))

    # Hero is CO (seat 8 with button at seat 1 => CO) facing UTG open (seat 4 => UTG).
    # Open raise 2bb is aggregated into the 2.5bb bucket.
    call_leaf = out_dir / "UTG" / "2.5bb" / "CO" / "Call" / "CO_range.txt"
    raise_leaf = out_dir / "UTG" / "2.5bb" / "CO" / "Raise" / "CO_range.txt"
    fold_leaf = out_dir / "UTG" / "2.5bb" / "CO" / "Fold" / "CO_range.txt"

    assert call_leaf.is_file(), str(call_leaf)
    assert raise_leaf.is_file(), str(raise_leaf)
    assert fold_leaf.is_file(), str(fold_leaf)

    # Single observation per hand-class at this node => action prob is 1.0 for that class.
    assert "AKo:1" in call_leaf.read_text(encoding="utf-8")
    assert "AKs:1" in raise_leaf.read_text(encoding="utf-8")
    assert "Q2o:1" in fold_leaf.read_text(encoding="utf-8")

    # Each leaf must also contain an opener range file.
    opener_file = out_dir / "UTG" / "2.5bb" / "CO" / "Call" / "UTG_range.txt"
    assert opener_file.is_file(), str(opener_file)
    # Hero is not the opener in this test, so opener range is empty (we only parse Hero hands).
    assert opener_file.read_text(encoding="utf-8").strip() == ""

