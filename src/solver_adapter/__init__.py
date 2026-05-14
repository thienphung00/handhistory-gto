from __future__ import annotations

from solver_adapter.api import gto_summary_from_result, solve_compact_hand_file
from solver_adapter.errors import (
    InvalidScenarioError,
    InvalidSolverMatricesError,
    UnsupportedRangeSpotError,
)
from solver_adapter.scenario import Scenario, build_scenario_from_compact
from solver_adapter.script import build_solver_script
from solver_adapter.solve_cache import (
    CACHE_SCHEMA_VERSION,
    CACHE_SCHEMA_VERSION_LEGACY,
    cache_read_result,
    cache_write_result,
    solve_script_cache_key,
)
from solver_adapter.strategy_extract import recommendation_at_flop_line, recommendation_at_solved_spot
from solver_adapter.tree_selector import TreeSpec, select_tree_spec

__all__ = [
    "CACHE_SCHEMA_VERSION",
    "CACHE_SCHEMA_VERSION_LEGACY",
    "InvalidScenarioError",
    "InvalidSolverMatricesError",
    "Scenario",
    "TreeSpec",
    "UnsupportedRangeSpotError",
    "build_scenario_from_compact",
    "build_solver_script",
    "cache_read_result",
    "cache_write_result",
    "gto_summary_from_result",
    "recommendation_at_flop_line",
    "recommendation_at_solved_spot",
    "select_tree_spec",
    "solve_compact_hand_file",
    "solve_script_cache_key",
]
