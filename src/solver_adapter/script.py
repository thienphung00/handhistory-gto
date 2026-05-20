from __future__ import annotations

from pathlib import Path

from solver_adapter.scenario import Scenario
from solver_adapter.street_sizing import (
    is_query_street_for_line,
    script_bet_pcts_for_street,
    script_raise_pcts_for_street,
)


def _format_solver_bb_quantity(x: float) -> str:
    """Deterministic string for set_pot / stacks (half-bb pots use one decimal)."""
    xf = float(x)
    if abs(xf - round(xf)) < 1e-9:
        return str(int(round(xf)))
    return f"{xf:.1f}".rstrip("0").rstrip(".")


def _bet_size_line(player: str, street: str, kind: str, pcts: list[int]) -> str | None:
    if not pcts:
        return None
    return f"set_bet_sizes {player},{street},{kind},{','.join(str(x) for x in pcts)}"


def solver_set_board_compact(board_compact: str) -> str:
    """
    Board string passed to TexasSolver ``set_board``.

    Only the flop is fixed at build time; later streets are ``dealcards`` branches.
    River solves need two chance nodes (turn card, then river card) in the export.
    """
    bd = str(board_compact).strip()
    if len(bd) not in (6, 8, 10):
        raise ValueError(f"expected 6, 8, or 10-char board, got {bd!r}")
    if len(bd) == 6:
        return bd
    return bd[:6]


def solver_set_board_solver(board_compact: str) -> str:
    flop = solver_set_board_compact(board_compact)
    return ",".join(flop[i : i + 2] for i in range(0, len(flop), 2))


def dump_rounds_for_board_len(board_len: int) -> int:
    """
    ``set_dump_rounds`` depth for TexasSolver ``dump_result``.

    ``set_dump_rounds`` depth for TexasSolver ``dump_result``: must include
    ``dealcards`` chance nodes through the last observed board card
    (turn board → 3, river board → 4).
    """
    if board_len <= 6:
        return 2
    if board_len <= 8:
        return 3
    return 4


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
    dump_rounds: int | None = None,
) -> str:
    """
    TexasSolver command script (see external_solver CommandLineTool.cpp).

    Postflop bet/raise sizes use the 2-size street abstraction: played streets get
    only mapped sizes present in the line; the query street gets both bet sizes plus
    raise 100.
    """
    _ = tree_spec, flop_bet_pct, turn_bet_pct, river_bet_pct

    bd_len = len(scenario.board_compact)
    dump_depth = (
        int(dump_rounds)
        if dump_rounds is not None
        else dump_rounds_for_board_len(bd_len)
    )

    flop_bet = script_bet_pcts_for_street(
        "flop",
        scenario.flop_line_tokens,
        is_query_street=is_query_street_for_line(
            "flop", scenario.flop_line_tokens, board_len=bd_len
        ),
        board_len=bd_len,
    )
    turn_bet = script_bet_pcts_for_street(
        "turn",
        scenario.turn_line_tokens,
        is_query_street=is_query_street_for_line(
            "turn", scenario.turn_line_tokens, board_len=bd_len
        ),
        board_len=bd_len,
    )
    river_bet = script_bet_pcts_for_street(
        "river",
        scenario.river_line_tokens,
        is_query_street=is_query_street_for_line(
            "river", scenario.river_line_tokens, board_len=bd_len
        ),
        board_len=bd_len,
    )

    flop_raise = script_raise_pcts_for_street(
        "flop",
        scenario.flop_line_tokens,
        is_query_street=is_query_street_for_line(
            "flop", scenario.flop_line_tokens, board_len=bd_len
        ),
    )
    turn_raise = script_raise_pcts_for_street(
        "turn",
        scenario.turn_line_tokens,
        is_query_street=is_query_street_for_line(
            "turn", scenario.turn_line_tokens, board_len=bd_len
        ),
    )
    river_raise = script_raise_pcts_for_street(
        "river",
        scenario.river_line_tokens,
        is_query_street=is_query_street_for_line(
            "river", scenario.river_line_tokens, board_len=bd_len
        ),
    )

    out = output_json.resolve()
    lines: list[str] = [
        f"set_pot {_format_solver_bb_quantity(scenario.pot_bb)}",
        f"set_effective_stack {_format_solver_bb_quantity(scenario.eff_stack_bb)}",
        f"set_board {solver_set_board_solver(scenario.board_compact)}",
        f"set_range_oop {scenario.range_oop}",
        f"set_range_ip {scenario.range_ip}",
    ]

    for player in ("oop", "ip"):
        for street, bets, raises in (
            ("flop", flop_bet, flop_raise),
            ("turn", turn_bet, turn_raise),
        ):
            if bl := _bet_size_line(player, street, "bet", bets):
                lines.append(bl)
            if rl := _bet_size_line(player, street, "raise", raises):
                lines.append(rl)
            if street == "flop":
                lines.append(f"set_bet_sizes {player},flop,allin")

    if rd := _bet_size_line("oop", "river", "donk", river_bet):
        lines.append(rd)
    for player in ("oop", "ip"):
        if bl := _bet_size_line(player, "river", "bet", river_bet):
            lines.append(bl)
        if river_raise:
            if rl := _bet_size_line(player, "river", "raise", river_raise):
                lines.append(rl)
        else:
            lines.append(f"set_bet_sizes {player},river,raise")
        lines.append(f"set_bet_sizes {player},river,allin")

    lines.extend(
        [
            "set_allin_threshold 1.0",
            "set_raise_limit 2",
            "build_tree",
            f"set_thread_num {threads}",
            f"set_accuracy {accuracy}",
            f"set_max_iteration {max_iteration}",
            f"set_print_interval {print_interval}",
            f"set_use_isomorphism {use_isomorphism}",
            "start_solve",
            f"set_dump_rounds {dump_depth}",
            f"dump_result {out}",
        ]
    )
    return "\n".join(lines) + "\n"
