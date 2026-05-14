from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from parser.gg import _seat_to_pos_label, iter_hand_blocks, parse_hand_block

from .ranges import Range
from .sizing import fmt_bb


_POS_ORDER_8MAX = ["UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
_POS_SET_8MAX = set(_POS_ORDER_8MAX)

# Sizes seen in existing exports (8max_range_4bet) + common half-bb steps.
_PREFLOP_SIZE_BUCKETS_BB: list[float] = [
    1.0,
    2.1,
    2.5,
    3.0,
    3.5,
    4.0,
    6.0,
    7.5,
    8.0,
    10.5,
    12.5,
    16.0,
    19.0,
    23.0,
    31.5,
]


def _nearest_bucket(x: float, buckets: list[float]) -> float:
    return min(buckets, key=lambda b: (abs(b - x), b))


def _bucket_open_raise_size_bb(to_bb: float) -> float:
    """
    Special rule requested: aggregate all open-raises in [2bb, 3bb] into one bucket.
    """
    x = float(to_bb)
    if 2.0 <= x <= 3.0:
        return 2.5
    return _nearest_bucket(x, _PREFLOP_SIZE_BUCKETS_BB)


def _hand_to_class(hh_cards: list[str] | None) -> str | None:
    """
    Convert ["Jh","Jd"] -> "JJ", ["2c","Qd"] -> "Q2o".
    """
    if not hh_cards or len(hh_cards) != 2:
        return None
    c1, c2 = hh_cards[0], hh_cards[1]
    if len(c1) != 2 or len(c2) != 2:
        return None
    r1, s1 = c1[0], c1[1]
    r2, s2 = c2[0], c2[1]
    ranks = "23456789TJQKA"
    if r1 not in ranks or r2 not in ranks:
        return None
    if r1 == r2:
        return r1 + r2
    # canonical: higher rank first
    if ranks.index(r1) < ranks.index(r2):
        r1, r2 = r2, r1
        s1, s2 = s2, s1
    suited = s1 == s2
    return f"{r1}{r2}{'s' if suited else 'o'}"


def _hero_pos_label(hand: dict) -> str | None:
    hero = (hand.get("hero") or {}).get("player") or "Hero"
    max_players = int(hand.get("max_players") or 0) or 9
    button_seat = int(hand.get("button_seat") or 1)
    seat_by_player: dict[str, int] = {}
    for s in hand.get("seats", []) or []:
        seat_by_player[str(s.get("player"))] = int(s.get("seat"))
    hero_seat = seat_by_player.get(hero)
    if hero_seat is None:
        return None
    return _seat_to_pos_label(max_players, button_seat, hero_seat)


@dataclass(frozen=True)
class GameplayExportConfig:
    handhistory_dir: Path
    out_dir: Path


def export_8max_range_from_gameplay(*, cfg: GameplayExportConfig) -> None:
    """
    Export an empirical preflop range tree from gameplay handhistory files.

    Output layout mirrors the existing `8max_range_*` convention at *decision nodes*:

      <out_dir>/<OPENER>/<OPEN_TO_BB>/<ACTOR>/<ACTION>/<ACTOR>_range.txt
      <out_dir>/<OPENER>/<OPEN_TO_BB>/<3BETTOR>/<3BET_TO_BB>/<ACTOR>/<ACTION>/<ACTOR>_range.txt
      ... (extends by raise history depth)

    Only Hero decisions are exported (Call/Raise/Fold), aggregated into per-hand-class frequencies.
    """
    hh_dir = cfg.handhistory_dir
    out_dir = cfg.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # counts[(node_dir, hero_pos, action, hand_class)] = n
    counts: Counter[tuple[str, str, str, str]] = Counter()
    totals: Counter[tuple[str, str, str]] = Counter()  # (node_dir, hero_pos, hand_class) -> n decisions

    for txt in sorted(hh_dir.glob("*.txt")):
        lines = txt.read_text(encoding="utf-8", errors="replace").splitlines(True)
        for blk in iter_hand_blocks(lines):
            hand = parse_hand_block(blk)
            if hand is None:
                continue

            # Only build from 8-max tables (you asked "8max game tree").
            max_players = int(hand.get("max_players") or 0) or 9
            if max_players != 8:
                continue

            hero_pos = _hero_pos_label(hand)
            if hero_pos not in _POS_SET_8MAX:
                continue

            hh_class = _hand_to_class((hand.get("hero") or {}).get("cards"))
            if not hh_class:
                continue

            bb = int(hand.get("bb") or 0)
            if bb <= 0:
                continue

            # Track raise history as [(pos, size_bb_bucket), ...] in chronological order.
            raise_hist: list[tuple[str, float]] = []

            for a in hand.get("actions", []) or []:
                if a.get("street") != "preflop":
                    break
                t = a.get("type")
                if t not in ("call", "raise", "fold", "check"):
                    continue

                player = a.get("player")
                if not player:
                    continue

                # Need player -> pos for any raiser in history.
                # If we can't map, we can still export hero decisions when facing a mapped opener.
                seat_by_player: dict[str, int] = {str(s["player"]): int(s["seat"]) for s in hand.get("seats", []) or []}
                button_seat = int(hand.get("button_seat") or 1)
                pos = None
                if player in seat_by_player:
                    pos = _seat_to_pos_label(max_players, button_seat, seat_by_player[player])

                is_hero = player == "Hero"

                if is_hero:
                    # Decision node is defined by *current* raise history (before hero acts).
                    if not raise_hist:
                        # "First-in" nodes are currently skipped (no stable on-disk convention in existing datasets).
                        # We still allow limp/call paths that happen after a raise exists.
                        pass
                    else:
                        node_parts: list[str] = []
                        for rp, rsz in raise_hist:
                            node_parts.extend([rp, fmt_bb(rsz)])
                        node_parts.extend([hero_pos])
                        node_dir = "/".join(node_parts)

                        action = "Call" if t in ("call", "check") else ("Fold" if t == "fold" else "Raise")
                        counts[(node_dir, hero_pos, action, hh_class)] += 1
                        totals[(node_dir, hero_pos, hh_class)] += 1

                # Update raise history after processing the decision (so hero raise affects later nodes).
                if t == "raise":
                    if pos not in _POS_SET_8MAX:
                        continue
                    to_amt = float(a.get("to") or 0.0)
                    to_bb = (to_amt / float(bb)) if bb else 0.0
                    if not raise_hist:
                        bucket = _bucket_open_raise_size_bb(to_bb)
                    else:
                        bucket = _nearest_bucket(to_bb, _PREFLOP_SIZE_BUCKETS_BB)
                    raise_hist.append((pos, bucket))

    # Write files
    by_node: dict[tuple[str, str], dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for (node_dir, hero_pos, action, hand_class), n in counts.items():
        den = totals.get((node_dir, hero_pos, hand_class), 0)
        if den <= 0:
            continue
        w = float(n) / float(den)
        if w <= 0:
            continue
        by_node[(node_dir, hero_pos)][action][hand_class] = w

    for (node_dir, hero_pos), action_map in by_node.items():
        # node_dir ends with hero_pos; opener is the first element in the raise history.
        parts = node_dir.split("/")
        opener_pos = parts[0] if parts else "UNK"

        base = out_dir.joinpath(*parts)
        for action, weights in action_map.items():
            d = base / action
            d.mkdir(parents=True, exist_ok=True)

            hero_text = Range(weights=weights).to_compact_str()
            (d / f"{hero_pos}_range.txt").write_text(hero_text, encoding="utf-8")

            # Each subtree must contain 2 ranges: opener + hero caller.
            # We only parse Hero's hand range; if Hero is not the opener, opener range is left empty.
            opener_text = hero_text if opener_pos == hero_pos else ""
            (d / f"{opener_pos}_range.txt").write_text(opener_text, encoding="utf-8")


def export_8max_range_from_gameplay_compact_json(*, cfg: GameplayExportConfig, output_path: Path) -> None:
    """
    Convenience helper for experimenting/debugging: dump the aggregated export structure to JSON.
    """
    tmp_dir = cfg.out_dir
    export_8max_range_from_gameplay(cfg=cfg)
    out: dict[str, dict] = {}
    for p in sorted(tmp_dir.glob("**/*_range.txt")):
        rel = str(p.relative_to(tmp_dir)).replace("\\", "/")
        out[rel] = {"text": p.read_text(encoding="utf-8")}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

