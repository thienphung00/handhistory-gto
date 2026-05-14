from __future__ import annotations

import re
from typing import Iterable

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


def flop_configured_pot_bet_pcts(tokens: Iterable[str], *, default: int = 33) -> list[int]:
    """
    Flop pot-% sizes for TexasSolver (`set_bet_sizes *,flop,bet,<pct>`).
    Matches `build_solver_script` (fixed abstraction; tokens ignored).
    """
    _ = tokens, default
    return [33, 50, 75]


def turn_configured_pot_bet_pcts(tokens: Iterable[str], *, default: int = 75) -> list[int]:
    _ = tokens, default
    return [50, 75, 100]


def river_configured_pot_bet_pcts(tokens: Iterable[str], *, default: int = 75) -> list[int]:
    _ = tokens, default
    return [50, 75, 100, 125]
