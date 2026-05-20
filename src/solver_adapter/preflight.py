from __future__ import annotations

from typing import Any

from solver_adapter.errors import SpotPreflightSkippedError
from solver_adapter.scenario import Scenario


def preflight_metrics_dict(scenario: Scenario) -> dict[str, Any]:
    """Cheap, JSON-serializable sizing stats for logging and guard rails."""
    n_board = len(scenario.board_compact) // 2
    ft = len(scenario.flop_line_tokens)
    tt = len(scenario.turn_line_tokens)
    rt = len(scenario.river_line_tokens)
    return {
        "hand_id": scenario.hand_id,
        "board_cards": n_board,
        "flop_action_tokens": ft,
        "turn_action_tokens": tt,
        "river_action_tokens": rt,
        "total_action_tokens": ft + tt + rt,
        "pot_bb": float(scenario.pot_bb),
        "eff_stack_bb": float(scenario.eff_stack_bb),
        "pos": scenario.pos,
    }


def assert_preflight_within_limits(
    scenario: Scenario,
    *,
    max_board_cards: int | None,
    max_eff_stack_bb: float | None,
    max_total_action_tokens: int | None,
) -> None:
    """
    Raise SpotPreflightSkippedError if the scenario exceeds optional caps.

    Caps are None-disabled. Comparisons are strict (>) for numeric thresholds
    so boundary values still run.
    """
    m = preflight_metrics_dict(scenario)
    if max_board_cards is not None and m["board_cards"] > max_board_cards:
        raise SpotPreflightSkippedError(
            f"board_cards {m['board_cards']} exceeds preflight_max_board_cards={max_board_cards}",
            metrics=m,
            reason="board_cards",
        )
    if max_eff_stack_bb is not None and m["eff_stack_bb"] > max_eff_stack_bb:
        raise SpotPreflightSkippedError(
            f"eff_stack_bb {m['eff_stack_bb']} exceeds preflight_max_eff_stack_bb={max_eff_stack_bb}",
            metrics=m,
            reason="eff_stack_bb",
        )
    if max_total_action_tokens is not None and m["total_action_tokens"] > max_total_action_tokens:
        raise SpotPreflightSkippedError(
            f"total_action_tokens {m['total_action_tokens']} exceeds "
            f"preflight_max_total_action_tokens={max_total_action_tokens}",
            metrics=m,
            reason="action_tokens",
        )
