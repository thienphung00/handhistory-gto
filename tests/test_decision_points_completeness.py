"""Multistreet decision extraction and dealcards depth validation."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from solver_adapter.api import gto_summary_from_result
from solver_adapter.decision_points import collect_hero_decision_points
from solver_adapter.scenario import Scenario
from solver_adapter.solver_export_validate import (
    assert_export_has_required_dealcards_depth,
    count_dealcards_nodes,
    export_has_required_dealcards_depth,
    required_dealcards_depth,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _fixture(name: str) -> dict:
    return json.loads((_repo_root() / "tests" / "fixtures" / name).read_text(encoding="utf-8"))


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


def test_collect_tm5958097298_shaped_multistreet() -> None:
    root = _fixture("solver_traversal_call_pruned_multistreet.json")
    sc = _scenario(
        board_compact="3h2d3sTsQd",
        board_solver="3h,2d,3s,Ts,Qd",
        hero_hh="KdTd",
        hero_ip=False,
        flop_line_tokens=["X", "X"],
        turn_line_tokens=["B42", "C"],
        river_line_tokens=["X", "B75", "F"],
    )
    dps = collect_hero_decision_points(
        root, sc, flop_cfg=[33], turn_cfg=[50], river_cfg=[50]
    )
    assert len(dps) == 4
    assert [d["street"] for d in dps] == ["flop", "turn", "river", "river"]
    assert dps[0]["hero_action_taken"] == "check"
    assert dps[1]["hero_action_taken"] == "bet_50"
    assert any(d["street"] == "river" and d["hero_action_taken"] == "fold" for d in dps)


def test_gto_summary_has_decision_points_without_completeness_flags() -> None:
    root = _fixture("solver_traversal_call_pruned_multistreet.json")
    sc = _scenario(
        board_compact="3h2d3sTsQd",
        board_solver="3h,2d,3s,Ts,Qd",
        hero_hh="KdTd",
        hero_ip=False,
        flop_line_tokens=["X", "X"],
        turn_line_tokens=["B42", "C"],
        river_line_tokens=["X", "B75", "F"],
    )
    summary = gto_summary_from_result(
        root,
        sc,
        iterations=50,
        accuracy=0.5,
        threads=2,
        isomorphism=1,
        flop_bet_pct_used=33,
    )
    assumptions = summary["assumptions"]
    assert "decision_points_complete" not in assumptions
    assert "decision_points_missing_streets" not in assumptions
    assert summary["decision_summary"]["num_decision_points"] == len(summary["decision_points"])


def test_required_dealcards_depth_for_board_lengths() -> None:
    assert required_dealcards_depth("3h2d3s") == 0
    assert required_dealcards_depth("3h2d3sTs") == 1
    assert required_dealcards_depth("3h2d3sTsQd") == 2
    with pytest.raises(ValueError, match="Unexpected board length"):
        required_dealcards_depth("3h2d")


def test_shallow_export_fails_depth_assertion() -> None:
    shallow = _fixture("solver_traversal_flop.json")
    board_flop = "3h2d3s"
    board_turn = "3h2d3sTs"
    board_river = "3h2d3sTsQd"
    assert count_dealcards_nodes(shallow) == 0
    assert export_has_required_dealcards_depth(shallow, board_flop) is True
    assert export_has_required_dealcards_depth(shallow, board_river) is False  # needs 2 dealcards
    assert export_has_required_dealcards_depth(shallow, board_turn) is False
    with pytest.raises(Exception):
        assert_export_has_required_dealcards_depth(shallow, board_turn)


def test_multistreet_fixture_has_required_dealcards_depth() -> None:
    root = _fixture("solver_traversal_call_pruned_multistreet.json")
    board = "3h2d3sTsQd"
    assert export_has_required_dealcards_depth(root, board) is True
    assert_export_has_required_dealcards_depth(root, board)


@pytest.mark.skipif(
    __import__("os").environ.get("RUN_MAY17_COMPLETENESS_GATE", "") != "1",
    reason="Set RUN_MAY17_COMPLETENESS_GATE=1 after re-solving may17 batch",
)
def test_may17_solved_json_multistreet_decision_points() -> None:
    """CI gate: multistreet hands include turn/river decision_points after re-solve."""
    import importlib.util

    solved_dir = _repo_root() / "data" / "may17_solved"
    if not solved_dir.is_dir():
        pytest.skip("may17_solved not present")

    script = _repo_root() / "scripts" / "validate_solved_completeness.py"
    spec = importlib.util.spec_from_file_location("validate_solved_completeness", script)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    incomplete = mod._scan(solved_dir)
    assert not incomplete, "incomplete decision_points:\n" + "\n".join(incomplete)
