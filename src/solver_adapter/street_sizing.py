from __future__ import annotations

import re
from typing import Iterable

StreetName = str  # "flop" | "turn" | "river"

SOLVER_RAISE_PCT = 100

_STREET_BET_SMALL_BIG: dict[StreetName, tuple[int, int]] = {
    "flop": (33, 75),
    "turn": (50, 100),
    "river": (50, 125),
}

_LINE_B = re.compile(r"^B(\d+)$", re.IGNORECASE)
_LINE_R = re.compile(r"^R(\d+)$", re.IGNORECASE)


def street_bet_small_big(street: StreetName) -> tuple[int, int]:
    try:
        return _STREET_BET_SMALL_BIG[street]
    except KeyError as e:
        raise ValueError(f"unknown street {street!r}") from e


def map_nearest_two_size(value: float | int, small: int, big: int) -> int:
    """Map *value* to *small* or *big*; exact midpoint prefers *small*."""
    v = float(value)
    d_small = abs(v - small)
    d_big = abs(v - big)
    if d_small < d_big or (d_small == d_big):
        return small
    return big


def map_observed_to_solver_bet_pct(observed: int, street: StreetName) -> int:
    small, big = street_bet_small_big(street)
    return map_nearest_two_size(observed, small, big)


def map_observed_to_solver_raise_pct(observed: int) -> int:  # noqa: ARG001
    """Solver raise sizing is fixed at 100% pot regardless of street or observation."""
    return SOLVER_RAISE_PCT


def map_line_token_to_solver(token: str, street: StreetName) -> str:
    t = str(token).strip()
    m = _LINE_B.match(t)
    if m:
        pct = map_observed_to_solver_bet_pct(int(m.group(1)), street)
        return f"B{pct}"
    m2 = _LINE_R.match(t)
    if m2:
        pct = map_observed_to_solver_raise_pct(int(m2.group(1)))
        return f"R{pct}"
    return t


def map_line_tokens_to_solver(tokens: Iterable[str], street: StreetName) -> list[str]:
    return [map_line_token_to_solver(t, street) for t in tokens]


def sized_action_fields(token: str, street: StreetName) -> dict[str, int | str | None]:
    """
    For B*/R* tokens: observed %, solver-mapped %, and hero label (e.g. ``bet_50``).
    """
    t = str(token).strip()
    m = _LINE_B.match(t)
    if m:
        obs = int(m.group(1))
        solver = map_observed_to_solver_bet_pct(obs, street)
        return {
            "observed_bet_pct": obs,
            "solver_bet_pct": solver,
            "hero_action_label": f"bet_{solver}",
        }
    m2 = _LINE_R.match(t)
    if m2:
        obs = int(m2.group(1))
        solver = map_observed_to_solver_raise_pct(obs)
        return {
            "observed_bet_pct": obs,
            "solver_bet_pct": solver,
            "hero_action_label": f"raise_{solver}",
        }
    return {
        "observed_bet_pct": None,
        "solver_bet_pct": None,
        "hero_action_label": None,
    }


def query_street_for_board_len(board_len: int) -> StreetName:
    if board_len <= 6:
        return "flop"
    if board_len <= 8:
        return "turn"
    return "river"


_TERMINAL_LINE_END = frozenset({"C", "CALL", "F", "FOLD"})


def is_query_street_for_line(street: StreetName, observed_tokens: list[str], *, board_len: int) -> bool:
    """
    True when the solver tree needs both bet sizes (+ raise) on *street*.

  - Streets before the solve board depth are never query (played replay only).
  - The solve street is query unless its line already ended (terminal C/F).
  - Empty flop line or check-check (``X_X``) on a 6-card flop board is flop query.
    """
    solve_street = query_street_for_board_len(board_len)
    street_order = {"flop": 0, "turn": 1, "river": 2}
    if street_order[street] < street_order[solve_street]:
        return False
    if street_order[street] > street_order[solve_street]:
        return False
    if not observed_tokens:
        return True
    if street == "flop" and board_len <= 6:
        up = [str(t).strip().upper() for t in observed_tokens]
        if up == ["X", "X"]:
            return True
    last = str(observed_tokens[-1]).strip().upper()
    if last in _TERMINAL_LINE_END:
        return False
    return True


def _sorted_unique(xs: Iterable[int]) -> list[int]:
    return sorted(set(xs))


def script_bet_pcts_for_street(
    street: StreetName,
    observed_tokens: Iterable[str],
    *,
    is_query_street: bool,
    board_len: int | None = None,
) -> list[int]:
    small, big = street_bet_small_big(street)
    if is_query_street:
        return [small, big]
    out: set[int] = set()
    for t in observed_tokens:
        m = _LINE_B.match(str(t).strip())
        if m:
            out.add(map_observed_to_solver_bet_pct(int(m.group(1)), street))
    sizes = _sorted_unique(out)
    if sizes:
        return sizes
    if board_len is None:
        return sizes
    solve_street = query_street_for_board_len(board_len)
    street_order = {"flop": 0, "turn": 1, "river": 2}
    if street_order[street] < street_order[solve_street]:
        return [small]
    return sizes


def script_raise_pcts_for_street(
    street: StreetName,
    observed_tokens: Iterable[str],
    *,
    is_query_street: bool,
) -> list[int]:
    toks = list(observed_tokens)
    if is_query_street:
        return [SOLVER_RAISE_PCT]
    if any(_LINE_R.match(str(t).strip()) for t in toks):
        return [SOLVER_RAISE_PCT]
    return []


def format_solver_line(tokens: Iterable[str]) -> str:
    return "_".join(tokens)


def nearest_configured_pct(n: int, configured: list[int]) -> int:
    """Nearest bucket; ties prefer the smaller configured size."""
    if not configured:
        raise ValueError("configured must be non-empty")
    best = configured[0]
    best_d = abs(n - best)
    for c in configured[1:]:
        d = abs(c - n)
        if d < best_d or (d == best_d and c < best):
            best = c
            best_d = d
    return best
