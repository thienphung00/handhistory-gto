from __future__ import annotations

from pathlib import Path

import pytest

from solver_adapter.errors import SpotPreflightSkippedError
from solver_adapter.preflight import assert_preflight_within_limits, preflight_metrics_dict
from solver_adapter.scenario import build_scenario_from_compact


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_preflight_metrics_counts_tokens() -> None:
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    hand = {
        "id": "T1",
        "hh": "9c9h",
        "s": 33,
        "pos": "UTGvsBB",
        "hero_seat": "UTG",
        "villain_seat": "BB",
        "pf": "R2_C",
        "pf-aggressor": "UTG",
        "fl": {
            "bd": "4sAcQcTd",
            "p": 5,
            "ln": "X_B33_F",
            "tln": "B50_C",
            "rln": "",
        },
    }
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    m = preflight_metrics_dict(sc)
    assert m["board_cards"] == 4
    assert m["flop_action_tokens"] == 3
    assert m["turn_action_tokens"] == 2
    assert m["river_action_tokens"] == 0
    assert m["total_action_tokens"] == 5


def test_assert_preflight_board_guard() -> None:
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    hand = {
        "id": "T2",
        "hh": "AcKc",
        "s": 8,
        "pos": "COvsBB",
        "hero_seat": "BB",
        "villain_seat": "CO",
        "pf": "R8_R20_C",
        "pf-aggressor": "BB",
        "fl": {"bd": "4d3d2sJcQs", "p": 36, "ln": "", "tln": "", "rln": ""},
    }
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    assert_preflight_within_limits(
        sc,
        max_board_cards=None,
        max_eff_stack_bb=None,
        max_total_action_tokens=None,
    )
    with pytest.raises(SpotPreflightSkippedError) as ei:
        assert_preflight_within_limits(
            sc,
            max_board_cards=4,
            max_eff_stack_bb=None,
            max_total_action_tokens=None,
        )
    assert ei.value.reason == "board_cards"

