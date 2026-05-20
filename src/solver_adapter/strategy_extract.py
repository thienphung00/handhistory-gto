from __future__ import annotations

import logging
import math
import re
from typing import Any, Iterator, Mapping

logger = logging.getLogger(__name__)

_BET_LABEL = re.compile(r"^BET\s+([0-9]+(?:\.[0-9]+)?)\s*$", re.IGNORECASE)
_RAISE_LABEL = re.compile(r"^RAISE\s+([0-9]+(?:\.[0-9]+)?)\s*$", re.IGNORECASE)
_BET_KEY = re.compile(r"^bet_(\d+)$")

_RANKS = "23456789TJQKA"

# Set while walking a recommendation; read via ``hero_strategy_row_fallback`` for GTO summaries.
_hero_row_fallback: str | None = None  # None | "class_average" | "population_mean"
_action_uniform_shell: bool = False


def _reset_hero_row_fallback() -> None:
    global _hero_row_fallback, _action_uniform_shell
    _hero_row_fallback = None
    _action_uniform_shell = False


def _note_action_uniform_shell() -> None:
    global _action_uniform_shell
    _action_uniform_shell = True


def action_uniform_shell_fallback() -> bool:
    """True if recommendation used a uniform mix over ``actions`` (no ``strategy.strategy`` matrix)."""
    return _action_uniform_shell


def _note_hero_row_fallback(level: str) -> None:
    global _hero_row_fallback
    if level == "population_mean":
        _hero_row_fallback = "population_mean"
    elif level == "class_average" and _hero_row_fallback != "population_mean":
        _hero_row_fallback = "class_average"


def hero_strategy_row_fallback() -> str | None:
    """How the hero strategy row was resolved: ``None`` = exact combo/class key in solver JSON."""
    return _hero_row_fallback


def _four_char_hand_class(four: str) -> str | None:
    """Map a specific hole card string (e.g. ``AsJd``) to a 169 label (``AJo``, ``JJ``, ...)."""
    s = str(four).strip()
    if len(s) != 4:
        return None
    r1, u1, r2, u2 = s[0], s[1], s[2], s[3]
    if r1 not in _RANKS or r2 not in _RANKS:
        return None
    if u1.lower() not in "shdc" or u2.lower() not in "shdc":
        return None
    if r1 == r2:
        return f"{r1}{r2}"
    if _RANKS.index(r1) < _RANKS.index(r2):
        r1c, r2c, s1c, s2c = r2, r1, u2, u1
    else:
        r1c, r2c, s1c, s2c = r1, r2, u1, u2
    return f"{r1c}{r2c}{'s' if s1c.lower() == s2c.lower() else 'o'}"


def _avg_prob_rows(rows: list[list[float]]) -> list[float]:
    if not rows:
        raise ValueError("avg_prob_rows: empty")
    n = len(rows[0])
    for r in rows:
        if len(r) != n:
            raise ValueError("inconsistent strategy row lengths")
    return [sum(r[i] for r in rows) / len(rows) for i in range(n)]


def _population_mean_row(inner: Mapping[str, Any]) -> list[float]:
    rows: list[list[float]] = []
    for v in inner.values():
        if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
            rows.append([float(x) for x in v])
    if not rows:
        raise KeyError("no numeric strategy rows in strategy.strategy")
    return _avg_prob_rows(rows)


def _find_child_key(childrens: Mapping[str, Any], want: str) -> str | None:
    w = want.casefold()
    for k in childrens:
        if str(k).casefold() == w:
            return str(k)
    return None


def _action_labels_in_strategy_order(node: Mapping[str, Any]) -> list[str]:
    """
    Strategy vectors align with TexasSolver's `actions` list when present.
    `childrens` may list the same edges in a different order — do not zip by childrens.keys().

    Validates that the number of action labels is consistent with the strategy
    matrix width when both are present (action-to-column alignment check).
    """
    raw = node.get("actions")
    if isinstance(raw, list) and raw:
        labels = [str(a) for a in raw]
        st = node.get("strategy")
        if isinstance(st, dict):
            matrix = st.get("strategy")
            if isinstance(matrix, dict) and matrix:
                sample_row = next(iter(matrix.values()), None)
                if isinstance(sample_row, list) and len(sample_row) != len(labels):
                    logger.warning(
                        "action-column misalignment: %d actions but strategy rows have %d columns "
                        "(actions=%r)",
                        len(labels), len(sample_row), labels,
                    )
        return labels
    ch = node.get("childrens")
    if isinstance(ch, dict):
        return [str(k) for k in ch]
    raise ValueError("decision node missing actions and childrens")


def _node_has_extractable_strategy(node: Mapping[str, Any]) -> bool:
    """True when ``node`` can supply action labels (and usually a strategy matrix)."""
    if not isinstance(node, Mapping) or not node:
        return False
    raw = node.get("actions")
    if isinstance(raw, list) and raw:
        return True
    st = node.get("strategy")
    if isinstance(st, dict):
        matrix = st.get("strategy")
        if isinstance(matrix, dict) and len(matrix) > 0:
            return True
    ch = node.get("childrens")
    return isinstance(ch, dict) and bool(ch)


def _facing_bet_decision_node(
    street_root: Mapping[str, Any],
    history: list[str],
    *,
    hero_ip: bool,
    configured_bet_pcts: list[int],
    pot: float | None,
    street: str | None,
) -> Mapping[str, Any] | None:
    """Decision node after a villain bet/raise token (FOLD/CALL/RAISE children)."""
    if not history:
        return None
    from solver_adapter.street_sizing import map_line_token_to_solver

    bet_depth = len(history) - 1
    if _hero_acts_first_on_street(hero_ip=hero_ip, depth=bet_depth):
        return None

    last_raw = str(history[-1]).strip()
    last_u = last_raw.upper()
    if not (
        (len(last_u) >= 2 and last_u[0] in ("B", "R") and last_u[1:].isdigit())
        or last_u.startswith("B")
        or last_u.startswith("R")
    ):
        return None

    prefix = list(history[:-1])
    base: Mapping[str, Any] = street_root
    if prefix:
        node_after, _ = _traverse_street_tokens(
            street_root,
            prefix,
            hero_ip=hero_ip,
            configured_bet_pcts=configured_bet_pcts,
            pot=pot,
            street=street,
        )
        if isinstance(node_after, Mapping) and node_after:
            base = node_after
        if not _node_has_extractable_strategy(base):
            if _node_has_extractable_strategy(street_root):
                base = street_root

    ch = base.get("childrens")
    if not isinstance(ch, dict) or not ch:
        return None
    try:
        trav_tok = map_line_token_to_solver(last_raw, street) if street else last_raw
        edge = _resolve_flop_edge_key(
            base,
            trav_tok,
            configured_flop_bet_pcts=configured_bet_pcts,
            pot=pot,
        )
        facing = ch.get(edge)
        if isinstance(facing, dict) and _node_has_extractable_strategy(facing):
            return facing
    except ValueError:
        return None
    return None


def _coalesce_hero_decision_node(
    cur: Mapping[str, Any],
    *,
    street_root: Mapping[str, Any],
    history: list[str],
    hero_ip: bool,
    configured_bet_pcts: list[int],
    pot: float | None = None,
    street: str | None = None,
    hero_token: str | None = None,
) -> Mapping[str, Any]:
    """
    TexasSolver dumps may leave CHECK/CALL children as ``{}`` shells.  Use the last
    hero node along the played prefix, then ``_hero_decision_node`` / ``street_root``.
    """
    ht = str(hero_token or "").strip().upper()
    if ht in ("F", "FOLD", "C", "CALL") or (len(ht) >= 2 and ht[0] == "R" and ht[1:].isdigit()):
        facing = _facing_bet_decision_node(
            street_root,
            history,
            hero_ip=hero_ip,
            configured_bet_pcts=configured_bet_pcts,
            pot=pot,
            street=street,
        )
        if facing is not None:
            return facing
    if _node_has_extractable_strategy(cur):
        return cur
    if not history:
        try:
            alt = _hero_decision_node(street_root, hero_ip=hero_ip)
            if _node_has_extractable_strategy(alt):
                return alt
        except ValueError:
            pass
        if _node_has_extractable_strategy(street_root):
            return street_root
        return cur
    _, last_hero = _traverse_street_tokens(
        street_root,
        history,
        hero_ip=hero_ip,
        configured_bet_pcts=configured_bet_pcts,
        pot=pot,
        street=street,
    )
    if last_hero is not None and _node_has_extractable_strategy(last_hero):
        return last_hero
    facing = _facing_bet_decision_node(
        street_root,
        history,
        hero_ip=hero_ip,
        configured_bet_pcts=configured_bet_pcts,
        pot=pot,
        street=street,
    )
    if facing is not None:
        return facing
    try:
        alt = _hero_decision_node(street_root, hero_ip=hero_ip)
        if _node_has_extractable_strategy(alt):
            return alt
    except ValueError:
        pass
    if _node_has_extractable_strategy(street_root):
        return street_root
    return cur


def _hero_decision_node(root: Mapping[str, Any], *, hero_ip: bool) -> Mapping[str, Any]:
    node = root
    if not hero_ip:
        return node
    ch = node.get("childrens")
    if not isinstance(ch, dict):
        raise ValueError("root has no childrens; cannot reach IP decision")
    ck = _find_child_key(ch, "CHECK")
    if not ck:
        raise ValueError("no CHECK branch at flop root; cannot evaluate IP hero at pseudo-root")
    nxt = ch.get(ck)
    if not isinstance(nxt, dict):
        raise ValueError("CHECK child malformed")
    return nxt


def _hole_key_variants(hh: str) -> list[str]:
    hh = hh.strip()
    if len(hh) != 4:
        return [hh]
    r1, s1, r2, s2 = hh[0], hh[1], hh[2], hh[3]
    primary = f"{r1}{s1}{r2}{s2}"
    alt = f"{r2}{s2}{r1}{s1}"

    # Also try class keys (AA, AKo, AKs, ...) because some solver outputs
    # are keyed by 169 hand classes rather than exact combos.
    ranks = "23456789TJQKA"
    if r1 in ranks and r2 in ranks:
        if r1 == r2:
            cls = f"{r1}{r2}"
        else:
            # canonical: higher rank first
            if ranks.index(r1) < ranks.index(r2):
                r1c, r2c, s1c, s2c = r2, r1, s2, s1
            else:
                r1c, r2c, s1c, s2c = r1, r2, s1, s2
            cls = f"{r1c}{r2c}{'s' if s1c == s2c else 'o'}"
    else:
        cls = None

    out: list[str] = []
    out.append(primary)
    if alt != primary:
        out.append(alt)
    if cls and cls not in out:
        out.append(cls)
    # Last-resort compatibility: some solver exports / range tooling collapse suitedness
    # and key all non-pairs as either XYs or XYo (or even just XY). Try nearby keys
    # after the exact combo + exact class attempt.
    if cls and len(cls) == 3:
        cls_other = cls[:-1] + ("o" if cls.endswith("s") else "s")
        if cls_other not in out:
            out.append(cls_other)
        cls_rank_only = cls[:2]
        if cls_rank_only not in out:
            out.append(cls_rank_only)
    return out


def _lookup_prob_row(strategy_block: Mapping[str, Any], hh: str) -> list[float]:
    """
    Resolve the strategy vector for ``hh`` inside ``strategy_block['strategy']``.

    If the hero combo is missing (e.g. static preflop ranges omit that hand), fall back to
    the average row among all combos of the same 169 class present in the dump, then to the
    mean across **all** rows (population policy at that node). See ``hero_strategy_row_fallback``.
    """
    inner = strategy_block.get("strategy")
    if not isinstance(inner, dict):
        raise ValueError("strategy.strategy missing")
    row = None
    for key in _hole_key_variants(hh):
        row = inner.get(key)
        if row is not None:
            break
    if row is not None:
        return [float(x) for x in row]

    want_cls = _four_char_hand_class(hh)
    if want_cls:
        cls_rows: list[list[float]] = []
        for k, v in inner.items():
            if not isinstance(k, str) or len(k.strip()) != 4:
                continue
            if _four_char_hand_class(k) != want_cls:
                continue
            if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
                cls_rows.append([float(x) for x in v])
        if cls_rows:
            _note_hero_row_fallback("class_average")
            return _avg_prob_rows(cls_rows)

    _note_hero_row_fallback("population_mean")
    return _population_mean_row(inner)


def _nearest_configured_pct(n: int, configured: list[int]) -> int:
    from solver_adapter.street_sizing import nearest_configured_pct

    return nearest_configured_pct(n, configured)


def merge_recommendation_to_configured_flop_bets(
    rec: Mapping[str, float],
    *,
    configured_pot_pcts: list[int],
) -> dict[str, float]:
    """
    Keep only configured pot-% bet buckets (plus check/fold/call/allin-style keys).
    Mass on other `bet_<pct>` branches (e.g. solver-only min bets) is merged into the
    nearest configured pot percentage.
    """
    if not configured_pot_pcts:
        raise ValueError("configured_pot_pcts must be non-empty")
    configured_set = set(configured_pot_pcts)
    out: dict[str, float] = {}
    for key, p in rec.items():
        m = _BET_KEY.match(key)
        if not m:
            out[key] = out.get(key, 0.0) + float(p)
            continue
        n = int(m.group(1))
        if n in configured_set:
            out[key] = out.get(key, 0.0) + float(p)
        else:
            tgt = _nearest_configured_pct(n, configured_pot_pcts)
            tk = f"bet_{tgt}"
            out[tk] = out.get(tk, 0.0) + float(p)
    s = sum(out.values())
    if not math.isfinite(s) or s <= 0:
        raise ValueError("merged recommendation is empty or invalid")
    out = {k: v / s for k, v in out.items()}
    return out


def _pot_after_line_tokens(
    starting_pot: float,
    tokens: list[str],
    *,
    configured_bet_pcts: list[int],
) -> float:
    """Estimate pot after a sequence of line tokens is played (both players' actions).

    Tokens use compact notation: X=check, B<pct>=bet, C=call, F=fold, R<pct>=raise.
    Bet/raise percentages are relative to the pot at the time of the action.
    """
    pot = starting_pot
    last_bet_amount = 0.0
    for tok in tokens:
        t = str(tok).strip().upper()
        if t in ("X", "CHECK"):
            continue
        if t in ("F", "FOLD"):
            break
        if t in ("C", "CALL"):
            pot += last_bet_amount
            last_bet_amount = 0.0
            continue
        if len(t) >= 2 and t[0] == "B" and t[1:].isdigit():
            pct = int(t[1:])
            bet_amount = pot * pct / 100.0
            pot += bet_amount
            last_bet_amount = bet_amount
            continue
        if len(t) >= 2 and t[0] == "R" and t[1:].isdigit():
            pct = int(t[1:])
            raise_amount = pot * pct / 100.0
            pot += raise_amount
            last_bet_amount = raise_amount
            continue
    return pot


def _hero_acts_first_on_street(*, hero_ip: bool, depth: int) -> bool:
    """Heads-up postflop: even depth = OOP to act, odd = IP."""
    oop_turn = depth % 2 == 0
    return (oop_turn and not hero_ip) or (not oop_turn and hero_ip)


def _solver_turn_river_deal_key(two: str) -> str:
    """Normalize ``Ah``/``ah`` to TexasSolver dealcard keys (e.g. ``Ah``)."""
    s = str(two).strip()
    if len(s) != 2:
        raise ValueError(f"expected 2-char board card, got {two!r}")
    r, u = s[0], s[1].lower()
    if u not in "shdc":
        raise ValueError(f"bad suit in board card {two!r}")
    if r == "t":
        r = "T"
    return f"{r.upper()}{u}"


def _descend_chance_card(node: Mapping[str, Any], card_two_chars: str) -> Mapping[str, Any]:
    dc = node.get("dealcards")
    if not isinstance(dc, dict) or not dc:
        raise ValueError(
            "expected solver chance node with dealcards (ensure dump_result includes chance nodes)"
        )
    k = _solver_turn_river_deal_key(card_two_chars)
    ch = dc.get(k)
    if not isinstance(ch, dict):
        raise KeyError(f"no dealt branch for turn/river card {k!r}")
    return ch


def _find_dealcards_subtree(
    node: Mapping[str, Any], *, max_depth: int = 24
) -> Mapping[str, Any] | None:
    """Depth-first search for the nearest ``dealcards`` chance node under ``node``."""
    if not isinstance(node, Mapping):
        return None
    if "dealcards" in node:
        return node
    if max_depth <= 0:
        return None
    ch = node.get("childrens")
    if isinstance(ch, dict):
        for v in ch.values():
            if isinstance(v, Mapping):
                found = _find_dealcards_subtree(v, max_depth=max_depth - 1)
                if found is not None:
                    return found
    dc = node.get("dealcards")
    if isinstance(dc, dict):
        for v in dc.values():
            if isinstance(v, Mapping):
                found = _find_dealcards_subtree(v, max_depth=max_depth - 1)
                if found is not None:
                    return found
    return None


def _find_chance_node_via_checks(street_root: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Walk CHECK→CHECK… from a street root to reach the ``dealcards`` chance node.

    TexasSolver prunes terminal action children (CALL/FOLD) from ``childrens`` but
    preserves CHECK branches. BET-CALL and CHECK-CHECK both end the street at the
    same chance node, so the CHECK path reaches it when CALL/FOLD edges are pruned.
    """
    cur = street_root
    for _ in range(10):
        if "dealcards" in cur:
            return cur
        ch = cur.get("childrens")
        if not isinstance(ch, dict):
            return None
        ck: str | None = None
        for k in ch:
            if str(k).upper() == "CHECK":
                ck = k
                break
        if not ck:
            return None
        nxt = ch.get(ck)
        if not isinstance(nxt, dict):
            return None
        cur = nxt
    return None


def resolve_turn_street_root_after_flop(
    result_json: Mapping[str, Any],
    *,
    board_compact: str,
    flop_line_tokens: list[str],
    hero_ip: bool,
    configured_bet_pcts: list[int],
    pot: float | None = None,
) -> Mapping[str, Any] | None:
    """
    First post-flop decision subtree for turn play.

    When the turn card is already in ``set_board`` (river solve scripts), the flop
    line ends at the turn street root with no intervening ``dealcards`` node.
  Otherwise descend the flop-ending chance node for the observed turn card.
    """
    bd = str(board_compact).strip()
    if len(bd) not in (8, 10):
        return None

    from solver_adapter.street_sizing import map_line_tokens_to_solver

    flop_solver = map_line_tokens_to_solver(flop_line_tokens, "flop")
    node_after_flop, _ = _traverse_street_tokens(
        result_json,
        flop_solver,
        hero_ip=hero_ip,
        configured_bet_pcts=configured_bet_pcts,
        pot=pot,
        street="flop",
    )

    flop_chance = resolve_chance_node_after_street(
        result_json,
        flop_line_tokens,
        hero_ip=hero_ip,
        configured_bet_pcts=configured_bet_pcts,
        pot=pot,
        street="flop",
    )
    if flop_chance is None:
        return None
    if "dealcards" in flop_chance:
        return _descend_chance_card(flop_chance, bd[6:8])
    # Turn card was in set_board: flop ends at the turn street root (no dealcards).
    ch = node_after_flop.get("childrens")
    if isinstance(ch, dict) and ch:
        return node_after_flop
    return None


def resolve_chance_node_after_street(
    street_root: Mapping[str, Any],
    tokens: list[str],
    *,
    hero_ip: bool,
    configured_bet_pcts: list[int],
    pot: float | None = None,
    street: str | None = None,
) -> Mapping[str, Any] | None:
    """
    Locate the chance node at the end of a HU street line.

    TexasSolver may omit CALL/FOLD children on terminal actions; the played line can
    stop one edge short of ``dealcards``.  Fall back to subtree search and CHECK-walking.
    """
    from solver_adapter.street_sizing import map_line_token_to_solver

    solver_toks = (
        [map_line_token_to_solver(t, street) for t in tokens]
        if street and tokens
        else list(tokens)
    )
    node_after, _ = _traverse_street_tokens(
        street_root,
        solver_toks,
        hero_ip=hero_ip,
        configured_bet_pcts=configured_bet_pcts,
        pot=pot,
        street=street,
    )
    if "dealcards" in node_after:
        return node_after
    found = _find_dealcards_subtree(node_after)
    if found is not None:
        return found
    via_checks = _find_chance_node_via_checks(street_root)
    if via_checks is not None:
        return via_checks
    return _find_dealcards_subtree(street_root)


def _traverse_street_tokens(
    node: Mapping[str, Any],
    tokens: list[str],
    *,
    hero_ip: bool,
    configured_bet_pcts: list[int],
    pot: float | None = None,
    street: str | None = None,
) -> tuple[Mapping[str, Any], Mapping[str, Any] | None]:
    """Walk one HU street line (OOP acts at depth 0). Returns (final_node, last_hero_node)."""
    from solver_adapter.street_sizing import map_line_token_to_solver

    last_hero: Mapping[str, Any] | None = None
    cur: Mapping[str, Any] = node
    depth = 0
    for tok in tokens:
        if _hero_acts_first_on_street(hero_ip=hero_ip, depth=depth):
            last_hero = cur
        ch = cur.get("childrens")
        if not isinstance(ch, dict) or not ch:
            break
        traverse_tok = map_line_token_to_solver(tok, street) if street else tok
        key = _resolve_flop_edge_key(
            cur, traverse_tok, configured_flop_bet_pcts=configured_bet_pcts, pot=pot
        )
        nxt = ch.get(key)
        if not isinstance(nxt, dict):
            break
        cur = nxt
        depth += 1
    return cur, last_hero


def _iter_hero_turns_street(
    node: Mapping[str, Any],
    tokens: list[str],
    *,
    hero_ip: bool,
    configured_bet_pcts: list[int],
    pot: float | None = None,
    street: str | None = None,
) -> Iterator[tuple[Mapping[str, Any], str, list[str]]]:
    """
    Yield ``(decision_node, hero_line_token, history_tokens)`` for each compact-line
    token that belongs to Hero on this HU street (OOP acts at depth 0).
    """
    from solver_adapter.street_sizing import map_line_token_to_solver

    cur: Mapping[str, Any] = node
    street_root = node
    for i, tok in enumerate(tokens):
        history = list(tokens[:i])
        if _hero_acts_first_on_street(hero_ip=hero_ip, depth=i):
            dec = _coalesce_hero_decision_node(
                cur,
                street_root=street_root,
                history=history,
                hero_ip=hero_ip,
                configured_bet_pcts=configured_bet_pcts,
                pot=pot,
                street=street,
                hero_token=tok,
            )
            yield dec, tok, history
        ch = cur.get("childrens")
        if not isinstance(ch, dict) or not ch:
            # Pruned CHECK/CALL shell: villain bet/raise edges live on ``street_root``.
            if history and not _hero_acts_first_on_street(hero_ip=hero_ip, depth=i):
                cur = street_root
                ch = cur.get("childrens")
            if not isinstance(ch, dict) or not ch:
                continue
        traverse_tok = map_line_token_to_solver(tok, street) if street else tok
        key = _resolve_flop_edge_key(
            cur, traverse_tok, configured_flop_bet_pcts=configured_bet_pcts, pot=pot
        )
        nxt = ch.get(key)
        if not isinstance(nxt, dict):
            continue
        cur = nxt


def _extract_merged_recommendation(
    extract_node: Mapping[str, Any],
    *,
    hero_hh: str,
    merge_cfg: list[int],
    pot: float | None = None,
) -> dict[str, float]:
    labels = _action_labels_in_strategy_order(extract_node)
    if not labels:
        raise ValueError("no strategy at resolved node for hero extraction")
    st = extract_node.get("strategy")
    chn = extract_node.get("childrens")
    matrix = st.get("strategy") if isinstance(st, dict) else None
    inner_ready = isinstance(matrix, dict) and len(matrix) > 0
    if inner_ready:
        if not isinstance(chn, dict):
            raise ValueError("no strategy at resolved node for hero extraction")
        probs = _lookup_prob_row(st, hero_hh)
        if len(labels) != len(probs):
            raise ValueError("action labels and strategy vector length mismatch at line node")
    else:
        _note_action_uniform_shell()
        u = 1.0 / len(labels)
        probs = [u] * len(labels)

    prob_sum = sum(probs)
    if abs(prob_sum - 1.0) > 0.01:
        logger.warning(
            "strategy row sum=%.4f (expected ~1.0) for %s: actions=%r probs=%r",
            prob_sum, hero_hh, labels, probs,
        )

    logger.debug(
        "raw_strategy hero=%s pot=%s actions=%r probs=%r",
        hero_hh, pot, labels, probs,
    )

    out: dict[str, float] = {}
    for label, p in zip(labels, probs):
        out[_normalize_action_label(label, pot=pot)] = p

    merged = merge_recommendation_to_configured_flop_bets(out, configured_pot_pcts=merge_cfg)

    logger.debug(
        "merged_recommendation hero=%s pre_merge=%r post_merge=%r cfg=%r",
        hero_hh, out, merged, merge_cfg,
    )

    return merged


def _solver_node_has_matrix_strategy(node: Mapping[str, Any] | None) -> bool:
    """True if the node has a non-empty ``strategy.strategy`` combo matrix (TexasSolver full dump)."""
    if not isinstance(node, Mapping):
        return False
    st = node.get("strategy")
    if not isinstance(st, dict):
        return False
    matrix = st.get("strategy")
    if not isinstance(matrix, dict) or not matrix:
        return False
    if not isinstance(node.get("childrens"), dict):
        return False
    try:
        return len(_action_labels_in_strategy_order(node)) > 0
    except ValueError:
        return False


def _solver_node_has_uniform_action_shell(node: Mapping[str, Any] | None) -> bool:
    """True if we can only use a uniform mix over ``actions`` (matrix missing or empty)."""
    if not isinstance(node, Mapping) or _solver_node_has_matrix_strategy(node):
        return False
    try:
        return len(_action_labels_in_strategy_order(node)) > 0
    except ValueError:
        return False


def _extract_merged_with_fallback(
    *,
    hero_hh: str,
    attempts: list[tuple[Mapping[str, Any] | None, list[int], float | None]],
) -> dict[str, float]:
    """
    Try (node, merge_cfg, pot) triples in order. Used when shallow dumps leave ``last_hero`` or
    ``node_after`` as empty shells without ``strategy.strategy``.

    Prefer nodes with a full strategy matrix before falling back to uniform-over-actions shells
    so a stripped ``last_hero`` does not mask an ancestor that still has combo-level strategies.
    """
    for node, merge_cfg, node_pot in attempts:
        if node is None or not _solver_node_has_matrix_strategy(node):
            continue
        try:
            return _extract_merged_recommendation(node, hero_hh=hero_hh, merge_cfg=merge_cfg, pot=node_pot)
        except (KeyError, ValueError):
            continue
    for node, merge_cfg, node_pot in attempts:
        if node is None or not _solver_node_has_uniform_action_shell(node):
            continue
        try:
            return _extract_merged_recommendation(node, hero_hh=hero_hh, merge_cfg=merge_cfg, pot=node_pot)
        except (KeyError, ValueError):
            continue
    raise ValueError(
        "no extractable strategy in solver dump for this spot "
        "(truncated JSON, empty shells along the line, or missing hero row)"
    )


def recommendation_at_solved_spot(
    result_json: Mapping[str, Any],
    *,
    hero_hh: str,
    hero_ip: bool,
    board_compact: str,
    flop_line_tokens: list[str],
    turn_line_tokens: list[str],
    river_line_tokens: list[str],
    configured_flop_bet_pcts: list[int] | None = None,
    configured_turn_bet_pcts: list[int] | None = None,
    configured_river_bet_pcts: list[int] | None = None,
    pot_bb: float | None = None,
) -> dict[str, float]:
    """
    Walk the solved tree to the decision point implied by the observed lines and board length.

    ``board_compact`` uses 6 / 8 / 10 characters for flop / through turn / through river.
    ``pot_bb`` is the pot at the start of postflop play, used to convert solver chip-amount
    action labels to pot-percentage keys.
    """
    _reset_hero_row_fallback()
    bd = str(board_compact).strip()
    c_f = configured_flop_bet_pcts if configured_flop_bet_pcts is not None else [33]
    c_t = configured_turn_bet_pcts if configured_turn_bet_pcts is not None else [75]
    c_r = configured_river_bet_pcts if configured_river_bet_pcts is not None else [75, 125]

    flop_pot = pot_bb
    turn_pot = (
        _pot_after_line_tokens(flop_pot, flop_line_tokens, configured_bet_pcts=c_f)
        if flop_pot is not None
        else None
    )
    river_pot = (
        _pot_after_line_tokens(turn_pot, turn_line_tokens, configured_bet_pcts=c_t)
        if turn_pot is not None
        else None
    )

    if len(bd) == 6:
        if flop_line_tokens:
            return recommendation_at_flop_line(
                result_json,
                flop_line_tokens,
                hero_hh=hero_hh,
                hero_ip=hero_ip,
                configured_flop_bet_pcts=c_f,
                pot=flop_pot,
            )
        return recommendation_at_flop_pseudo_root(
            result_json,
            hero_hh=hero_hh,
            hero_ip=hero_ip,
            configured_flop_bet_pcts=c_f,
            pot=flop_pot,
        )

    if len(bd) not in (8, 10):
        raise ValueError(f"board_compact must have length 6, 8, or 10, got {len(bd)}")

    node_after_flop, last_hero_flop = _traverse_street_tokens(
        result_json,
        flop_line_tokens,
        hero_ip=hero_ip,
        configured_bet_pcts=c_f,
        pot=flop_pot,
        street="flop",
    )
    flop_chance = resolve_chance_node_after_street(
        result_json,
        flop_line_tokens,
        hero_ip=hero_ip,
        configured_bet_pcts=c_f,
        pot=flop_pot,
        street="flop",
    )
    if flop_chance is None:
        dec_flop: Mapping[str, Any] | None = None
        try:
            dec_flop = _hero_decision_node(result_json, hero_ip=hero_ip)
        except ValueError:
            pass
        return _extract_merged_with_fallback(
            hero_hh=hero_hh,
            attempts=[
                (last_hero_flop, c_f, flop_pot),
                (node_after_flop, c_f, flop_pot),
                (dec_flop, c_f, flop_pot),
                (result_json, c_f, flop_pot),
            ],
        )

    n_turn = _descend_chance_card(flop_chance, bd[6:8])

    if len(bd) == 8:
        if not turn_line_tokens:
            dec: Mapping[str, Any] | None = None
            try:
                dec = _hero_decision_node(n_turn, hero_ip=hero_ip)
            except ValueError:
                pass
            return _extract_merged_with_fallback(
                hero_hh=hero_hh,
                attempts=[
                    (dec, c_t, turn_pot),
                    (n_turn, c_t, turn_pot),
                    (last_hero_flop, c_f, flop_pot),
                    (node_after_flop, c_f, flop_pot),
                ],
            )
        node_after_turn, last_hero_turn = _traverse_street_tokens(
            n_turn,
            turn_line_tokens,
            hero_ip=hero_ip,
            configured_bet_pcts=c_t,
            pot=turn_pot,
            street="turn",
        )
        return _extract_merged_with_fallback(
            hero_hh=hero_hh,
            attempts=[
                (last_hero_turn, c_t, turn_pot),
                (node_after_turn, c_t, turn_pot),
                (n_turn, c_t, turn_pot),
                (last_hero_flop, c_f, flop_pot),
                (node_after_flop, c_f, flop_pot),
            ],
        )

    node_after_turn, last_hero_turn = _traverse_street_tokens(
        n_turn,
        turn_line_tokens,
        hero_ip=hero_ip,
        configured_bet_pcts=c_t,
        pot=turn_pot,
        street="turn",
    )
    turn_chance = resolve_chance_node_after_street(
        n_turn,
        turn_line_tokens,
        hero_ip=hero_ip,
        configured_bet_pcts=c_t,
        pot=turn_pot,
        street="turn",
    )
    if turn_chance is None:
        dec_t: Mapping[str, Any] | None = None
        try:
            dec_t = _hero_decision_node(n_turn, hero_ip=hero_ip)
        except ValueError:
            pass
        return _extract_merged_with_fallback(
            hero_hh=hero_hh,
            attempts=[
                (last_hero_turn, c_t, turn_pot),
                (node_after_turn, c_t, turn_pot),
                (dec_t, c_t, turn_pot),
                (n_turn, c_t, turn_pot),
                (last_hero_flop, c_f, flop_pot),
                (node_after_flop, c_f, flop_pot),
            ],
        )
    n_river = _descend_chance_card(turn_chance, bd[8:10])
    if not river_line_tokens:
        dec_r: Mapping[str, Any] | None = None
        try:
            dec_r = _hero_decision_node(n_river, hero_ip=hero_ip)
        except ValueError:
            pass
        return _extract_merged_with_fallback(
            hero_hh=hero_hh,
            attempts=[
                (dec_r, c_r, river_pot),
                (n_river, c_r, river_pot),
                (node_after_turn, c_t, turn_pot),
                (n_turn, c_t, turn_pot),
                (last_hero_flop, c_f, flop_pot),
                (node_after_flop, c_f, flop_pot),
            ],
        )
    node_after_river, last_hero_river = _traverse_street_tokens(
        n_river,
        river_line_tokens,
        hero_ip=hero_ip,
        configured_bet_pcts=c_r,
        pot=river_pot,
        street="river",
    )
    return _extract_merged_with_fallback(
        hero_hh=hero_hh,
        attempts=[
            (last_hero_river, c_r, river_pot),
            (node_after_river, c_r, river_pot),
            (n_river, c_r, river_pot),
            (node_after_turn, c_t, turn_pot),
            (n_turn, c_t, turn_pot),
            (last_hero_flop, c_f, flop_pot),
            (node_after_flop, c_f, flop_pot),
        ],
    )


def _hero_acts_first_on_flop(*, hero_ip: bool, depth: int) -> bool:
    """HU flop: even depth = OOP to act, odd = IP."""
    return _hero_acts_first_on_street(hero_ip=hero_ip, depth=depth)


def _bet_pct_from_label(label: str, *, pot: float | None = None) -> int | None:
    """Extract pot-percentage from a solver action label like ``BET 3.000000``.

    When *pot* is given, the numeric value is treated as a chip amount and
    converted to a pot percentage.  Without pot, the raw numeric value is used
    (legacy fallback — only correct when the solver already outputs percentages).
    """
    m = _BET_LABEL.match(str(label).strip())
    if m:
        v = float(m.group(1))
        if pot is not None and pot > 0:
            return int(round(v / pot * 100))
        return int(round(v)) if abs(v - round(v)) < 1e-6 else int(v)
    m2 = _RAISE_LABEL.match(str(label).strip())
    if m2:
        v = float(m2.group(1))
        if pot is not None and pot > 0:
            return int(round(v / pot * 100))
        return int(round(v)) if abs(v - round(v)) < 1e-6 else int(v)
    return None


def _pick_nearest_bet_child_key(
    node: Mapping[str, Any],
    *,
    want_pct: int,
    configured_flop_bet_pcts: list[int],
    pot: float | None = None,
) -> str:
    labels = _action_labels_in_strategy_order(node)
    ch = node.get("childrens")
    if not isinstance(ch, dict):
        raise ValueError("node missing childrens")
    best_key: str | None = None
    best_score: tuple[int, int, str] | None = None
    for lab in labels:
        pct = _bet_pct_from_label(lab, pot=pot)
        if pct is None:
            continue
        k = _find_child_key(ch, lab)
        if k is None:
            continue
        d_line = abs(pct - want_pct)
        cfg = (
            _nearest_configured_pct(pct, configured_flop_bet_pcts)
            if configured_flop_bet_pcts
            else pct
        )
        d_cfg = abs(cfg - want_pct)
        score = (d_line, d_cfg, k)
        if best_score is None or score[:2] < best_score[:2]:
            best_score = score
            best_key = k
    if best_key is None:
        raise KeyError(f"no BET/RAISE edge matching {want_pct}% in solver node")
    return best_key


def _resolve_flop_edge_key(
    node: Mapping[str, Any],
    token: str,
    *,
    configured_flop_bet_pcts: list[int],
    pot: float | None = None,
) -> str:
    t = str(token).strip()
    up = t.upper()
    ch = node.get("childrens")
    if not isinstance(ch, dict) or not ch:
        raise ValueError("cannot traverse: missing or empty childrens")
    if up in ("X", "CHECK"):
        k = _find_child_key(ch, "CHECK")
        if not k:
            return "__MISSING_CHECK__"
        return k
    if up in ("F", "FOLD"):
        k = _find_child_key(ch, "FOLD")
        if not k:
            return "__MISSING_FOLD__"
        return k
    if up in ("C", "CALL"):
        k = _find_child_key(ch, "CALL")
        if not k:
            return "__MISSING_CALL__"
        return k
    if len(t) >= 2 and t[0] in ("B", "b") and t[1:].isdigit():
        want = int(t[1:])
        return _pick_nearest_bet_child_key(
            node, want_pct=want, configured_flop_bet_pcts=configured_flop_bet_pcts, pot=pot
        )
    if len(t) >= 2 and t[0] in ("R", "r") and t[1:].isdigit():
        want = int(t[1:])
        labels = _action_labels_in_strategy_order(node)
        ch = node.get("childrens")
        for lab in labels:
            pct = _bet_pct_from_label(lab, pot=pot)
            if pct is not None and abs(pct - want) <= min(100, max(1, want // 10)):
                k = _find_child_key(ch, lab)
                if k:
                    return k
        return _pick_nearest_bet_child_key(
            node, want_pct=want, configured_flop_bet_pcts=configured_flop_bet_pcts, pot=pot
        )
    raise ValueError(f"unsupported flop line token: {token!r}")


def recommendation_at_flop_line(
    result_json: Mapping[str, Any],
    flop_line_tokens: list[str],
    *,
    hero_hh: str,
    hero_ip: bool,
    configured_flop_bet_pcts: list[int] | None = None,
    pot: float | None = None,
) -> dict[str, float]:
    """
    Walk the observed flop line (OOP acts first) and return hero's strategy at the
    last decision node hero reaches along that path.
    """
    _reset_hero_row_fallback()
    cfg = configured_flop_bet_pcts
    if cfg is None:
        cfg = [33]
    if not flop_line_tokens:
        return recommendation_at_flop_pseudo_root(
            result_json,
            hero_hh=hero_hh,
            hero_ip=hero_ip,
            configured_flop_bet_pcts=cfg,
            pot=pot,
        )

    node_after, last_hero = _traverse_street_tokens(
        result_json,
        flop_line_tokens,
        hero_ip=hero_ip,
        configured_bet_pcts=cfg,
        pot=pot,
    )
    extract_node = last_hero if last_hero is not None else node_after
    return _extract_merged_recommendation(extract_node, hero_hh=hero_hh, merge_cfg=cfg, pot=pot)


def recommendation_at_flop_pseudo_root(
    result_json: Mapping[str, Any],
    *,
    hero_hh: str,
    hero_ip: bool,
    configured_flop_bet_pcts: list[int] | None = None,
    pot: float | None = None,
) -> dict[str, float]:
    """
    Strategy at flop 'product root': OOP first node, or CHECK→IP node when hero is IP.

    When ``configured_flop_bet_pcts`` is set, only those pot-% bet sizes are reported;
    other solver bet branches are merged into the nearest configured size.
    """
    _reset_hero_row_fallback()
    node = _hero_decision_node(result_json, hero_ip=hero_ip)
    ch = node.get("childrens")
    st = node.get("strategy")
    if not isinstance(ch, dict) or not isinstance(st, dict):
        raise ValueError("decision node missing childrens or strategy")
    labels = _action_labels_in_strategy_order(node)
    probs = _lookup_prob_row(st, hero_hh)
    if len(labels) != len(probs):
        raise ValueError("action labels and strategy vector length mismatch")
    out: dict[str, float] = {}
    for label, p in zip(labels, probs):
        out[_normalize_action_label(label, pot=pot)] = p
    if configured_flop_bet_pcts is not None:
        out = merge_recommendation_to_configured_flop_bets(out, configured_pot_pcts=configured_flop_bet_pcts)
    return out


def _normalize_action_label(edge: str, *, pot: float | None = None) -> str:
    """Convert solver action label to a canonical key.

    When *pot* is provided, BET/RAISE chip amounts are converted to pot
    percentages (e.g. ``BET 3.0`` with pot=4 becomes ``bet_75``).  Without
    pot the raw numeric value is used (legacy/fallback).
    """
    s = str(edge).strip()
    if s.casefold() == "check":
        return "check"
    if s.casefold() == "fold":
        return "fold"
    if s.casefold() == "call":
        return "call"
    m = _BET_LABEL.match(s)
    if m:
        v = float(m.group(1))
        if pot is not None and pot > 0:
            pct = int(round(v / pot * 100))
        else:
            pct = int(round(v)) if abs(v - round(v)) < 1e-6 else int(v)
        return f"bet_{pct}"
    m2 = _RAISE_LABEL.match(s)
    if m2:
        v = float(m2.group(1))
        if pot is not None and pot > 0:
            pct = int(round(v / pot * 100))
        else:
            pct = int(round(v)) if abs(v - round(v)) < 1e-6 else int(v)
        return f"raise_{pct}"
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return cleaned or "action"


def assert_probs_approx_closed(rec: Mapping[str, float], *, tol: float = 1e-5) -> None:
    s = sum(rec.values())
    if not math.isfinite(s) or abs(s - 1.0) > tol:
        raise ValueError(f"action probabilities sum to {s}, expected ~1")


def diagnose_strategy_at_node(
    node: Mapping[str, Any],
    *,
    hero_hh: str,
    pot: float | None = None,
    configured_pot_pcts: list[int] | None = None,
) -> dict[str, Any]:
    """
    Diagnostic tool: extract and return the raw strategy data for a specific combo
    at a given solver node, including all intermediate representations.

    Returns a dict with keys:
      - hero_hand: the requested combo
      - actions: raw action labels from the solver
      - matched_key: which key variant resolved in strategy.strategy
      - raw_probs: the raw probability vector
      - raw_evs: EV vector if available
      - pot_used: pot value used for chip→pct conversion
      - normalized_labels: action labels after pot-based normalization
      - pre_merge: dict before configured-size merge
      - post_merge: dict after merge (if configured_pot_pcts provided)
    """
    labels = _action_labels_in_strategy_order(node)
    st = node.get("strategy")
    result: dict[str, Any] = {
        "hero_hand": hero_hh,
        "actions": labels,
        "matched_key": None,
        "raw_probs": None,
        "raw_evs": None,
        "pot_used": pot,
        "normalized_labels": [_normalize_action_label(lab, pot=pot) for lab in labels],
        "pre_merge": None,
        "post_merge": None,
    }

    if not isinstance(st, dict):
        return result
    inner = st.get("strategy")
    if not isinstance(inner, dict) or not inner:
        return result

    matched_key = None
    for key in _hole_key_variants(hero_hh):
        if key in inner:
            matched_key = key
            break
    result["matched_key"] = matched_key

    probs = _lookup_prob_row(st, hero_hh)
    result["raw_probs"] = probs

    evs_block = st.get("evs")
    if isinstance(evs_block, dict):
        ev_inner = evs_block.get("evs") if isinstance(evs_block.get("evs"), dict) else evs_block
        for key in _hole_key_variants(hero_hh):
            ev_row = ev_inner.get(key) if isinstance(ev_inner, dict) else None
            if ev_row is not None:
                result["raw_evs"] = [float(x) for x in ev_row]
                break

    pre_merge: dict[str, float] = {}
    for label, p in zip(labels, probs):
        nk = _normalize_action_label(label, pot=pot)
        pre_merge[nk] = pre_merge.get(nk, 0.0) + p
    result["pre_merge"] = pre_merge

    if configured_pot_pcts:
        result["post_merge"] = merge_recommendation_to_configured_flop_bets(
            pre_merge, configured_pot_pcts=configured_pot_pcts
        )

    return result
