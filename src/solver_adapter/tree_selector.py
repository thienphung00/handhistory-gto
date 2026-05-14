from __future__ import annotations

from dataclasses import dataclass

from solver_adapter.line_sizes import primary_flop_bet_pct
from solver_adapter.scenario import Scenario


@dataclass(frozen=True)
class TreeSpec:
    """
    Reusable HU flop template identifier + primary pot-% bet size used in script generation.
    """

    tree_id: str
    flop_bet_pct: int


def select_tree_spec(scenario: Scenario) -> TreeSpec:
    """
    Select a tree family for the scenario. Today: one primary flop bet bucket from the observed line.
    """
    pct = int(primary_flop_bet_pct(scenario.flop_line_tokens, default=33))
    return TreeSpec(tree_id=f"heads_up__flop_primary_{pct}pct", flop_bet_pct=pct)
