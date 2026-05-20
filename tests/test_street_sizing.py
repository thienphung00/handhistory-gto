from __future__ import annotations

from pathlib import Path
from solver_adapter.line_sizes import (
    flop_configured_pot_bet_pcts,
    tokenize_flop_line,
)
from solver_adapter.scenario import build_scenario_from_compact
from solver_adapter.script import build_solver_script
from solver_adapter.street_sizing import (
    map_nearest_two_size,
    map_observed_to_solver_bet_pct,
    map_observed_to_solver_raise_pct,
    map_line_token_to_solver,
    map_line_tokens_to_solver,
    script_bet_pcts_for_street,
)


def test_map_nearest_two_size_midpoint_prefers_small() -> None:
    assert map_nearest_two_size(62, 50, 100) == 50
    assert map_nearest_two_size(75, 50, 100) == 50


def test_map_observed_to_solver_bet_pct_by_street() -> None:
    assert map_observed_to_solver_bet_pct(48, "flop") == 33
    assert map_observed_to_solver_bet_pct(48, "turn") == 50
    assert map_observed_to_solver_bet_pct(100, "turn") == 100
    assert map_observed_to_solver_bet_pct(125, "river") == 125


def test_map_observed_to_solver_raise_always_100() -> None:
    assert map_observed_to_solver_raise_pct(150) == 100
    assert map_line_token_to_solver("R103", "flop") == "R100"


def test_script_flop_played_line_subset() -> None:
    hand = {
        "id": "T1",
        "s": 40,
        "pos": "UTGvsBB",
        "pf": "R2_C",
        "fl": {"bd": "4sAcQc", "p": 5, "ln": "B48_C"},
        "hh": "9c9h",
    }
    rr = Path(__file__).resolve().parents[1] / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    script = build_solver_script(sc, output_json=Path("/tmp/out.json"))
    assert "set_bet_sizes oop,flop,bet,33" in script
    assert "set_bet_sizes oop,flop,bet,33,75" not in script


def test_script_flop_query_check_check_gets_both_sizes() -> None:
    hand = {
        "id": "T2",
        "s": 40,
        "pos": "UTGvsBB",
        "pf": "R2_C",
        "fl": {"bd": "4sAcQc", "p": 5, "ln": "X_X"},
        "hh": "9c9h",
    }
    rr = Path(__file__).resolve().parents[1] / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    script = build_solver_script(sc, output_json=Path("/tmp/out.json"))
    assert "set_bet_sizes oop,flop,bet,33,75" in script
    assert "set_bet_sizes oop,flop,raise,100" in script


def test_script_river_spot_check_check_lines_get_prior_street_bet_sizes() -> None:
    hand = {
        "id": "T4",
        "s": 80,
        "pos": "BTNvsSB",
        "pf": "R2.5_C",
        "fl": {
            "bd": "Qh7dTd8h3s",
            "p": 6,
            "ln": "X_X",
            "tln": "X_X",
            "rln": "B39_C",
        },
        "hh": "4h4s",
    }
    rr = Path(__file__).resolve().parents[1] / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    script = build_solver_script(sc, output_json=Path("/tmp/out.json"))
    assert "set_bet_sizes oop,flop,bet,33" in script
    assert "set_bet_sizes oop,turn,bet,50" in script
    assert "set_bet_sizes oop,river,bet,50" in script


def test_script_turn_played_b50_subset() -> None:
    hand = {
        "id": "T3",
        "s": 40,
        "pos": "UTGvsBB",
        "pf": "R2_C",
        "fl": {
            "bd": "AsKhQsJc",
            "p": 12,
            "ln": "X_X",
            "tln": "B50_F",
        },
        "hh": "TdTs",
    }
    rr = Path(__file__).resolve().parents[1] / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    script = build_solver_script(sc, output_json=Path("/tmp/out.json"))
    assert "set_bet_sizes oop,turn,bet,50" in script
    assert "set_bet_sizes oop,turn,bet,50,100" not in script


def test_flop_configured_from_observed_line() -> None:
    assert flop_configured_pot_bet_pcts(tokenize_flop_line("B48_C"), board_len=6) == [33]


def test_parser_emits_observed_pct_not_bucket_menu() -> None:
    from parser.gg import _postflop_pct_token

    assert _postflop_pct_token("B", 75, 150) == "B50"
    assert _postflop_pct_token("B", 72, 150) == "B48"
