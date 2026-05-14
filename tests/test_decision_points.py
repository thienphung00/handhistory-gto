from __future__ import annotations

import json
from pathlib import Path

import pytest

from solver_adapter.api import gto_summary_from_result
from solver_adapter.decision_points import build_decision_summary, collect_hero_decision_points, extract_decision_point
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


def test_one_hero_decision_flop() -> None:
    root = _fixture("solver_traversal_flop.json")
    sc = _scenario(
        flop_line_raw="X_B33_C",
        flop_line_tokens=["X", "B33", "C"],
        hero_ip=False,
    )
    dps = collect_hero_decision_points(
        root, sc, flop_cfg=[33], turn_cfg=[75], river_cfg=[75, 125]
    )
    assert len(dps) == 2
    assert dps[0]["street"] == "flop" and dps[0]["hero_action_taken"] == "check"
    assert dps[0]["villain_last_action"] is None
    assert dps[1]["hero_action_taken"] == "call"
    assert dps[1]["villain_last_action"] == "bet_33"


def test_hero_decisions_flop_and_turn() -> None:
    root = _fixture("solver_traversal_turn.json")
    sc = _scenario(
        board_compact="3h2d3sAh",
        board_solver="3h,2d,3s,Ah",
        flop_line_tokens=["X", "X"],
        turn_line_tokens=["X"],
    )
    dps = collect_hero_decision_points(
        root, sc, flop_cfg=[33], turn_cfg=[50], river_cfg=[50]
    )
    assert len(dps) == 2
    streets = [d["street"] for d in dps]
    assert streets == ["flop", "turn"]


def test_two_hero_decisions_same_street() -> None:
    root = _fixture("solver_traversal_flop.json")
    sc = _scenario(
        flop_line_tokens=["X", "B33", "C"],
        hero_ip=False,
    )
    dps = collect_hero_decision_points(
        root, sc, flop_cfg=[33], turn_cfg=[75], river_cfg=[75, 125]
    )
    assert len(dps) == 2
    assert dps[0]["decision_index"] == 1 and dps[1]["decision_index"] == 2


def test_ev_loss_with_injected_evs() -> None:
    root = _fixture("solver_traversal_flop.json")
    ah = (
        root["childrens"]["CHECK"]["childrens"]["BET 33.0"]["strategy"]
    )
    ah["evs"] = {"9c9h": [0.0, 3.0]}
    sc = _scenario(flop_line_tokens=["X", "B33", "C"], hero_ip=False)
    dps = collect_hero_decision_points(
        root, sc, flop_cfg=[33], turn_cfg=[75], river_cfg=[75, 125]
    )
    facing = dps[1]
    assert facing["hero_action_taken"] == "call"
    assert facing["best_action"] == "call"
    assert facing["ev_loss"] == 0.0
    assert facing["best_action_ev"] == 3.0


def test_population_mean_fallback_on_decision_point() -> None:
    root = _fixture("solver_traversal_flop.json")
    sc = _scenario(flop_line_tokens=["X"], hero_ip=False, hero_hh="AhKd")
    dps = collect_hero_decision_points(
        root, sc, flop_cfg=[33], turn_cfg=[75], river_cfg=[75, 125]
    )
    assert len(dps) == 1
    assert dps[0]["fallback"]["hero_row"] in ("class_average", "population_mean")


def test_uniform_action_fallback_on_decision_point() -> None:
    root = json.loads(json.dumps(_fixture("solver_traversal_flop.json")))
    ah = root["childrens"]["CHECK"]["childrens"]["BET 33.0"]
    ah["strategy"] = {"strategy": {}}
    sc = _scenario(flop_line_tokens=["X", "B33", "C"], hero_ip=False)
    dps = collect_hero_decision_points(
        root, sc, flop_cfg=[33], turn_cfg=[75], river_cfg=[75, 125]
    )
    assert dps[1]["fallback"]["uniform_action"] is True


def test_no_postflop_line_no_decision_points() -> None:
    root = _fixture("solver_traversal_flop.json")
    sc = _scenario(flop_line_tokens=[], hero_ip=False)
    dps = collect_hero_decision_points(
        root, sc, flop_cfg=[33], turn_cfg=[75], river_cfg=[75, 125]
    )
    assert dps == []
    s = build_decision_summary(dps)
    assert s["num_decision_points"] == 0
    assert s["total_ev_loss"] == 0.0


def test_backward_compat_legacy_recommendation() -> None:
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
    assert "decision_points" in summary and "decision_summary" in summary
    assert summary["preflop_line"] is None
    assert summary["hero_preflop_all_in"] is False
    assert summary["villain_preflop_all_in"] is False


def test_decision_summary_totals() -> None:
    pts = [
        {"street": "flop", "ev_loss": 0.1},
        {"street": "turn", "ev_loss": 0.2},
    ]
    s = build_decision_summary(pts)
    assert s["num_decision_points"] == 2
    assert s["total_ev_loss"] == pytest.approx(0.3)
    assert s["largest_ev_loss"] == pytest.approx(0.2)
    assert s["largest_ev_loss_street"] == "turn"


def test_extract_decision_point_schema_keys() -> None:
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
    assert isinstance(dp["recommendation"], list)
    assert isinstance(dp["range_frequency"], list)
    assert any(x["action"] == "call" for x in dp["recommendation"])
