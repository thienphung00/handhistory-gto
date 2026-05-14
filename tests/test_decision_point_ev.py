from __future__ import annotations

import json
from pathlib import Path

import pytest

from solver_adapter.api import gto_summary_from_result
from solver_adapter.decision_points import (
    build_decision_point,
    build_decision_summary,
    compute_decision_evs,
    extract_decision_point,
)
from solver_adapter.scenario import Scenario
from solver_adapter.strategy_extract import recommendation_at_solved_spot


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _fixture(name: str) -> dict:
    p = _repo_root() / "tests" / "fixtures" / name
    return json.loads(p.read_text(encoding="utf-8"))


def _scenario(**kwargs: object) -> Scenario:
    defaults: dict = {
        "hand_id": "t1",
        "board_compact": "3h2d3s",
        "board_solver": "3h,2d,3s",
        "pot_bb": 5.0,
        "eff_stack_bb": 20.0,
        "pos": "SBvsBB",
        "hero_seat": "BB",
        "villain_seat": "SB",
        "hero_ip": False,
        "ip_seat": "SB",
        "oop_seat": "BB",
        "hero_hh": "9c9h",
        "flop_line_raw": None,
        "flop_line_tokens": [],
        "turn_line_raw": None,
        "turn_line_tokens": [],
        "river_line_raw": None,
        "river_line_tokens": [],
        "range_oop": "",
        "range_ip": "",
    }
    defaults.update(kwargs)
    return Scenario(**defaults)  # type: ignore[arg-type]


def test_compute_evs_optimal_hero() -> None:
    actions = [
        {"action": "check", "freq": 0.8, "ev": 2.145},
        {"action": "bet", "sizing_pct": 33, "freq": 0.2, "ev": 2.101},
    ]
    out = compute_decision_evs(actions, "check")
    assert out["best_action"] == "check"
    assert out["best_action_ev"] == 2.145
    assert out["hero_action_ev"] == 2.145
    assert out["ev_loss"] == 0.0


def test_compute_evs_suboptimal_hero() -> None:
    actions = [
        {"action": "fold", "freq": 0.1, "ev": 0.0},
        {"action": "call", "freq": 0.7, "ev": 1.284},
        {"action": "raise", "sizing_pct": 100, "freq": 0.2, "ev": 1.190},
    ]
    out = compute_decision_evs(actions, "raise")
    assert out["best_action"] == "call"
    assert out["best_action_ev"] == 1.284
    assert out["hero_action_ev"] == 1.190
    assert out["ev_loss"] == 0.094


def test_compute_evs_all_missing_ev() -> None:
    actions = [
        {"action": "check", "freq": 0.5, "ev": None},
        {"action": "bet", "sizing_pct": 33, "freq": 0.5, "ev": None},
    ]
    out = compute_decision_evs(actions, "check")
    assert out["best_action"] is None
    assert out["best_action_ev"] is None
    assert out["hero_action_ev"] is None
    assert out["ev_loss"] is None


def test_compute_evs_partial_missing_ev_ignores_none_for_best() -> None:
    actions = [
        {"action": "fold", "freq": 0.1, "ev": None},
        {"action": "call", "freq": 0.7, "ev": 1.284},
        {"action": "raise", "sizing_pct": 100, "freq": 0.2, "ev": 1.190},
    ]
    out = compute_decision_evs(actions, "call")
    assert out["best_action"] == "call"
    assert out["best_action_ev"] == 1.284
    assert out["hero_action_ev"] == 1.284
    assert out["ev_loss"] == 0.0


def test_compute_evs_action_normalization_bet_raise() -> None:
    rec = [
        {"action": "bet", "sizing_pct": 33, "freq": 1.0, "ev": 2.0},
        {"action": "raise", "sizing_pct": 100, "freq": 1.0, "ev": 3.0},
    ]
    assert compute_decision_evs(rec, "bet_33")["hero_action_ev"] == 2.0
    assert compute_decision_evs(rec, "raise_100_000000")["hero_action_ev"] == 3.0


def test_schema_deduplication_build_decision_point() -> None:
    dp = build_decision_point(
        street="flop",
        decision_index=1,
        node_path="flop:root",
        history_tokens=[],
        board="7dKd8h",
        hero_action_taken="check",
        villain_last_action=None,
        recommendation=[{"action": "check", "freq": 1.0, "ev": 1.0}],
        range_frequency=[{"action": "check", "freq": 1.0}],
        fallback={"hero_row": None, "uniform_action": False},
        solve_node="flop_traversal",
        best_action="check",
        best_action_ev=1.0,
        hero_action_ev=1.0,
        ev_loss=0.0,
    )
    for banned in ("hero_position", "hero_hand", "pot_bb", "eff_stack_bb", "solve_metadata"):
        assert banned not in dp


def test_fallback_preservation() -> None:
    dp = build_decision_point(
        street="flop",
        decision_index=1,
        node_path="flop:root",
        history_tokens=[],
        board="7dKd8h",
        hero_action_taken="check",
        villain_last_action=None,
        recommendation=[],
        range_frequency=[],
        fallback={"hero_row": "population_mean", "uniform_action": False},
        solve_node="flop_traversal",
        best_action=None,
        best_action_ev=None,
        hero_action_ev=None,
        ev_loss=None,
    )
    assert dp["fallback"] == {"hero_row": "population_mean", "uniform_action": False}


def test_decision_summary_aggregation_three_streets() -> None:
    pts = [
        {"street": "flop", "ev_loss": 0.000},
        {"street": "turn", "ev_loss": 0.094},
        {"street": "river", "ev_loss": 0.317},
    ]
    s = build_decision_summary(pts)
    assert s["num_decision_points"] == 3
    assert s["total_ev_loss"] == 0.411
    assert s["largest_ev_loss"] == 0.317
    assert s["largest_ev_loss_street"] == "river"


def test_backward_compat_top_level_summary_keys() -> None:
    root = _fixture("solver_traversal_flop.json")
    sc = _scenario(flop_line_tokens=["X", "B33", "C"], hero_ip=False)
    rec = recommendation_at_solved_spot(
        root,
        hero_hh=sc.hero_hh,
        hero_ip=sc.hero_ip,
        board_compact=sc.board_compact,
        flop_line_tokens=sc.flop_line_tokens,
        turn_line_tokens=sc.turn_line_tokens,
        river_line_tokens=sc.river_line_tokens,
        configured_flop_bet_pcts=[33],
        configured_turn_bet_pcts=[75],
        configured_river_bet_pcts=[75, 125],
    )
    summary = gto_summary_from_result(
        root,
        sc,
        compact_hand=None,
        iterations=1,
        accuracy=0.5,
        threads=1,
        isomorphism=1,
        flop_bet_pct_used=33,
        cache_hit=True,
        cache_key="k",
    )
    for k in rec:
        assert summary["recommendation"][k] == pytest.approx(rec[k])
    assert set(summary["recommendation"]) == set(rec)
    assert "recommendation_hero_row_fallback" in summary
    assert "recommendation_uniform_action_fallback" in summary
    assert "range_frequency" in summary
    assert "decision_points" in summary and "decision_summary" in summary


def test_extract_decision_point_slim_schema_and_solve_node() -> None:
    root = _fixture("solver_traversal_flop.json")
    node = root["childrens"]["CHECK"]["childrens"]["BET 33.0"]
    node["strategy"]["evs"] = {"9c9h": [0.0, 2.5]}
    dp = extract_decision_point(
        node=node,
        hero_hand="9c9h",
        hero_action_taken="C",
        street="flop",
        decision_index=1,
        node_path="flop:X_B33",
        history_tokens=["X", "B33"],
        board="3h2d3s",
        villain_last_action="bet_33",
        merge_cfg=[33],
        solve_node="flop_traversal",
    )
    assert dp["solve_node"] == "flop_traversal"
    assert "solve_metadata" not in dp
    assert "fallback" in dp and "fallbacks" not in dp
    assert "hero_position" not in dp
    call_rec = next(x for x in dp["recommendation"] if x["action"] == "call")
    assert call_rec.get("ev") == pytest.approx(2.5)
