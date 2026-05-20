from __future__ import annotations

import re
from typing import Iterable

from solver_adapter.street_sizing import (
    format_solver_line,
    is_query_street_for_line,
    map_line_tokens_to_solver,
    script_bet_pcts_for_street,
)

_BET_PCT = re.compile(r"^B(\d+)$", flags=re.IGNORECASE)


def tokenize_flop_line(ln: str | None) -> list[str]:
    if not ln:
        return []
    return [p for p in str(ln).strip().split("_") if p]


def extract_pot_pct_bets(tokens: Iterable[str]) -> list[int]:
    out: list[int] = []
    for t in tokens:
        m = _BET_PCT.match(t.strip())
        if m:
            out.append(int(m.group(1)))
    return out


def primary_flop_bet_pct(tokens: Iterable[str], *, default: int = 33) -> int:
    pcts = extract_pot_pct_bets(tokens)
    if not pcts:
        return default
    return pcts[-1]


def _configured_for_street(
    street: str,
    observed_tokens: Iterable[str],
    *,
    board_len: int,
    default: int,
) -> list[int]:
    toks = list(observed_tokens)
    is_query = is_query_street_for_line(street, toks, board_len=board_len)
    pcts = script_bet_pcts_for_street(street, toks, is_query_street=is_query)
    if pcts:
        return pcts
    if is_query:
        from solver_adapter.street_sizing import street_bet_small_big

        small, big = street_bet_small_big(street)
        return [small, big]
    return [default]


def flop_configured_pot_bet_pcts(
    tokens: Iterable[str],
    *,
    default: int = 33,
    board_len: int = 6,
) -> list[int]:
    """Solver bet % subset for flop (script + merge), derived from observed line + query street."""
    return _configured_for_street("flop", tokens, board_len=board_len, default=default)


def turn_configured_pot_bet_pcts(
    tokens: Iterable[str],
    *,
    default: int = 75,
    board_len: int = 8,
) -> list[int]:
    return _configured_for_street("turn", tokens, board_len=board_len, default=default)


def river_configured_pot_bet_pcts(
    tokens: Iterable[str],
    *,
    default: int = 75,
    board_len: int = 10,
) -> list[int]:
    return _configured_for_street("river", tokens, board_len=board_len, default=default)


def solver_line_string(tokens: Iterable[str], street: str) -> str:
    return format_solver_line(map_line_tokens_to_solver(tokens, street))
