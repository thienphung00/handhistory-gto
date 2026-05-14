from __future__ import annotations

from pathlib import Path

from solver_adapter.scenario import Scenario


def _format_solver_bb_quantity(x: float) -> str:
    """Deterministic string for set_pot / stacks (half-bb pots use one decimal)."""
    xf = float(x)
    if abs(xf - round(xf)) < 1e-9:
        return str(int(round(xf)))
    return f"{xf:.1f}".rstrip("0").rstrip(".")


def build_solver_script(
    scenario: Scenario,
    *,
    output_json: Path,
    tree_spec: object | None = None,
    flop_bet_pct: int | None = None,
    turn_bet_pct: int | None = None,
    river_bet_pct: int | None = None,
    max_iteration: int = 200,
    accuracy: float = 0.5,
    threads: int = 8,
    use_isomorphism: int = 1,
    print_interval: int = 10,
    dump_rounds: int = 2,
) -> str:
    """
    TexasSolver command script (see external_solver CommandLineTool.cpp).

    dump_rounds must be >= 1 for stock TexasSolver builds: with max_depth 0 the
    exporter returns JSON null (see PCfrSolver::reConvertJson). Patched sources
    treat <= 0 as unlimited; use 2 to match upstream sample scripts.
    """
    _ = tree_spec, flop_bet_pct, turn_bet_pct, river_bet_pct

    # Sizing abstraction: include B50 on all streets, and B100 on turn/river.
    # Keep legacy sizes for backwards comparability with existing reports/tests.
    flop_bet = [33, 50, 75]
    turn_bet = [50, 75, 100]
    river_bet = [50, 75, 100, 125]
    flop_turn_raise = [75]

    out = output_json.resolve()
    lines = [
        f"set_pot {_format_solver_bb_quantity(scenario.pot_bb)}",
        f"set_effective_stack {_format_solver_bb_quantity(scenario.eff_stack_bb)}",
        f"set_board {scenario.board_solver}",
        f"set_range_oop {scenario.range_oop}",
        f"set_range_ip {scenario.range_ip}",
        f"set_bet_sizes oop,flop,bet,{','.join(str(x) for x in flop_bet)}",
        f"set_bet_sizes oop,flop,raise,{','.join(str(x) for x in flop_turn_raise)}",
        "set_bet_sizes oop,flop,allin",
        f"set_bet_sizes ip,flop,bet,{','.join(str(x) for x in flop_bet)}",
        f"set_bet_sizes ip,flop,raise,{','.join(str(x) for x in flop_turn_raise)}",
        "set_bet_sizes ip,flop,allin",
        f"set_bet_sizes oop,turn,bet,{','.join(str(x) for x in turn_bet)}",
        f"set_bet_sizes oop,turn,raise,{','.join(str(x) for x in flop_turn_raise)}",
        f"set_bet_sizes ip,turn,bet,{','.join(str(x) for x in turn_bet)}",
        f"set_bet_sizes ip,turn,raise,{','.join(str(x) for x in flop_turn_raise)}",
        f"set_bet_sizes oop,river,bet,{','.join(str(x) for x in river_bet)}",
        f"set_bet_sizes oop,river,donk,{','.join(str(x) for x in river_bet)}",
        "set_bet_sizes oop,river,raise",
        "set_bet_sizes oop,river,allin",
        f"set_bet_sizes ip,river,bet,{','.join(str(x) for x in river_bet)}",
        "set_bet_sizes ip,river,raise",
        "set_bet_sizes ip,river,allin",
        "set_allin_threshold 1.0",
        "set_raise_limit 2",
        "build_tree",
        f"set_thread_num {threads}",
        f"set_accuracy {accuracy}",
        f"set_max_iteration {max_iteration}",
        f"set_print_interval {print_interval}",
        f"set_use_isomorphism {use_isomorphism}",
        "start_solve",
        f"set_dump_rounds {int(dump_rounds)}",
        f"dump_result {out}",
    ]
    return "\n".join(lines) + "\n"
