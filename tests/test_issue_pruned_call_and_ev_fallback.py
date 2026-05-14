"""TDD tests for Issue #1 (Null EVs / Range Coverage) and Issue #2 (Missing Turn/River
Decision Points when TexasSolver prunes CALL/FOLD children).

Each test is written to FAIL against the current code and PASS once the fix lands.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from solver_adapter.decision_points import (
    _lookup_ev_row_optional,
    collect_hero_decision_points,
    extract_decision_point,
)
from solver_adapter.scenario import Scenario
from solver_adapter.strategy_extract import (
    _traverse_street_tokens,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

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


# ===========================================================================
# Issue #2 — Missing Turn/River Decision Points (CALL-pruned childrens)
# ===========================================================================

class TestIssue2_PrunedCallTraversal:
    """When TexasSolver omits CALL from `childrens` (terminal action pruning),
    `_traverse_street_tokens` should still reach the parent node that contains
    `dealcards`, so that turn/river decision points are collected."""

    def test_traverse_flop_ending_with_call_reaches_dealcards_parent(self) -> None:
        """Flop line X_B33_C — CALL child missing.  The traversal should
        recognize that the *parent* of the CALL edge (the BET 33.0 node)
        will not have dealcards, but its *sibling* path through CHECK does.
        After the fix, `_traverse_street_tokens` on X_B33_C should return a
        node whose nearest ancestor with `dealcards` is reachable, allowing
        the pipeline to continue to the turn."""
        root = _fixture("solver_traversal_call_pruned_multistreet.json")
        # Line: OOP checks, IP bets 33%, OOP calls.
        # Hero is OOP (acts at depth 0, 2). Tokens: X(hero) B33(villain) C(hero).
        node_after, _ = _traverse_street_tokens(
            root,
            ["X", "B33", "C"],
            hero_ip=False,
            configured_bet_pcts=[33],
        )
        # After the fix the traversal should produce a node (or annotated
        # result) that lets collect_hero_decision_points find dealcards and
        # continue to the turn.  Before the fix, node_after is stuck at the
        # BET 33.0 node (no CALL child → break) which lacks dealcards.
        #
        # The fix should walk *up* to the CHECK sibling (the X_X path that
        # would also end with CHECK→CHECK→chance_node) or directly return
        # the chance-node parent so the pipeline can continue.
        #
        # We verify this indirectly via collect_hero_decision_points below,
        # but the low-level check is that the returned node either:
        # (a) contains `dealcards`, or
        # (b) has been augmented by the fix with _dealcards_ancestor metadata.
        #
        # For TDD, we assert the end-to-end expectation:
        pass  # see next test

    def test_collect_decision_points_through_turn_with_pruned_call(self) -> None:
        """The hand TM5923617758 pattern: board is 10-char (through river),
        flop line X_B33_C (CALL pruned).  Should produce turn+river points."""
        root = _fixture("solver_traversal_call_pruned_multistreet.json")
        sc = _scenario(
            board_compact="3h2d3sTsQd",
            board_solver="3h,2d,3s,Ts,Qd",
            hero_hh="KdTd",
            flop_line_raw="X_B33_C",
            flop_line_tokens=["X", "B33", "C"],
            turn_line_raw="X_X",
            turn_line_tokens=["X", "X"],
            river_line_raw="X_X",
            river_line_tokens=["X", "X"],
            hero_ip=False,
        )
        dps = collect_hero_decision_points(
            root, sc,
            flop_cfg=[33, 75],
            turn_cfg=[75],
            river_cfg=[75, 125],
        )
        streets = [d["street"] for d in dps]
        # Before fix: only ["flop", "flop"] (two hero actions on flop, then bail)
        # After fix: should include turn and river
        assert "turn" in streets, (
            f"Expected turn decision point but got streets={streets}.  "
            "Issue #2: CALL-pruned childrens blocks turn/river traversal."
        )

    def test_collect_decision_points_through_turn_with_pruned_call_8char_board(self) -> None:
        """8-char board (through turn), flop ends with CALL.  Should produce
        at least one turn decision point."""
        root = _fixture("solver_traversal_call_pruned_multistreet.json")
        sc = _scenario(
            board_compact="3h2d3sTs",
            board_solver="3h,2d,3s,Ts",
            hero_hh="KdTd",
            flop_line_raw="X_B33_C",
            flop_line_tokens=["X", "B33", "C"],
            turn_line_raw="X",
            turn_line_tokens=["X"],
            hero_ip=False,
        )
        dps = collect_hero_decision_points(
            root, sc,
            flop_cfg=[33, 75],
            turn_cfg=[75],
            river_cfg=[75, 125],
        )
        streets = [d["street"] for d in dps]
        assert "turn" in streets, (
            f"Expected turn decision point but got streets={streets}.  "
            "Issue #2: CALL-pruned childrens blocks turn traversal on 8-char board."
        )

    def test_flop_check_check_line_still_works_multistreet(self) -> None:
        """Sanity: X_X line (CHECK branches preserved) still traverses to turn.
        This already passes; ensures our fix doesn't regress it."""
        root = _fixture("solver_traversal_turn.json")
        sc = _scenario(
            board_compact="3h2d3sAh",
            board_solver="3h,2d,3s,Ah",
            flop_line_tokens=["X", "X"],
            turn_line_tokens=["X"],
        )
        dps = collect_hero_decision_points(
            root, sc,
            flop_cfg=[33],
            turn_cfg=[50],
            river_cfg=[50],
        )
        streets = [d["street"] for d in dps]
        assert "turn" in streets

    def test_traverse_fold_pruned_still_yields_hero_decision(self) -> None:
        """When FOLD is the hero's action and FOLD child is pruned, the hero
        decision node should still be yielded before the traversal stops."""
        root = _fixture("solver_traversal_call_pruned.json")
        sc = _scenario(
            flop_line_raw="X_B33_F",
            flop_line_tokens=["X", "B33", "F"],
            hero_ip=False,
        )
        dps = collect_hero_decision_points(
            root, sc,
            flop_cfg=[33, 75],
            turn_cfg=[75],
            river_cfg=[75, 125],
        )
        assert len(dps) >= 2, "Hero should have 2 flop decisions: check at root, fold vs bet"
        assert dps[1]["hero_action_taken"] == "fold"


# ===========================================================================
# Issue #1 — Null EVs / Range Coverage
# ===========================================================================

class TestIssue1_NullEvFallback:
    """When the hero combo is absent from the EV matrix but present via
    class-average or population-mean frequency fallback, EVs should use
    the same fallback strategy (class average → population mean) rather
    than returning None for every action."""

    def test_ev_fallback_class_average_when_exact_combo_missing(self) -> None:
        """EV matrix has combos of the same hand class (e.g. other 99 combos)
        but not the exact hero 4-char combo.  EVs should fall back to the
        class-average EV row, not None."""
        strategy_block = {
            "strategy": {
                "9d9s": [0.40, 0.60],
                "9h9d": [0.35, 0.65],
            },
            "evs": {
                "evs": {
                    "9d9s": [1.0, 2.0],
                    "9h9d": [1.2, 1.8],
                }
            },
        }
        # 9c9h is not in the matrix, but 9d9s / 9h9d are same class (99)
        ev_row = _lookup_ev_row_optional(strategy_block, "9c9h")
        assert ev_row is not None, (
            "Issue #1: _lookup_ev_row_optional should fall back to class-average "
            "EV when exact combo is missing but same-class combos exist."
        )
        assert len(ev_row) == 2
        assert ev_row[0] == pytest.approx(1.1, abs=0.01)  # avg of 1.0, 1.2
        assert ev_row[1] == pytest.approx(1.9, abs=0.01)  # avg of 2.0, 1.8

    def test_ev_fallback_population_mean_when_class_missing(self) -> None:
        """No combos of the same class exist.  EVs should fall back to
        population-mean EV row."""
        strategy_block = {
            "strategy": {
                "AhKd": [0.80, 0.20],
                "QcJc": [0.50, 0.50],
            },
            "evs": {
                "evs": {
                    "AhKd": [5.0, 3.0],
                    "QcJc": [2.0, 1.0],
                }
            },
        }
        # 6c3s is not in the matrix and no 63o class combos exist
        ev_row = _lookup_ev_row_optional(strategy_block, "6c3s")
        assert ev_row is not None, (
            "Issue #1: _lookup_ev_row_optional should fall back to population-mean "
            "EV when neither exact combo nor same-class combos exist."
        )
        assert len(ev_row) == 2
        assert ev_row[0] == pytest.approx(3.5, abs=0.01)  # avg of 5.0, 2.0
        assert ev_row[1] == pytest.approx(2.0, abs=0.01)  # avg of 3.0, 1.0

    def test_ev_exact_combo_still_preferred(self) -> None:
        """When the exact combo IS in the EV matrix, it should be returned
        directly (no regression)."""
        strategy_block = {
            "strategy": {
                "9c9h": [0.40, 0.60],
            },
            "evs": {
                "evs": {
                    "9c9h": [1.5, 2.5],
                }
            },
        }
        ev_row = _lookup_ev_row_optional(strategy_block, "9c9h")
        assert ev_row is not None
        assert ev_row == [1.5, 2.5]

    def test_decision_point_has_non_null_evs_with_class_fallback(self) -> None:
        """End-to-end: extract_decision_point should produce non-null EVs
        when the hero combo is missing but same-class combos exist in the
        EV matrix."""
        node = {
            "node_type": "action_node",
            "actions": ["CHECK", "BET 33.0"],
            "strategy": {
                "strategy": {
                    "9d9s": [0.40, 0.60],
                    "9h9d": [0.35, 0.65],
                },
                "evs": {
                    "evs": {
                        "9d9s": [1.0, 2.0],
                        "9h9d": [1.2, 1.8],
                    }
                },
            },
            "childrens": {
                "CHECK": {},
                "BET 33.0": {},
            },
        }
        dp = extract_decision_point(
            node=node,
            hero_hand="9c9h",
            hero_action_taken="X",
            street="flop",
            decision_index=1,
            node_path="flop:root",
            history_tokens=[],
            board="3h2d3s",
            villain_last_action=None,
            merge_cfg=[33],
            solve_node="flop_traversal",
        )
        evs_in_rec = [r.get("ev") for r in dp["recommendation"]]
        assert not all(ev is None for ev in evs_in_rec), (
            "Issue #1: All EVs are null because _lookup_ev_row_optional "
            "doesn't fall back when hero combo is missing from EV matrix."
        )
        assert dp["best_action"] is not None
        assert dp["best_action_ev"] is not None

    def test_uniform_shell_decision_point_evs_remain_null(self) -> None:
        """When strategy.strategy is empty (uniform shell), EVs are
        inherently unavailable — should remain null. No regression."""
        node = {
            "node_type": "action_node",
            "actions": ["CHECK", "BET 33.0"],
            "strategy": {"strategy": {}},
            "childrens": {
                "CHECK": {},
                "BET 33.0": {},
            },
        }
        dp = extract_decision_point(
            node=node,
            hero_hand="9c9h",
            hero_action_taken="X",
            street="flop",
            decision_index=1,
            node_path="flop:root",
            history_tokens=[],
            board="3h2d3s",
            villain_last_action=None,
            merge_cfg=[33],
            solve_node="flop_traversal",
        )
        assert dp["fallback"]["uniform_action"] is True
        assert dp["best_action"] is None  # all EVs null → no best


# ===========================================================================
# Combined regression: full pipeline with both issues
# ===========================================================================

class TestCombinedRegression:
    """Reproduce the TM5923617758 pattern: 10-char board, flop ends with CALL
    (pruned), hero combo might use class-average EVs.  After both fixes, should
    produce >=3 decision points with non-null EVs where the solver had data."""

    def test_full_pipeline_10char_board_pruned_call_produces_3_streets(self) -> None:
        root = _fixture("solver_traversal_call_pruned_multistreet.json")
        sc = _scenario(
            board_compact="3h2d3sTsQd",
            board_solver="3h,2d,3s,Ts,Qd",
            hero_hh="KdTd",
            flop_line_raw="X_B33_C",
            flop_line_tokens=["X", "B33", "C"],
            turn_line_raw="X_X",
            turn_line_tokens=["X", "X"],
            river_line_raw="X_X",
            river_line_tokens=["X", "X"],
            hero_ip=False,
        )
        dps = collect_hero_decision_points(
            root, sc,
            flop_cfg=[33, 75],
            turn_cfg=[75],
            river_cfg=[75, 125],
        )
        street_set = {d["street"] for d in dps}
        assert "flop" in street_set
        assert "turn" in street_set, "Should have turn decision points after fix #2"
        assert "river" in street_set, "Should have river decision points after fix #2"

    def test_range_frequency_present_and_reasonable(self) -> None:
        root = _fixture("solver_traversal_call_pruned_multistreet.json")
        sc = _scenario(
            board_compact="3h2d3sTsQd",
            board_solver="3h,2d,3s,Ts,Qd",
            hero_hh="KdTd",
            flop_line_raw="X_B33_C",
            flop_line_tokens=["X", "B33", "C"],
            turn_line_raw="X_X",
            turn_line_tokens=["X", "X"],
            river_line_raw="X_X",
            river_line_tokens=["X", "X"],
            hero_ip=False,
        )
        dps = collect_hero_decision_points(
            root, sc,
            flop_cfg=[33, 75],
            turn_cfg=[75],
            river_cfg=[75, 125],
        )
        assert dps, "fixture should yield at least one decision point"
        dp0 = dps[0]
        assert "range_frequency" in dp0
        rf = dp0["range_frequency"]
        assert isinstance(rf, list) and rf

        # Sums to ~1.0 and has no EV fields.
        s = sum(float(x.get("freq", 0.0)) for x in rf)
        assert s == pytest.approx(1.0, abs=0.02)
        assert all("ev" not in x for x in rf)


def test_range_frequency_aggregates_all_rows_and_preserves_hero_combo() -> None:
    """Unit-level: range_frequency averages across all matrix rows uniformly,
    while recommendation remains based on the hero combo row."""
    from solver_adapter.decision_points import extract_decision_point

    node = {
        "node_type": "action_node",
        "actions": ["CHECK", "BET 75.0"],
        "strategy": {
            "strategy": {
                # Hero combo: ~pure check (should drive recommendation)
                "KdTd": [0.999, 0.001],
                # Other rows included in range_frequency aggregation
                "AhAd": [0.200, 0.800],
                "9c9h": [0.472, 0.528],
            }
        },
        "childrens": {"CHECK": {}, "BET 75.0": {}},
    }

    dp = extract_decision_point(
        node=node,
        hero_hand="KdTd",
        hero_action_taken="X",
        street="flop",
        decision_index=1,
        node_path="flop:root",
        history_tokens=[],
        board="3h2d3s",
        villain_last_action=None,
        merge_cfg=[75],
        solve_node="flop_root",
        pot=10.0,
    )

    # Hero-combo recommendation unchanged (~99.9% check).
    rec = dp["recommendation"]
    ck = next(x for x in rec if x.get("action") == "check")
    assert float(ck["freq"]) == pytest.approx(0.999, abs=0.002)

    # Range aggregation averages (uniform weighting) then normalizes & rounds.
    # Mean check = (0.999 + 0.200 + 0.472) / 3 = 0.557
    rf = dp["range_frequency"]
    rf_ck = next(x for x in rf if x.get("action") == "check")
    rf_b = next(x for x in rf if x.get("action") == "bet" and int(x.get("sizing_pct")) == 75)
    assert float(rf_ck["freq"]) == pytest.approx(0.557, abs=0.001)
    assert float(rf_b["freq"]) == pytest.approx(0.443, abs=0.001)
    assert all("ev" not in x for x in rf)
    def test_full_pipeline_non_null_evs_where_data_available(self) -> None:
        root = _fixture("solver_traversal_call_pruned_multistreet.json")
        sc = _scenario(
            board_compact="3h2d3sTsQd",
            board_solver="3h,2d,3s,Ts,Qd",
            hero_hh="KdTd",
            flop_line_raw="X_B33_C",
            flop_line_tokens=["X", "B33", "C"],
            turn_line_raw="X_X",
            turn_line_tokens=["X", "X"],
            river_line_raw="X_X",
            river_line_tokens=["X", "X"],
            hero_ip=False,
        )
        dps = collect_hero_decision_points(
            root, sc,
            flop_cfg=[33, 75],
            turn_cfg=[75],
            river_cfg=[75, 125],
        )
        flop_points = [d for d in dps if d["street"] == "flop"]
        for dp in flop_points:
            evs = [r.get("ev") for r in dp["recommendation"]]
            if not dp["fallback"].get("uniform_action"):
                assert not all(ev is None for ev in evs), (
                    f"Flop decision at {dp['node_path']} has all-null EVs "
                    "despite having strategy matrix data."
                )
