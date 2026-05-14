from __future__ import annotations

import dataclasses
import datetime as dt
import json
import re
from typing import Any, Dict, Iterable, Iterator, List, Optional, Set, Tuple

from compact_hand_schema import (
    COMPACT_HERO_PREFLOP_ALL_IN_KEY,
    COMPACT_VILLAIN_PREFLOP_ALL_IN_KEY,
)

# Chip amounts in GG exports: commas, optional K suffix, decimals, scientific notation.
_CHIP_AMT = r"(?:[\d,]+(?:\.\d+)?[kK]?|[\d]+(?:\.\d+)?[eE][+-]?\d+)"

_HAND_START_RE = re.compile(r"^Poker Hand #(?P<hand_id>\S+):\s+(?P<rest>.*)$")
_TOURNAMENT_RE = re.compile(r"Tournament\s+#(?P<tournament_id>\d+),\s+(?P<tournament_name>.*)$")
_LEVEL_RE = re.compile(
    rf"Level(?P<level>\d+)\((?P<sb>{_CHIP_AMT})/(?P<bb>{_CHIP_AMT})\((?P<ante>{_CHIP_AMT})\)\)"
)
_DATE_RE = re.compile(r" - (?P<date>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})$")
_TABLE_RE = re.compile(r"^Table '(?P<table>[^']+)' (?P<max>\d+)-max Seat #(?P<button>\d+) is the button$")
_SEAT_RE = re.compile(rf"^Seat (?P<seat>\d+): (?P<player>.+?) \((?P<chips>{_CHIP_AMT}) in chips\)$")

_POST_ANTE_RE = re.compile(rf"^(?P<player>.+?): posts the ante (?P<amt>{_CHIP_AMT})$")
_POST_SB_RE = re.compile(rf"^(?P<player>.+?): posts small blind (?P<amt>{_CHIP_AMT})$")
_POST_BB_RE = re.compile(rf"^(?P<player>.+?): posts big blind (?P<amt>{_CHIP_AMT})$")

_FOLDS_RE = re.compile(r"^(?P<player>.+?): folds$")
_CHECKS_RE = re.compile(r"^(?P<player>.+?): checks$")
_CALLS_RE = re.compile(rf"^(?P<player>.+?): calls (?P<amt>{_CHIP_AMT})(?P<all_suffix> and is all-in)?$")
_BETS_RE = re.compile(
    rf"^(?P<player>.+?): bets (?P<amt>{_CHIP_AMT})(?P<all_suffix> and is all-in)?$"
)
_RAISES_RE = re.compile(
    rf"^(?P<player>.+?): raises (?P<raise_by>{_CHIP_AMT}) to (?P<to>{_CHIP_AMT})(?P<all_suffix> and is all-in)?$"
)
_SHOWS_RE = re.compile(r"^(?P<player>.+?): shows \[(?P<c1>[2-9TJQKA][shdc]) (?P<c2>[2-9TJQKA][shdc])\]")
_DEALT_HERO_RE = re.compile(r"^Dealt to Hero \[(?P<c1>[2-9TJQKA][shdc]) (?P<c2>[2-9TJQKA][shdc])\]$")
_UNCALLED_RE = re.compile(rf"^Uncalled bet \((?P<amt>{_CHIP_AMT})\) returned to (?P<player>.+)$")
_COLLECTED_RE = re.compile(rf"^(?P<player>.+?) collected (?P<amt>{_CHIP_AMT}) from pot$")

_FLOP_RE = re.compile(r"^\*\*\* FLOP \*\*\* \[(?P<b1>[2-9TJQKA][shdc]) (?P<b2>[2-9TJQKA][shdc]) (?P<b3>[2-9TJQKA][shdc])\]$")
_TURN_RE = re.compile(
    r"^\*\*\* TURN \*\*\* \[(?P<prev>.+?)\] \[(?P<card>[2-9TJQKA][shdc])\]$"
)
_RIVER_RE = re.compile(
    r"^\*\*\* RIVER \*\*\* \[(?P<prev>.+?)\] \[(?P<card>[2-9TJQKA][shdc])\]$"
)
_BOARD_SUMMARY_RE = re.compile(r"^Board \[(?P<board>.+?)\]$")
_TOTAL_POT_RE = re.compile(rf"^Total pot (?P<pot>{_CHIP_AMT}) \| Rake (?P<rake>{_CHIP_AMT}) \|.*$")


def _parse_chip_amount(s: str) -> int:
    """
    Parse a GG-style chip count or bet size into integer chips.

    Supports: comma thousands separators, optional ``K``/``k`` suffix (thousands),
    decimal fractions (including scientific ``1e3`` / ``1.2e4``).
    """
    t = (s or "").strip().replace(",", "")
    if not t:
        raise ValueError("empty chip amount")
    mult = 1
    if t[-1] in "kK":
        mult = 1000
        t = t[:-1].strip()
        if not t:
            raise ValueError("missing value before K suffix")
    val = float(t) * mult
    if val != val:  # NaN
        raise ValueError("invalid chip amount")
    return int(round(val))


def _round_half_away_from_zero(x: float) -> int:
    if x >= 0:
        return int(x + 0.5)
    return int(x - 0.5)


def _bb_int(chips: int, bb: int) -> int:
    if bb <= 0:
        return 0
    return _round_half_away_from_zero(chips / bb)


_HOLE_RANK_ORDER = "23456789TJQKA"


def _hole_rank_index(ch: str) -> int:
    return _HOLE_RANK_ORDER.index(ch)


def _sort_hole_cards_compact(hh: str) -> str:
    """Higher rank first; paired hands tie-break by suit letter."""
    s = (hh or "").strip()
    if len(s) != 4:
        return s
    c1, c2 = s[0:2], s[2:4]
    r1, su1, r2, su2 = c1[0], c1[1], c2[0], c2[1]
    try:
        i1 = _hole_rank_index(r1)
        i2 = _hole_rank_index(r2)
    except ValueError:
        return s
    if i1 != i2:
        return (c1 + c2) if i1 > i2 else (c2 + c1)
    return (c1 + c2) if su1 <= su2 else (c2 + c1)


def _bucket_nearest(value: float, buckets: List[float]) -> float:
    # Tie-break: prefer the smaller bucket (deterministic).
    best = buckets[0]
    best_d = abs(value - best)
    for b in buckets[1:]:
        d = abs(value - b)
        if d < best_d or (d == best_d and b < best):
            best = b
            best_d = d
    return best


def _fmt_bucket(x: float) -> str:
    if float(int(x)) == float(x):
        return str(int(x))
    # keep .5 etc
    s = str(x)
    # avoid scientific notation / excess precision
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


_PREFLOP_RAISE_BUCKETS_BB: List[float] = [2, 2.5, 3, 3.5, 4, 6, 8, 10, 12, 16, 20, 25]
_FLOP_SIZING_BUCKETS_PCT: List[float] = [25, 33, 50, 75, 100, 150, 200]


@dataclasses.dataclass(frozen=True)
class Snapshot:
    street: str  # "start" | "flop" | "turn" | "river" | "end"
    hero_stack_chips: int
    villain_stack_chips: int
    pot_committed_chips: int
    hero_stack_bb_int: int
    villain_stack_bb_int: int
    pot_committed_bb_int: int


def _make_snapshot(
    *,
    street: str,
    bb: int,
    hero: str,
    villain: str,
    starting_stacks: Dict[str, int],
    contrib: Dict[str, int],
    collected: Dict[str, int],
    include_collected: bool,
) -> Snapshot:
    pot_committed = sum(contrib.values())

    def stack_now(p: str) -> int:
        base = starting_stacks.get(p, 0) - contrib.get(p, 0)
        if include_collected:
            base += collected.get(p, 0)
        return base

    hs = stack_now(hero)
    vs = stack_now(villain)
    return Snapshot(
        street=street,
        hero_stack_chips=hs,
        villain_stack_chips=vs,
        pot_committed_chips=pot_committed,
        hero_stack_bb_int=_bb_int(hs, bb),
        villain_stack_bb_int=_bb_int(vs, bb),
        pot_committed_bb_int=_bb_int(pot_committed, bb),
    )


def iter_hand_blocks(lines: Iterable[str]) -> Iterator[List[str]]:
    cur: List[str] = []
    for line in lines:
        line = line.rstrip("\n")
        if _HAND_START_RE.match(line):
            if cur:
                yield cur
            cur = [line]
        else:
            if cur:
                cur.append(line)
    if cur:
        yield cur


def parse_hand_block(block_lines: List[str]) -> Optional[Dict[str, Any]]:
    """
    Parse a single GG hand block into a dict. Returns None if it can't parse.

    Note: filtering is applied outside this function (needs flop active player set).
    """
    if not block_lines:
        return None

    m = _HAND_START_RE.match(block_lines[0])
    if not m:
        return None

    hand_id = m.group("hand_id")
    rest = m.group("rest")

    hand_date: Optional[str] = None
    dm = _DATE_RE.search(block_lines[0])
    if dm:
        hand_date = dm.group("date")

    tournament_id: Optional[str] = None
    tournament_name: Optional[str] = None
    tm = _TOURNAMENT_RE.search(rest)
    if tm:
        tournament_id = tm.group("tournament_id")
        tournament_name = tm.group("tournament_name")

    level: Optional[int] = None
    sb = bb = ante = None
    lm = _LEVEL_RE.search(block_lines[0])
    if lm:
        level = int(lm.group("level"))
        sb = _parse_chip_amount(lm.group("sb"))
        bb = _parse_chip_amount(lm.group("bb"))
        ante = _parse_chip_amount(lm.group("ante"))

    table = max_players = button_seat = None
    starting_stacks: Dict[str, int] = {}
    seats: Dict[int, str] = {}

    hero_cards: Optional[Tuple[str, str]] = None
    shown_cards: Dict[str, Tuple[str, str]] = {}
    board_cards: List[str] = []
    actions: List[Dict[str, Any]] = []

    contrib: Dict[str, int] = {}
    collected: Dict[str, int] = {}
    folded: set[str] = set()
    street = "preflop"
    saw_flop = False

    # Read header/table/seats and then actions
    for line in block_lines[1:]:
        if not line:
            continue
        line = line.rstrip()

        t = _TABLE_RE.match(line)
        if t:
            table = t.group("table")
            max_players = int(t.group("max"))
            button_seat = int(t.group("button"))
            continue

        s = _SEAT_RE.match(line)
        if s:
            seat_num = int(s.group("seat"))
            player = s.group("player")
            chips = _parse_chip_amount(s.group("chips"))
            seats[seat_num] = player
            starting_stacks[player] = chips
            contrib.setdefault(player, 0)
            collected.setdefault(player, 0)
            continue

        if line.startswith("*** HOLE CARDS ***"):
            street = "preflop"
            actions.append({"street": "preflop", "type": "street", "name": "preflop", "raw": line})
            continue

        if line.startswith("*** FLOP ***"):
            street = "flop"
            fm = _FLOP_RE.match(line)
            if fm:
                board_cards = [fm.group("b1"), fm.group("b2"), fm.group("b3")]
            saw_flop = True
            actions.append(
                {
                    "street": "flop",
                    "type": "street",
                    "name": "flop",
                    "board": list(board_cards),
                    "raw": line,
                }
            )
            continue

        if line.startswith("*** TURN ***"):
            street = "turn"
            tm2 = _TURN_RE.match(line)
            if tm2:
                board_cards = tm2.group("prev").split()
                board_cards.append(tm2.group("card"))
            actions.append(
                {
                    "street": "turn",
                    "type": "street",
                    "name": "turn",
                    "board": list(board_cards),
                    "raw": line,
                }
            )
            continue

        if line.startswith("*** RIVER ***"):
            street = "river"
            rm = _RIVER_RE.match(line)
            if rm:
                board_cards = rm.group("prev").split()
                board_cards.append(rm.group("card"))
            actions.append(
                {
                    "street": "river",
                    "type": "street",
                    "name": "river",
                    "board": list(board_cards),
                    "raw": line,
                }
            )
            continue

        if line.startswith("*** SHOWDOWN ***"):
            street = "showdown"
            actions.append({"street": "showdown", "type": "street", "name": "showdown", "raw": line})
            continue

        if line.startswith("*** SUMMARY ***"):
            street = "summary"
            actions.append({"street": "summary", "type": "street", "name": "summary", "raw": line})
            continue

        dmh = _DEALT_HERO_RE.match(line)
        if dmh:
            hero_cards = (dmh.group("c1"), dmh.group("c2"))
            continue

        sh = _SHOWS_RE.match(line)
        if sh:
            shown_cards[sh.group("player")] = (sh.group("c1"), sh.group("c2"))
            actions.append({"street": street, "type": "shows", "player": sh.group("player"), "cards": list(shown_cards[sh.group("player")])})
            continue

        # contributions / actions
        for regex, typ in (
            (_POST_ANTE_RE, "post_ante"),
            (_POST_SB_RE, "post_sb"),
            (_POST_BB_RE, "post_bb"),
            (_CALLS_RE, "call"),
            (_BETS_RE, "bet"),
        ):
            mm = regex.match(line)
            if mm:
                player = mm.group("player")
                amt = _parse_chip_amount(mm.group("amt"))
                contrib[player] = contrib.get(player, 0) + amt
                all_in = mm.groupdict().get("all_suffix") is not None
                actions.append(
                    {
                        "street": street,
                        "type": typ,
                        "player": player,
                        "amount": amt,
                        "raw": line,
                        "all_in": all_in,
                    }
                )
                break
        else:
            rr = _RAISES_RE.match(line)
            if rr:
                player = rr.group("player")
                to_amt = _parse_chip_amount(rr.group("to"))
                # A "raise to" is total committed for this street; track delta vs what they've already put in this street.
                # We don't track per-street contributions precisely; for committed-pot snapshots we just need net into pot.
                # Approx by adding the "raise_by" field which GG prints.
                raise_by = _parse_chip_amount(rr.group("raise_by"))
                contrib[player] = contrib.get(player, 0) + raise_by
                all_in = rr.groupdict().get("all_suffix") is not None
                actions.append(
                    {
                        "street": street,
                        "type": "raise",
                        "player": player,
                        "raise_by": raise_by,
                        "to": to_amt,
                        "raw": line,
                        "all_in": all_in,
                    }
                )
                continue

            ff = _FOLDS_RE.match(line)
            if ff:
                player = ff.group("player")
                folded.add(player)
                actions.append({"street": street, "type": "fold", "player": player, "raw": line})
                continue

            cc = _CHECKS_RE.match(line)
            if cc:
                actions.append({"street": street, "type": "check", "player": cc.group("player"), "raw": line})
                continue

            uu = _UNCALLED_RE.match(line)
            if uu:
                player = uu.group("player")
                amt = _parse_chip_amount(uu.group("amt"))
                contrib[player] = contrib.get(player, 0) - amt
                actions.append({"street": street, "type": "uncalled_return", "player": player, "amount": amt, "raw": line})
                continue

            col = _COLLECTED_RE.match(line)
            if col:
                player = col.group("player")
                amt = _parse_chip_amount(col.group("amt"))
                collected[player] = collected.get(player, 0) + amt
                actions.append({"street": street, "type": "collect", "player": player, "amount": amt, "raw": line})
                continue

            if street == "summary":
                tp = _TOTAL_POT_RE.match(line)
                if tp:
                    actions.append(
                        {
                            "street": "summary",
                            "type": "total_pot",
                            "total_pot": _parse_chip_amount(tp.group("pot")),
                            "rake": _parse_chip_amount(tp.group("rake")),
                            "raw": line,
                        }
                    )
                    continue
                bd = _BOARD_SUMMARY_RE.match(line)
                if bd and not board_cards:
                    board_cards = bd.group("board").split()
                    continue

    if bb is None:
        return None

    return {
        "hand_id": hand_id,
        "tournament_id": tournament_id,
        "tournament_name": tournament_name,
        "date": hand_date,
        "level": level,
        "sb": sb,
        "bb": bb,
        "ante": ante,
        "table": table,
        "max_players": max_players,
        "button_seat": button_seat,
        "seats": [{"seat": s, "player": p, "starting_stack_chips": starting_stacks[p]} for s, p in sorted(seats.items())],
        "hero": {
            "player": "Hero",
            "cards": list(hero_cards) if hero_cards else None,
        },
        "shown_cards": {p: list(c) for p, c in shown_cards.items()},
        "board": board_cards,
        "actions": actions,
        "_internal": {
            "starting_stacks": starting_stacks,
            "contrib": contrib,
            "collected": collected,
            "folded": list(folded),
            "saw_flop": saw_flop,
        },
    }


def _hero_name_in_hand(hand: Dict[str, Any]) -> str:
    # In GG hand histories, the hero is literally labeled "Hero" in Seat lines.
    # We treat that as the canonical hero player id.
    return "Hero"


def _players_who_folded_preflop(hand: Dict[str, Any]) -> set[str]:
    folded: set[str] = set()
    for a in hand["actions"]:
        if a["street"] != "preflop":
            break
        if a["type"] == "fold":
            folded.add(a["player"])
    return folded


def _flop_betting_actions(actions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Player actions between the flop street marker and turn (exclusive)."""
    out: List[Dict[str, Any]] = []
    in_flop = False
    for a in actions:
        if a.get("type") == "street" and a.get("name") == "flop":
            in_flop = True
            continue
        if a.get("type") == "street" and a.get("name") == "turn":
            break
        if not in_flop:
            continue
        if a.get("type") == "street":
            continue
        out.append(a)
    return out


def _villain_if_convertible_multiway_flop(
    hero: str,
    flop_active: Set[str],
    flop_actions: List[Dict[str, Any]],
) -> Optional[str]:
    """
    If flop betting ends heads-up between hero and exactly one villain, while
    enforcing: with 3+ players still contesting the flop street, at most one
    non-Hero holds positive flop contribution (never two villains both matching
    a pot build vs Hero simultaneously).
    """
    active = set(flop_active)
    commit: Dict[str, int] = {p: 0 for p in flop_active}

    def max_commit() -> int:
        return max((commit[p] for p in active), default=0)

    def multiway_constraint_ok() -> bool:
        if len(active) < 3:
            return True
        nh_pos = [p for p in active if p != hero and commit[p] > 0]
        return len(nh_pos) <= 1

    for a in flop_actions:
        t = a["type"]
        p = a.get("player")
        if t is None or p is None:
            continue

        if t == "shows":
            if len(active) > 2:
                return None
            continue

        if t == "collect" or t == "total_pot":
            continue

        if t == "fold":
            if p not in active:
                return None
            active.remove(p)
            if p == hero:
                return None
            if not multiway_constraint_ok():
                return None
            continue

        if p not in active:
            return None

        if t == "check":
            mc = max_commit()
            if commit[p] != mc:
                return None
            if not multiway_constraint_ok():
                return None
            continue

        if t == "call":
            mc = max_commit()
            delta = mc - commit[p]
            if delta <= 0:
                return None
            amt = int(a.get("amount") or 0)
            commit[p] += amt
            if not multiway_constraint_ok():
                return None
            continue

        if t == "bet":
            mc = max_commit()
            if mc != 0:
                return None
            amt = int(a.get("amount") or 0)
            commit[p] += amt
            if not multiway_constraint_ok():
                return None
            continue

        if t == "raise":
            rb = int(a.get("raise_by") or 0)
            commit[p] += rb
            if not multiway_constraint_ok():
                return None
            continue

        if t == "uncalled_return":
            amt = int(a.get("amount") or 0)
            commit[p] -= amt
            if commit[p] < 0:
                return None
            if not multiway_constraint_ok():
                return None
            continue

        # post_ante etc. must not occur mid-flop; ignore unknown for safety.
        return None

    if len(active) != 2 or hero not in active:
        return None
    return next(pl for pl in active if pl != hero)


def _extra_player_voluntary_post_flop(actions: List[Dict[str, Any]], hero: str, villain: str) -> Optional[str]:
    """
    Returns a player id if anyone other than Hero or Villain takes a substantive
    post-flop betting action (turn onward), else None.
    """
    curr = "preflop"
    substantive = frozenset({"check", "fold", "call", "bet", "raise", "shows"})
    for a in actions:
        if a.get("type") == "street":
            nm = a.get("name") or curr
            if isinstance(nm, str):
                curr = nm
            continue
        if curr not in ("turn", "river", "showdown"):
            continue
        if a.get("type") not in substantive:
            continue
        pl = a.get("player")
        if isinstance(pl, str) and pl not in (hero, villain):
            return pl
    return None


def filter_and_enrich(hand: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Apply filters:
      - Drop hands where Hero folds preflop (GG text like ``Hero: folds`` on preflop).
      - Drop hands with no flop dealt. This includes when Hero raises/bets preflop and
        every opponent folds (uncontested pot); there is no ``*** FLOP ***`` line.
      - Heads-up-at-flop-deal OR convertible multi-way flop ending heads-up vs Hero:
        flop ends with Hero + exactly one villain, no two villains both contested
        the pot against Hero simultaneously on that flop street while 3+ remained.
    Then add:
      - villain name
      - snapshots (start, flop, turn, river, end) for hero/villain/pot committed
      - was_multiway, flop_active_players (deal-time count).
    """
    internal = hand.get("_internal") or {}
    hero = _hero_name_in_hand(hand)

    folded_preflop = _players_who_folded_preflop(hand)
    if hero in folded_preflop:
        return None

    if not internal.get("saw_flop"):
        return None

    bb = int(hand["bb"])

    starting_stacks: Dict[str, int] = internal["starting_stacks"]
    contrib: Dict[str, int] = dict(internal["contrib"])
    collected: Dict[str, int] = dict(internal["collected"])

    # Determine who is active at flop deal: everyone seated minus preflop folders.
    players = set(starting_stacks.keys())
    active_at_flop_deal = players - folded_preflop
    if hero not in active_at_flop_deal or len(active_at_flop_deal) < 2:
        return None

    flop_n_at_deal = len(active_at_flop_deal)
    if flop_n_at_deal == 2:
        villain = next(p for p in active_at_flop_deal if p != hero)
        was_multiway = False
    else:
        flop_acts = _flop_betting_actions(hand["actions"])
        v_opt = _villain_if_convertible_multiway_flop(hero, active_at_flop_deal, flop_acts)
        if v_opt is None:
            return None
        villain = v_opt
        was_multiway = True

    flop_pair = (hero, villain)

    # Recompute contrib at each snapshot by replaying actions in order.
    contrib_running: Dict[str, int] = {p: 0 for p in players}
    collected_running: Dict[str, int] = {p: 0 for p in players}
    preflop_folded_running: set[str] = set()

    def apply_action(a: Dict[str, Any]) -> None:
        t = a["type"]
        p = a.get("player")
        if t in ("post_ante", "post_sb", "post_bb", "call", "bet"):
            contrib_running[p] += int(a["amount"])
        elif t == "raise":
            contrib_running[p] += int(a["raise_by"])
        elif t == "uncalled_return":
            contrib_running[p] -= int(a["amount"])
        elif t == "collect":
            collected_running[p] += int(a["amount"])
        elif t == "fold" and a["street"] == "preflop":
            preflop_folded_running.add(p)

    snapshots: List[Snapshot] = []

    # start-of-hand snapshot (no actions applied) will be created once we know villain.
    contrib_start = dict(contrib_running)
    collected_start = dict(collected_running)

    flop_snapshots_emitted = False
    saw_turn = saw_river = False

    for a in hand["actions"]:
        # Snapshot at street boundaries BEFORE applying any action of that street.
        if not flop_snapshots_emitted and a["type"] == "street" and a["name"] == "flop":
            flop_snapshots_emitted = True
            hero_s, villain_s = flop_pair
            snapshots.append(
                _make_snapshot(
                    street="start",
                    bb=bb,
                    hero=hero_s,
                    villain=villain_s,
                    starting_stacks=starting_stacks,
                    contrib=contrib_start,
                    collected=collected_start,
                    include_collected=False,
                )
            )

            snapshots.append(
                _make_snapshot(
                    street="flop",
                    bb=bb,
                    hero=hero_s,
                    villain=villain_s,
                    starting_stacks=starting_stacks,
                    contrib=contrib_running,
                    collected=collected_running,
                    include_collected=False,
                )
            )

        if flop_snapshots_emitted and not saw_turn and a["type"] == "street" and a["name"] == "turn":
            saw_turn = True
            hero_s, villain_s = flop_pair
            snapshots.append(
                _make_snapshot(
                    street="turn",
                    bb=bb,
                    hero=hero_s,
                    villain=villain_s,
                    starting_stacks=starting_stacks,
                    contrib=contrib_running,
                    collected=collected_running,
                    include_collected=False,
                )
            )

        if flop_snapshots_emitted and not saw_river and a["type"] == "street" and a["name"] == "river":
            saw_river = True
            hero_s, villain_s = flop_pair
            snapshots.append(
                _make_snapshot(
                    street="river",
                    bb=bb,
                    hero=hero_s,
                    villain=villain_s,
                    starting_stacks=starting_stacks,
                    contrib=contrib_running,
                    collected=collected_running,
                    include_collected=False,
                )
            )

        if a["type"] != "street":
            apply_action(a)

    if not flop_snapshots_emitted:
        return None

    hero, villain = flop_pair
    extra = _extra_player_voluntary_post_flop(hand["actions"], hero, villain)
    if extra is not None:
        return None

    # end-of-hand snapshot includes collected.
    snapshots.append(
        _make_snapshot(
            street="end",
            bb=bb,
            hero=hero,
            villain=villain,
            starting_stacks=starting_stacks,
            contrib=contrib_running,
            collected=collected_running,
            include_collected=True,
        )
    )

    out = dict(hand)
    out.pop("_internal", None)
    out["villain"] = {"player": villain}
    out["snapshots"] = [dataclasses.asdict(s) for s in snapshots]
    out["was_multiway"] = was_multiway
    out["flop_active_players"] = flop_n_at_deal
    return out


def _seat_to_pos_label(max_players: int, button_seat: int, seat: int) -> str:
    """
    Map seat number to position label using button as reference.

    Assumption: seat numbers increase clockwise with wrap.
    """
    if max_players == 2:
        # Heads-up: button posts SB, other player is BB. Use BTN/BB for clarity.
        labels = ["BTN", "BB"]
    elif max_players == 9:
        labels = ["BTN", "SB", "BB", "UTG", "UTG1", "UTG2", "LJ", "HJ", "CO"]
    elif max_players == 8:
        labels = ["BTN", "SB", "BB", "UTG", "UTG1", "LJ", "HJ", "CO"]
    elif max_players == 7:
        labels = ["BTN", "SB", "BB", "UTG", "LJ", "HJ", "CO"]
    elif max_players == 6:
        # Standard 6-max naming.
        labels = ["BTN", "SB", "BB", "UTG", "HJ", "CO"]
    else:
        # fallback: still label first three; remaining as P{n}
        labels = ["BTN", "SB", "BB"] + [f"P{i}" for i in range(4, max_players + 1)]

    offset = (seat - button_seat) % max_players
    if offset < 0:
        offset += max_players
    return labels[offset] if offset < len(labels) else f"P{offset}"


def _preflop_action_order_index(pos_label: str, max_players: int) -> int:
    if max_players == 9:
        order = ["UTG", "UTG1", "UTG2", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
    elif max_players == 8:
        order = ["UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
    else:
        order = ["UTG", "UTG1", "UTG2", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
    try:
        return order.index(pos_label)
    except ValueError:
        return 999


def _get_snapshot(hand: Dict[str, Any], street: str) -> Optional[Dict[str, Any]]:
    for s in hand.get("snapshots", []):
        if s.get("street") == street:
            return s
    return None


def to_compact_hand(hand: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert an enriched hand (output of filter_and_enrich) into the compact schema.
    """
    bb = int(hand["bb"])
    hero = "Hero"
    villain = hand["villain"]["player"]

    # positions
    max_players = int(hand.get("max_players") or 0) or 9
    button_seat = int(hand.get("button_seat") or 1)

    seat_by_player: Dict[str, int] = {}
    for s in hand.get("seats", []):
        seat_by_player[s["player"]] = int(s["seat"])

    hero_seat_num = seat_by_player.get(hero)
    vill_seat_num = seat_by_player.get(villain)
    if hero_seat_num is None or vill_seat_num is None:
        hero_pos = "UNK"
        vill_pos = "UNK"
    else:
        hero_pos = _seat_to_pos_label(max_players, button_seat, hero_seat_num)
        vill_pos = _seat_to_pos_label(max_players, button_seat, vill_seat_num)
    if hero_pos != "UNK" and vill_pos != "UNK":
        hi = _preflop_action_order_index(hero_pos, max_players)
        vi = _preflop_action_order_index(vill_pos, max_players)
        pos = f"{hero_pos}vs{vill_pos}" if hi <= vi else f"{vill_pos}vs{hero_pos}"
    else:
        pos = f"{hero_pos}vs{vill_pos}"

    # effective stack at flop deal-time (chips first)
    flop_snap = _get_snapshot(hand, "flop")
    if flop_snap is None:
        # Should not happen due to filtering, but be defensive.
        hero_eff_chips = 0
        vill_eff_chips = 0
        pot_flop_chips = 0
    else:
        hero_eff_chips = int(flop_snap["hero_stack_chips"])
        vill_eff_chips = int(flop_snap["villain_stack_chips"])
        pot_flop_chips = int(flop_snap["pot_committed_chips"])

    s_eff_bb_int = _bb_int(min(hero_eff_chips, vill_eff_chips), bb)

    # preflop encoding (heads-up only)
    hero_first = (
        _preflop_action_order_index(hero_pos, max_players)
        < _preflop_action_order_index(vill_pos, max_players)
    )
    first_actor = hero if hero_first else villain

    # Some GG hands show a "raise ... and is all-in" that becomes an *uncalled* over-raise
    # immediately returned; functionally this is just a call. We map those raises to "C"
    # in the compact preflop line to avoid redundant "R..._R..." encodings.
    preflop_uncalled_by_player_amt: set[tuple[str, int]] = set()
    for a in hand.get("actions", []):
        if a.get("street") != "preflop":
            break
        if a.get("type") != "uncalled_return":
            continue
        p = a.get("player")
        amt = a.get("amount")
        if isinstance(p, str) and isinstance(amt, int) and amt > 0:
            preflop_uncalled_by_player_amt.add((p, amt))

    # Preflop all-in wording from GG ("... and is all-in") propagated on action dicts.
    hero_preflop_all_in = False
    villain_preflop_all_in = False
    for a in hand.get("actions", []):
        if a.get("street") != "preflop":
            continue
        if a.get("type") not in ("call", "raise", "bet"):
            continue
        p = a.get("player")
        if p not in (hero, villain) or not a.get("all_in"):
            continue
        if p == hero:
            hero_preflop_all_in = True
        else:
            villain_preflop_all_in = True

    pf_tokens: List[str] = []
    saw_any_action = False
    saw_raise = False
    preflop_last_raiser: Optional[str] = None
    for a in hand.get("actions", []):
        if a.get("street") != "preflop":
            continue
        if a.get("type") not in ("call", "raise", "fold", "check"):
            continue
        p = a.get("player")
        if p not in (hero, villain):
            continue

        if a["type"] == "fold":
            pf_tokens.append("F")
            saw_any_action = True
        elif a["type"] == "check":
            pf_tokens.append("X")
            saw_any_action = True
        elif a["type"] == "call":
            # limp: only if it's the first recorded HU action, by first actor, and no raise yet
            if not saw_any_action and not saw_raise and p == first_actor:
                pf_tokens.append("L")
            else:
                pf_tokens.append("C")
            saw_any_action = True
        elif a["type"] == "raise":
            rb = int(a.get("raise_by") or 0)
            if rb > 0 and (p, rb) in preflop_uncalled_by_player_amt:
                pf_tokens.append("C")
                saw_any_action = True
                continue
            to_amt = float(a.get("to") or 0)
            to_bb = to_amt / float(bb) if bb else 0.0
            b = _bucket_nearest(to_bb, _PREFLOP_RAISE_BUCKETS_BB)
            pf_tokens.append(f"R{_fmt_bucket(b)}")
            saw_any_action = True
            saw_raise = True
            preflop_last_raiser = str(p) if isinstance(p, str) else None

    pf = "_".join(pf_tokens) if pf_tokens else ""

    if preflop_last_raiser == hero:
        pf_aggressor_pos = hero_pos
    elif preflop_last_raiser == villain:
        pf_aggressor_pos = vill_pos
    else:
        pf_aggressor_pos = ""

    # flop encoding
    flop_board = ""
    flop_line_tokens: List[str] = []
    pot_running = pot_flop_chips
    for a in hand.get("actions", []):
        if a.get("street") == "turn":
            break
        if a.get("street") != "flop":
            continue
        if a.get("type") == "street" and a.get("name") == "flop":
            b = a.get("board") or []
            flop_board = "".join(b)
            continue

        t = a.get("type")
        p = a.get("player")
        if p not in (hero, villain):
            continue

        if t == "check":
            flop_line_tokens.append("X")
        elif t == "fold":
            flop_line_tokens.append("F")
            break
        elif t == "call":
            flop_line_tokens.append("C")
            pot_running += int(a.get("amount") or 0)
        elif t == "bet":
            amt = int(a.get("amount") or 0)
            pct = (amt / pot_running * 100.0) if pot_running > 0 else 0.0
            b = _bucket_nearest(pct, _FLOP_SIZING_BUCKETS_PCT)
            flop_line_tokens.append(f"B{_fmt_bucket(b)}")
            pot_running += amt
        elif t == "raise":
            to_amt = int(a.get("to") or 0)
            pct = (to_amt / pot_running * 100.0) if pot_running > 0 else 0.0
            b = _bucket_nearest(pct, _FLOP_SIZING_BUCKETS_PCT)
            flop_line_tokens.append(f"R{_fmt_bucket(b)}")
            pot_running += int(a.get("raise_by") or 0)
        elif t == "uncalled_return":
            pot_running -= int(a.get("amount") or 0)

    # Full board for solver / later streets (defaults to flop-only).
    full_board = flop_board
    turn_line_tokens: List[str] = []
    river_line_tokens: List[str] = []
    pot_running_turn = pot_running

    for a in hand.get("actions", []):
        if a.get("street") == "river":
            break
        if a.get("street") != "turn":
            continue
        if a.get("type") == "street" and a.get("name") == "turn":
            b = a.get("board") or []
            full_board = "".join(b)
            continue

        t = a.get("type")
        p = a.get("player")
        if p not in (hero, villain):
            continue

        if t == "check":
            turn_line_tokens.append("X")
        elif t == "fold":
            turn_line_tokens.append("F")
            break
        elif t == "call":
            turn_line_tokens.append("C")
            pot_running_turn += int(a.get("amount") or 0)
        elif t == "bet":
            amt = int(a.get("amount") or 0)
            pct = (amt / pot_running_turn * 100.0) if pot_running_turn > 0 else 0.0
            b = _bucket_nearest(pct, _FLOP_SIZING_BUCKETS_PCT)
            turn_line_tokens.append(f"B{_fmt_bucket(b)}")
            pot_running_turn += amt
        elif t == "raise":
            to_amt = int(a.get("to") or 0)
            pct = (to_amt / pot_running_turn * 100.0) if pot_running_turn > 0 else 0.0
            b = _bucket_nearest(pct, _FLOP_SIZING_BUCKETS_PCT)
            turn_line_tokens.append(f"R{_fmt_bucket(b)}")
            pot_running_turn += int(a.get("raise_by") or 0)
        elif t == "uncalled_return":
            pot_running_turn -= int(a.get("amount") or 0)

    pot_running_river = pot_running_turn
    for a in hand.get("actions", []):
        if a.get("street") != "river":
            continue
        if a.get("type") == "street" and a.get("name") == "river":
            b = a.get("board") or []
            full_board = "".join(b)
            continue

        t = a.get("type")
        p = a.get("player")
        if p not in (hero, villain):
            continue

        if t == "check":
            river_line_tokens.append("X")
        elif t == "fold":
            river_line_tokens.append("F")
            break
        elif t == "call":
            river_line_tokens.append("C")
            pot_running_river += int(a.get("amount") or 0)
        elif t == "bet":
            amt = int(a.get("amount") or 0)
            pct = (amt / pot_running_river * 100.0) if pot_running_river > 0 else 0.0
            b = _bucket_nearest(pct, _FLOP_SIZING_BUCKETS_PCT)
            river_line_tokens.append(f"B{_fmt_bucket(b)}")
            pot_running_river += amt
        elif t == "raise":
            to_amt = int(a.get("to") or 0)
            pct = (to_amt / pot_running_river * 100.0) if pot_running_river > 0 else 0.0
            b = _bucket_nearest(pct, _FLOP_SIZING_BUCKETS_PCT)
            river_line_tokens.append(f"R{_fmt_bucket(b)}")
            pot_running_river += int(a.get("raise_by") or 0)
        elif t == "uncalled_return":
            pot_running_river -= int(a.get("amount") or 0)

    fl = {
        "bd": full_board,
        "p": _bb_int(pot_flop_chips, bb),
        "ln": "_".join(flop_line_tokens) if flop_line_tokens else "",
    }
    if turn_line_tokens or len(full_board) >= 8:
        fl["tln"] = "_".join(turn_line_tokens) if turn_line_tokens else ""
    if river_line_tokens or len(full_board) >= 10:
        fl["rln"] = "_".join(river_line_tokens) if river_line_tokens else ""

    hero_cards = hand.get("hero", {}).get("cards") or []
    hh_raw = "".join(hero_cards) if isinstance(hero_cards, list) else ""
    hh = _sort_hole_cards_compact(hh_raw)

    s_out: Any = "all-in" if s_eff_bb_int == 1 else s_eff_bb_int

    # Reveal villain hole cards if shown at any point.
    shown_cards = hand.get("shown_cards") or {}
    vill_hh: str | None = None
    if isinstance(shown_cards, dict):
        v_cards = shown_cards.get(villain)
        if isinstance(v_cards, list) and len(v_cards) == 2 and all(isinstance(x, str) for x in v_cards):
            vill_hh = _sort_hole_cards_compact("".join(v_cards))
        elif isinstance(v_cards, tuple) and len(v_cards) == 2 and all(isinstance(x, str) for x in v_cards):
            vill_hh = _sort_hole_cards_compact("".join(list(v_cards)))

    # Determine pot winner(s) from "collected from pot" lines. (May be multiple due to side pots.)
    winners: List[Dict[str, Any]] = []
    for a in hand.get("actions", []):
        if not isinstance(a, dict):
            continue
        if a.get("type") != "collect":
            continue
        p = a.get("player")
        amt = a.get("amount")
        if not isinstance(p, str):
            continue
        if not isinstance(amt, int):
            try:
                amt = int(amt)
            except Exception:
                continue
        if amt <= 0:
            continue
        seat = None
        if p == hero:
            seat = hero_pos
        elif p == villain:
            seat = vill_pos
        winners.append(
            {
                "pos": seat,
                "amount_chips": amt,
                "amount_bb_int": _bb_int(amt, bb),
            }
        )

    return {
        "id": hand["hand_id"],
        "s": s_out,
        "pos": pos,
        "hh": hh,
        # Explicit labels for display / downstream use.
        "hero_pos": hero_pos,
        "villain_hh": vill_hh,
        "villain_pos": vill_pos,
        "pf": pf,
        COMPACT_HERO_PREFLOP_ALL_IN_KEY: hero_preflop_all_in,
        COMPACT_VILLAIN_PREFLOP_ALL_IN_KEY: villain_preflop_all_in,
        "pf-aggressor": pf_aggressor_pos or None,
        "winners": winners,
        "fl": fl,
    }


def parse_file_to_json(input_path: str) -> Dict[str, Any]:
    with open(input_path, "r", encoding="utf-8", errors="replace") as f:
        blocks = list(iter_hand_blocks(f))

    parsed: List[Dict[str, Any]] = []
    stats = {"hands_total": 0, "hands_parsed": 0, "hands_kept": 0, "hands_convertible_multiway": 0}
    for blk in blocks:
        stats["hands_total"] += 1
        h = parse_hand_block(blk)
        if h is None:
            continue
        stats["hands_parsed"] += 1
        kept = filter_and_enrich(h)
        if kept is not None:
            stats["hands_kept"] += 1
            if kept.get("was_multiway"):
                stats["hands_convertible_multiway"] += 1
            parsed.append(kept)

    return {
        "source_file": input_path,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "filter": {
            "hero_label": "Hero",
            "exclude_hero_folded_preflop": True,
            "exclude_uncontested_preflop_no_flop": True,
            "require_flop": True,
            "allow_convertible_multiway_flop": True,
            "require_heads_up_at_flop": False,
            "notes": (
                "No *** FLOP *** means the hand is dropped; that covers Hero open-raising or "
                "3-betting and winning the pot when all others fold preflop. "
                "Three or more players may see the flop if the flop betting round resolves to "
                "heads-up Hero vs one villain without two villains jointly contesting Hero on "
                "that flop with chips while three or more stayed in; hands record was_multiway."
            ),
        },
        "stats": stats,
        "hands": parsed,
    }


def parse_file_to_compact_json(input_path: str) -> Dict[str, Any]:
    full = parse_file_to_json(input_path)
    compact_hands = [to_compact_hand(h) for h in full["hands"]]
    return {
        "source_file": full["source_file"],
        "generated_at": full["generated_at"],
        "stats": full["stats"],
        "hands": compact_hands,
    }


def write_json_file(obj: Dict[str, Any], output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")

