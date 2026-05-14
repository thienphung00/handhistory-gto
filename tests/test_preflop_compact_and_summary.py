from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from parser.gg import filter_and_enrich, iter_hand_blocks, parse_hand_block, to_compact_hand
from solver_adapter.api import gto_summary_from_result
from solver_adapter.scenario import Scenario


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _fixture_strategy_path(name: str) -> Path:
    return _repo_root() / "tests" / "fixtures" / name


def _minimal_scenario() -> Scenario:
    return Scenario(
        hand_id="t1",
        board_compact="3h2d3s",
        board_solver="3h,2d,3s",
        pot_bb=5.0,
        eff_stack_bb=20.0,
        pos="SBvsBB",
        hero_seat="BB",
        villain_seat="SB",
        hero_ip=False,
        ip_seat="SB",
        oop_seat="BB",
        hero_hh="9c9s",
        flop_line_raw="X_B33_C",
        flop_line_tokens=["X", "B33", "C"],
        turn_line_raw=None,
        turn_line_tokens=[],
        river_line_raw=None,
        river_line_tokens=[],
        range_oop="",
        range_ip="",
    )


def test_tm5924103653_compact_pf_and_hero_preflop_all_in_from_fixture_file() -> None:
    txt = (_repo_root() / "tests" / "fixtures" / "tm5924103653.gg.txt").read_text(encoding="utf-8")
    blocks = list(iter_hand_blocks(StringIO(txt)))
    assert len(blocks) == 1
    raw = parse_hand_block(blocks[0])
    assert raw is not None
    enriched = filter_and_enrich(raw)
    assert enriched is not None
    compact = to_compact_hand(enriched)
    assert compact["pf"] == "R2_R4_R16_C"
    assert compact["hero_preflop_all_in"] is True
    assert compact["villain_preflop_all_in"] is False


def test_gto_summary_preflop_line_and_all_in_from_compact_hand() -> None:
    root = json.loads(_fixture_strategy_path("solver_traversal_flop.json").read_text(encoding="utf-8"))
    sc = _minimal_scenario()
    compact = {
        "id": "x",
        "pos": "SBvsBB",
        "hero_seat": "BB",
        "villain_seat": "SB",
        "pf": "R2_R4_R16_C",
        "hero_preflop_all_in": True,
        "villain_preflop_all_in": False,
    }
    summary = gto_summary_from_result(
        root,
        sc,
        compact_hand=compact,
        iterations=1,
        accuracy=0.5,
        threads=1,
        isomorphism=1,
        flop_bet_pct_used=33,
        cache_hit=True,
        cache_key="k",
    )
    assert summary["preflop_line"] == "R2_R4_R16_C"
    assert summary["hero_preflop_all_in"] is True
    assert summary["villain_preflop_all_in"] is False


def test_gto_summary_legacy_compact_missing_all_in_defaults_false_but_keeps_pf() -> None:
    root = json.loads(_fixture_strategy_path("solver_traversal_flop.json").read_text(encoding="utf-8"))
    sc = _minimal_scenario()
    compact = {
        "pos": "SBvsBB",
        "hero_seat": "BB",
        "villain_seat": "SB",
        "pf": "R2_C",
    }
    summary = gto_summary_from_result(
        root,
        sc,
        compact_hand=compact,
        iterations=1,
        accuracy=0.5,
        threads=1,
        isomorphism=1,
        flop_bet_pct_used=33,
        cache_hit=None,
        cache_key=None,
    )
    assert summary["preflop_line"] == "R2_C"
    assert summary["hero_preflop_all_in"] is False
    assert summary["villain_preflop_all_in"] is False


def test_compact_preflop_all_in_explicit_false_heads_up_raise_call() -> None:
    hh = """
Poker Hand #TM_AI0: Tournament #1, Test Hold'em No Limit - Level1(100/200(30)) - 2026/01/01 12:00:00
Table 'T' 2-max Seat #1 is the button
Seat 1: Vill (50000 in chips)
Seat 2: Hero (2920 in chips)
Vill: posts small blind 100
Hero: posts big blind 200
Vill: posts the ante 30
Hero: posts the ante 30
*** HOLE CARDS ***
Dealt to Hero [9s 9c]
Vill: raises 300 to 400
Hero: raises 700 to 1200
Vill: calls 800
*** FLOP *** [5s Qc 7h]
Hero: checks
Vill: checks
"""
    blocks = list(iter_hand_blocks(StringIO(hh)))
    raw = parse_hand_block(blocks[0])
    assert raw is not None
    enriched = filter_and_enrich(raw)
    assert enriched is not None
    compact = to_compact_hand(enriched)
    assert compact["hero_preflop_all_in"] is False
    assert compact["villain_preflop_all_in"] is False

