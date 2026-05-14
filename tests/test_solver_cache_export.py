from __future__ import annotations

import copy
import json
import math
import os
from pathlib import Path

import pytest

from solver_adapter.api import gto_summary_from_result
from solver_adapter.errors import InvalidSolverMatricesError
from solver_adapter.scenario import Scenario
from solver_adapter.solve_cache import (
    CACHE_SCHEMA_VERSION,
    CACHE_SCHEMA_VERSION_LEGACY,
    cache_read_result,
    cache_write_result,
)
from solver_adapter.solver_export_validate import (
    validate_solver_combo_matrices_for_cache,
    validate_solver_export_for_cache,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _toy_solver_node_7h5s() -> dict:
    """Minimal TexasSolver-shaped action node matching the documented schema."""
    return {
        "node_type": "action_node",
        "actions": ["CHECK", "BET 33.0"],
        "childrens": {"CHECK": {}, "BET 33.0": {}},
        "strategy": {
            "strategy": {
                "7h5s": [0.7948950114, 0.2051049886],
                "AhKd": [0.912, 0.088],
            },
            "evs": {
                "7h5s": [2.145, 2.101],
                "AhKd": [4.287, 4.103],
            },
        },
    }


def test_strategy_matrix_exported_shape_and_row_lengths() -> None:
    node = _toy_solver_node_7h5s()
    strat = node["strategy"]["strategy"]
    assert isinstance(strat, dict) and strat
    n_act = len(node["actions"])
    for combo, row in strat.items():
        assert isinstance(combo, str) and isinstance(row, list)
        assert len(row) == n_act


def test_ev_matrix_exported_shape_row_lengths_match_actions() -> None:
    node = _toy_solver_node_7h5s()
    evs = node["strategy"]["evs"]
    assert isinstance(evs, dict) and evs
    n_act = len(node["actions"])
    for combo, row in evs.items():
        assert isinstance(combo, str) and isinstance(row, list)
        assert len(row) == n_act


def test_strategy_and_ev_keys_match() -> None:
    node = _toy_solver_node_7h5s()
    strat = node["strategy"]["strategy"]
    evs = node["strategy"]["evs"]
    assert set(strat.keys()) == set(evs.keys())


def test_hero_hand_7h5s_rows_exist_and_align() -> None:
    node = _toy_solver_node_7h5s()
    hh = "7h5s"
    strat = node["strategy"]["strategy"]
    evs = node["strategy"]["evs"]
    assert hh in strat and hh in evs
    assert len(strat[hh]) == len(node["actions"])
    assert len(evs[hh]) == len(node["actions"])


def test_cache_round_trip_preserves_matrices_and_floats(tmp_path: Path) -> None:
    root = _toy_solver_node_7h5s()
    key = "abc" * 10
    cache_write_result(tmp_path, key, root)
    loaded = cache_read_result(tmp_path, key)
    assert loaded is not None
    assert loaded.get("cache_schema_version") == CACHE_SCHEMA_VERSION
    assert loaded["strategy"]["strategy"]["7h5s"] == pytest.approx(root["strategy"]["strategy"]["7h5s"])
    assert loaded["strategy"]["evs"]["7h5s"] == pytest.approx(root["strategy"]["evs"]["7h5s"])
    assert set(loaded["strategy"]["strategy"].keys()) == set(root["strategy"]["strategy"].keys())
    assert "cache_schema_version" in loaded


def test_cache_read_treats_legacy_missing_schema_as_stale(tmp_path: Path) -> None:
    key = "deadbeef" * 4
    path = tmp_path / f"{key}.json"
    path.write_text(json.dumps({"node_type": "action_node"}), encoding="utf-8")
    assert cache_read_result(tmp_path, key) is None


def test_validation_rejects_non_finite_values() -> None:
    bad = _toy_solver_node_7h5s()
    bad["strategy"]["evs"]["7h5s"][0] = float("nan")
    with pytest.raises(InvalidSolverMatricesError):
        validate_solver_combo_matrices_for_cache(bad)


def test_stock_style_export_classifies_as_schema_v1() -> None:
    flop_path = _repo_root() / "tests" / "fixtures" / "solver_traversal_flop.json"
    raw = json.loads(flop_path.read_text(encoding="utf-8"))
    assert validate_solver_export_for_cache(raw) == CACHE_SCHEMA_VERSION_LEGACY


def test_cache_read_accepts_explicit_schema_v1(tmp_path: Path) -> None:
    key = "k" * 64
    body = {"node_type": "action_node"}
    cache_write_result(tmp_path, key, body, schema_version=CACHE_SCHEMA_VERSION_LEGACY)
    got = cache_read_result(tmp_path, key)
    assert got is not None
    assert got["cache_schema_version"] == CACHE_SCHEMA_VERSION_LEGACY


def test_validation_requires_evs_when_strategy_matrix_present() -> None:
    node = _toy_solver_node_7h5s()
    del node["strategy"]["evs"]
    with pytest.raises(InvalidSolverMatricesError):
        validate_solver_combo_matrices_for_cache(node)


def test_misnested_evs_under_strategy_strategy_is_hoisted_to_v2() -> None:
    """Some forks mistakenly nest ``strategy.strategy.evs`` next to combo keys."""
    toy = copy.deepcopy(_toy_solver_node_7h5s())
    nested = copy.deepcopy(toy["strategy"]["evs"])
    del toy["strategy"]["evs"]
    toy["strategy"]["strategy"]["evs"] = nested

    assert validate_solver_export_for_cache(toy) == CACHE_SCHEMA_VERSION
    assert isinstance(toy["strategy"].get("evs"), dict) and toy["strategy"]["evs"]
    assert "evs" not in toy["strategy"]["strategy"]


def test_partial_evs_export_classifies_as_schema_v1() -> None:
    """When only some nodes carry ``strategy.evs``, accept as legacy schema (strategy matrices checked)."""
    flop_path = _repo_root() / "tests" / "fixtures" / "solver_traversal_flop.json"
    raw = json.loads(flop_path.read_text(encoding="utf-8"))
    raw = copy.deepcopy(raw)
    ch = raw["childrens"]["CHECK"]["childrens"]["BET 33.0"]
    assert isinstance(ch.get("strategy"), dict)
    ch["strategy"]["evs"] = {"9c9h": [1.101, 1.089]}

    assert validate_solver_export_for_cache(raw) == CACHE_SCHEMA_VERSION_LEGACY


def _inject_placeholder_evs(root: dict) -> dict:
    """Deep copy and add strategy.evs for every non-empty strategy.strategy block."""

    def walk(n: object) -> None:
        if not isinstance(n, dict):
            return
        stw = n.get("strategy")
        if isinstance(stw, dict):
            mat = stw.get("strategy")
            if isinstance(mat, dict) and mat:
                actions = n.get("actions")
                assert isinstance(actions, list) and actions
                n_act = len(actions)
                evs: dict[str, list[float]] = {}
                for combo, row in mat.items():
                    assert isinstance(row, list) and len(row) == n_act
                    evs[str(combo)] = [2.145 - 0.044 * j for j in range(n_act)]
                stw["evs"] = evs
        ch = n.get("childrens")
        if isinstance(ch, dict):
            for c in ch.values():
                walk(c)
        dc = n.get("dealcards")
        if isinstance(dc, dict):
            for c in dc.values():
                walk(c)

    out = copy.deepcopy(root)
    walk(out)
    return out


def test_gto_summary_decision_points_populate_ev_metrics() -> None:
    flop_path = _repo_root() / "tests" / "fixtures" / "solver_traversal_flop.json"
    raw = json.loads(flop_path.read_text(encoding="utf-8"))
    root = _inject_placeholder_evs(raw)
    validate_solver_combo_matrices_for_cache(root)

    sc = Scenario(
        hand_id="t_ev",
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
        hero_hh="9c9h",
        flop_line_raw=None,
        flop_line_tokens=["X", "B33", "C"],
        turn_line_raw=None,
        turn_line_tokens=[],
        river_line_raw=None,
        river_line_tokens=[],
        range_oop="",
        range_ip="",
    )
    summary = gto_summary_from_result(
        root,
        sc,
        compact_hand=None,
        iterations=50,
        accuracy=0.5,
        threads=2,
        isomorphism=1,
        flop_bet_pct_used=33,
        cache_hit=None,
        cache_key=None,
    )
    assert summary["decision_points"]
    for dp in summary["decision_points"]:
        for rec in dp["recommendation"]:
            assert rec.get("ev") is not None
            assert math.isfinite(float(rec["ev"]))
        assert dp["best_action"] is not None
        assert dp["best_action_ev"] is not None
        assert dp["hero_action_ev"] is not None
        assert dp["ev_loss"] is not None


@pytest.mark.slow
@pytest.mark.skipif(
    os.environ.get("RUN_SOLVER_MATRIX_INTEGRATION", "") != "1",
    reason="Set RUN_SOLVER_MATRIX_INTEGRATION=1 and TEXASSOLVER_BIN to run a live TexasSolver export check",
)
@pytest.mark.skipif(not os.environ.get("TEXASSOLVER_BIN", "").strip(), reason="TEXASSOLVER_BIN not set")
def test_live_solve_compact_hand_populates_combo_evs(tmp_path: Path) -> None:
    """
    Requires a TexasSolver binary rebuilt with the PCfrSolver export patch (combo EVs embedded in ``strategy``).

    Run: ``RUN_SOLVER_MATRIX_INTEGRATION=1 TEXASSOLVER_BIN=/path/to/console_solver pytest -m slow ...``
    """
    from solver_adapter.api import solve_compact_hand

    rr = _repo_root() / "data" / "ranges" / "8max_range"
    hand = {
        "id": "matrix_probe",
        "s": 33,
        "pos": "UTGvsBB",
        "pf": "R2_C",
        "fl": {"bd": "4sAcQc", "p": 5, "ln": ""},
        "hh": "9c9h",
    }
    cache_dir = tmp_path / "cache"
    solve_compact_hand(hand, ranges_root=rr, cache_dir=cache_dir, iterations=3, accuracy=50.0, threads=1)
    key = next(cache_dir.glob("*.json"))
    loaded = json.loads(key.read_text(encoding="utf-8"))
    ver = loaded.get("cache_schema_version")
    assert ver in (CACHE_SCHEMA_VERSION_LEGACY, CACHE_SCHEMA_VERSION)
    validate_solver_export_for_cache(loaded)
    if ver == CACHE_SCHEMA_VERSION:
        validate_solver_combo_matrices_for_cache(loaded)
