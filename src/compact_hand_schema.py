"""
Shared compact-hand / GTO-summary field contracts.

Compact parsed hands (each object in ``handhistory_parsed`` ``hands[]``):

- ``pf`` (str): compact preflop line (underscore-separated tokens). This is the
  canonical source of truth for the string echoed as ``preflop_line`` in GTO summaries.
- ``hero_preflop_all_in`` (bool): True iff Hero took a recorded preflop *call*,
  *raise*, or *bet* whose GG hand-history line ends with `` and is all-in``.
- ``villain_preflop_all_in`` (bool): Same for the heads-up villain opponent.

Historical files may omit ``hero_preflop_all_in`` / ``villain_preflop_all_in``; consumers
must treat missing keys as False.

GTO summary JSON adds at the root level (alongside ``flop_line`` / ``hero_hand``):

- ``preflop_line`` (str | None): copy of compact ``pf`` when non-empty, otherwise None.
- ``hero_preflop_all_in``, ``villain_preflop_all_in`` (bool): echo from compact hand;
  False when omitted on input (explicit false in summaries for stable parsing).
"""

from __future__ import annotations

from typing import Any, Mapping

# Compact hand keys (parser output)
COMPACT_PF_KEY = "pf"
COMPACT_HERO_PREFLOP_ALL_IN_KEY = "hero_preflop_all_in"
COMPACT_VILLAIN_PREFLOP_ALL_IN_KEY = "villain_preflop_all_in"

# GTO summary keys
SUMMARY_PREFLOP_LINE_KEY = "preflop_line"
SUMMARY_HERO_PREFLOP_ALL_IN_KEY = "hero_preflop_all_in"
SUMMARY_VILLAIN_PREFLOP_ALL_IN_KEY = "villain_preflop_all_in"


def compact_preflop_line_value(compact_hand: Mapping[str, Any] | None) -> str | None:
    """Return ``pf`` for summaries, or None if absent or blank."""
    if compact_hand is None:
        return None
    pf = compact_hand.get(COMPACT_PF_KEY)
    if pf is None:
        return None
    s = str(pf).strip()
    return s if s else None


def normalized_preflop_all_in_flags(compact_hand: Mapping[str, Any] | None) -> tuple[bool, bool]:
    """(hero_preflop_all_in, villain_preflop_all_in); missing keys → False."""
    if compact_hand is None:
        return False, False
    return (
        bool(compact_hand.get(COMPACT_HERO_PREFLOP_ALL_IN_KEY, False)),
        bool(compact_hand.get(COMPACT_VILLAIN_PREFLOP_ALL_IN_KEY, False)),
    )
