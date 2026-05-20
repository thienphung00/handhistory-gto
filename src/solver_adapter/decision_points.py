from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Any, Mapping

from solver_adapter.scenario import Scenario
from solver_adapter.street_sizing import map_line_tokens_to_solver, sized_action_fields
from solver_adapter.strategy_extract import (
    _BET_KEY,
    _action_labels_in_strategy_order,
    _avg_prob_rows,
    _descend_chance_card,
    _four_char_hand_class,
    _hero_acts_first_on_street,
    _hero_decision_node,
    _hole_key_variants,
    _iter_hero_turns_street,
    _nearest_configured_pct,
    _normalize_action_label,
    _note_action_uniform_shell,
    _pot_after_line_tokens,
    _reset_hero_row_fallback,
    _traverse_street_tokens,
    action_uniform_shell_fallback,
    hero_strategy_row_fallback,
    resolve_chance_node_after_street,
    resolve_turn_street_root_after_flop,
    _lookup_prob_row,
)

_LINE_B = re.compile(r"^B(\d+)$", re.IGNORECASE)
_LINE_R = re.compile(r"^R(\d+)$", re.IGNORECASE)
_HERO_BET_TOKEN = re.compile(r"^bet_(\d+)$", re.IGNORECASE)
_HERO_RAISE_TOKEN = re.compile(r"^raise_(\d+)", re.IGNORECASE)

_TERMINAL_TOKENS = frozenset({"C", "CALL", "F", "FOLD"})


def _round3(x: float | None) -> float | None:
    if x is None:
        return None
    return round(float(x), 3)


def _line_token_to_villain_label(tok: str | None) -> str | None:
    if tok is None:
        return None
    t = str(tok).strip()
    if not t:
        return None
    u = t.upper()
    if u in ("X", "CHECK"):
        return "check"
    if u in ("C", "CALL"):
        return "call"
    if u in ("F", "FOLD"):
        return "fold"
    m = _LINE_B.match(t)
    if m:
        return f"bet_{int(m.group(1))}"
    m2 = _LINE_R.match(t)
    if m2:
        return f"raise_{int(m2.group(1))}"
    return t.lower()


def _line_token_to_hero_match_keys(tok: str) -> list[str]:
    """
    Map compact line token(s) to keys that may appear in merged recommendation dicts.
    """
    t = str(tok).strip()
    u = t.upper()
    if u in ("X", "CHECK"):
        return ["check"]
    if u in ("C", "CALL"):
        return ["call"]
    if u in ("F", "FOLD"):
        return ["fold"]
    m = _LINE_B.match(t)
    if m:
        n = int(m.group(1))
        return [f"bet_{n}"]
    m2 = _LINE_R.match(t)
    if m2:
        n = int(m2.group(1))
        return [f"raise_{n}", f"raise_{n}_000000"]
    return [t.lower()]


def _match_hero_key(merged: Mapping[str, float], tok: str) -> str | None:
    for k in _line_token_to_hero_match_keys(tok):
        if k in merged:
            return k
    for k in merged:
        if k.startswith("raise_") and _LINE_R.match(tok):
            n = int(_LINE_R.match(tok).group(1))
            if f"_{n}" in k or k.startswith(f"raise_{n}"):
                return k
    return None


def _merge_freq_and_ev(
    raw_freq: Mapping[str, float],
    raw_ev: Mapping[str, float | None] | None,
    *,
    configured_pot_pcts: list[int],
) -> tuple[dict[str, float], dict[str, float | None]]:
    """
    Apply the same bet-bucket merge as ``merge_recommendation_to_configured_flop_bets``,
    carrying per-key EV (weighted by probability mass); EV for a merged bucket is ``None``
    if any contributing mass had unknown EV.
    """
    if not configured_pot_pcts:
        raise ValueError("configured_pot_pcts must be non-empty")
    configured_set = set(configured_pot_pcts)
    acc_f: dict[str, float] = defaultdict(float)
    acc_pe: dict[str, float] = defaultdict(float)
    bad: set[str] = set()

    def tgt_for_key(key: str) -> str:
        m = _BET_KEY.match(key)
        if not m:
            return key
        n = int(m.group(1))
        if n in configured_set:
            return key
        tgt = _nearest_configured_pct(n, configured_pot_pcts)
        return f"bet_{tgt}"

    for key, p in raw_freq.items():
        if not math.isfinite(p) or p <= 0:
            continue
        tk = tgt_for_key(key)
        acc_f[tk] += float(p)
        ev = raw_ev.get(key) if raw_ev is not None else None
        if ev is None or not math.isfinite(float(ev)):
            bad.add(tk)
        else:
            acc_pe[tk] += float(p) * float(ev)

    s = sum(acc_f.values())
    if not math.isfinite(s) or s <= 0:
        raise ValueError("merged recommendation is empty or invalid")
    out_f = {k: v / s for k, v in acc_f.items()}
    out_e: dict[str, float | None] = {}
    for k, f in out_f.items():
        if k in bad:
            out_e[k] = None
        else:
            denom = acc_f[k]
            out_e[k] = (acc_pe[k] / denom) if denom > 0 else None
    return out_f, out_e


def _round_freq(f: float) -> float:
    return round(float(f), 3)


def _rec_key_to_output_entry_no_ev(key: str, freq: float) -> dict[str, Any]:
    m = _BET_KEY.match(key)
    if m:
        return {"action": "bet", "sizing_pct": int(m.group(1)), "freq": _round_freq(freq)}
    if key.startswith("raise_"):
        parts = key.split("_")
        pct = None
        for p in parts[1:]:
            if p.isdigit():
                pct = int(p)
                break
        entry: dict[str, Any] = {"action": "raise", "freq": _round_freq(freq)}
        if pct is not None:
            entry["sizing_pct"] = pct
        return entry
    return {"action": key, "freq": _round_freq(freq)}


def compute_range_frequency(
    strategy_block: Mapping[str, Any],
    pot: float | None = None,
    *,
    merge_cfg: list[int],
) -> list[dict[str, Any]]:
    """
    Aggregate action frequencies across **all** available combo rows in the solver matrix.

    Uses the same action normalization and bet-size bucket merging as the per-hand
    ``recommendation`` computation, but returns entries without EV values.
    """
    if not merge_cfg:
        raise ValueError("merge_cfg must be non-empty")

    labels = _action_labels_in_strategy_order(strategy_block)
    st = strategy_block.get("strategy")
    if not isinstance(st, dict):
        st = {}
    matrix = st.get("strategy") if isinstance(st, dict) else None

    rows: list[list[float]] = []
    if isinstance(matrix, dict) and matrix:
        for v in matrix.values():
            if not (isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v)):
                continue
            if len(v) != len(labels):
                continue
            rows.append([float(x) for x in v])

    # If there is no matrix at this node (uniform shell), fall back to the same
    # uniform-over-actions behavior used by extract_decision_point.
    if not rows:
        u = 1.0 / len(labels) if labels else 0.0
        rows = [[u] * len(labels)] if labels else []

    acc: dict[str, float] = defaultdict(float)
    n_valid = 0
    for probs in rows:
        raw_freq: dict[str, float] = defaultdict(float)
        for i, lab in enumerate(labels):
            nk = _normalize_action_label(lab, pot=pot)
            p = float(probs[i])
            if not math.isfinite(p) or p <= 0:
                continue
            raw_freq[nk] += p
        if not raw_freq:
            continue
        merged_f, _ = _merge_freq_and_ev(raw_freq, None, configured_pot_pcts=merge_cfg)
        for k, v in merged_f.items():
            acc[k] += float(v)
        n_valid += 1

    if n_valid <= 0:
        return []

    avg = {k: v / n_valid for k, v in acc.items()}
    s = sum(avg.values())
    if not math.isfinite(s) or s <= 0:
        return []
    norm = {k: v / s for k, v in avg.items()}

    out: list[dict[str, Any]] = []
    for k in sorted(norm.keys(), key=lambda x: (0 if x in ("fold", "check", "call") else 1, x)):
        out.append(_rec_key_to_output_entry_no_ev(k, norm[k]))
    return out


def _rec_key_to_output_entry(key: str, freq: float, ev: float | None) -> dict[str, Any]:
    m = _BET_KEY.match(key)
    if m:
        out: dict[str, Any] = {"action": "bet", "sizing_pct": int(m.group(1)), "freq": _round_freq(freq)}
        out["ev"] = _round3(float(ev)) if ev is not None and math.isfinite(float(ev)) else None
        return out
    if key.startswith("raise_"):
        parts = key.split("_")
        pct = None
        for p in parts[1:]:
            if p.isdigit():
                pct = int(p)
                break
        entry: dict[str, Any] = {"action": "raise", "freq": _round_freq(freq)}
        if pct is not None:
            entry["sizing_pct"] = pct
        entry["ev"] = _round3(float(ev)) if ev is not None and math.isfinite(float(ev)) else None
        return entry
    ev_out = _round3(float(ev)) if ev is not None and math.isfinite(float(ev)) else None
    entry2: dict[str, Any] = {"action": key, "freq": _round_freq(freq), "ev": ev_out}
    return entry2


def _rec_entry_display_action(entry: Mapping[str, Any]) -> str:
    """Display label consistent with ``hero_action_taken`` (e.g. ``bet_33``, ``raise_100``)."""
    a = str(entry.get("action", "")).lower()
    if a in ("check", "call", "fold"):
        return a
    if a == "bet":
        sp = entry.get("sizing_pct")
        return f"bet_{int(sp)}" if sp is not None else "bet"
    if a == "raise":
        sp = entry.get("sizing_pct")
        return f"raise_{int(sp)}" if sp is not None else "raise"
    return a


def _match_recommendation_entry_for_hero(
    recommendation: list[Mapping[str, Any]],
    hero_action_taken: str | None,
) -> Mapping[str, Any] | None:
    if not hero_action_taken or not str(hero_action_taken).strip():
        return None
    h = str(hero_action_taken).strip()
    hl = h.lower()

    m_b = _HERO_BET_TOKEN.match(h)
    if m_b:
        want = int(m_b.group(1))
        for e in recommendation:
            if str(e.get("action", "")).lower() == "bet" and int(e.get("sizing_pct") or -1) == want:
                return e
        return None

    m_r = _HERO_RAISE_TOKEN.match(h)
    if m_r:
        want = int(m_r.group(1))
        for e in recommendation:
            if str(e.get("action", "")).lower() == "raise" and int(e.get("sizing_pct") or -1) == want:
                return e
        return None

    if hl in ("check", "call", "fold"):
        for e in recommendation:
            if str(e.get("action", "")).lower() == hl:
                return e
        return None

    if hl == "bet":
        bets = [e for e in recommendation if str(e.get("action", "")).lower() == "bet"]
        if len(bets) == 1:
            return bets[0]
        return None

    if hl == "raise":
        raises = [e for e in recommendation if str(e.get("action", "")).lower() == "raise"]
        if len(raises) == 1:
            return raises[0]
        return None

    return None


def compute_decision_evs(
    recommendation: list[Mapping[str, Any]],
    hero_action_taken: str | None,
) -> dict[str, Any]:
    """
    Per-action EV summary: best line, hero line, and EV loss (``best - hero``), all at 3 dp.
    Ignores recommendation rows with unknown EV when picking ``best_action``.
    """
    best_idx: int | None = None
    best_ev: float | None = None
    for i, e in enumerate(recommendation):
        ev_raw = e.get("ev")
        if ev_raw is None:
            continue
        try:
            v = float(ev_raw)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(v):
            continue
        if best_ev is None or v > best_ev + 1e-12:
            best_ev = v
            best_idx = i

    if best_idx is None or best_ev is None:
        return {
            "best_action": None,
            "best_action_ev": None,
            "hero_action_ev": None,
            "ev_loss": None,
        }

    best_entry = recommendation[best_idx]
    best_action = _rec_entry_display_action(best_entry)
    best_action_ev = _round3(best_ev)

    hero_entry = _match_recommendation_entry_for_hero(list(recommendation), hero_action_taken)
    if hero_entry is None:
        return {
            "best_action": best_action,
            "best_action_ev": best_action_ev,
            "hero_action_ev": None,
            "ev_loss": None,
        }

    h_ev_raw = hero_entry.get("ev")
    if h_ev_raw is None:
        return {
            "best_action": best_action,
            "best_action_ev": best_action_ev,
            "hero_action_ev": None,
            "ev_loss": None,
        }
    try:
        h_ev = float(h_ev_raw)
    except (TypeError, ValueError):
        return {
            "best_action": best_action,
            "best_action_ev": best_action_ev,
            "hero_action_ev": None,
            "ev_loss": None,
        }
    if not math.isfinite(h_ev):
        return {
            "best_action": best_action,
            "best_action_ev": best_action_ev,
            "hero_action_ev": None,
            "ev_loss": None,
        }

    hero_action_ev = _round3(h_ev)
    ev_loss = _round3(best_ev - h_ev)
    return {
        "best_action": best_action,
        "best_action_ev": best_action_ev,
        "hero_action_ev": hero_action_ev,
        "ev_loss": ev_loss,
    }


def build_decision_point(
    *,
    street: str,
    decision_index: int,
    node_path: str,
    history_tokens: list[str],
    board: str,
    hero_action_taken: str | None,
    villain_last_action: str | None,
    observed_bet_pct: int | None = None,
    solver_bet_pct: int | None = None,
    recommendation: list[dict[str, Any]],
    range_frequency: list[dict[str, Any]],
    fallback: Mapping[str, Any],
    solve_node: str,
    best_action: str | None,
    best_action_ev: float | None,
    hero_action_ev: float | None,
    ev_loss: float | None,
) -> dict[str, Any]:
    """Slim ``decision_points`` row: node-local fields only (no duplicated root metadata)."""
    out: dict[str, Any] = {
        "street": street,
        "decision_index": int(decision_index),
        "node_path": node_path,
        "history_tokens": list(history_tokens),
        "board": board,
        "hero_action_taken": hero_action_taken,
        "villain_last_action": villain_last_action,
        "best_action": best_action,
        "best_action_ev": best_action_ev,
        "hero_action_ev": hero_action_ev,
        "ev_loss": ev_loss,
        "recommendation": recommendation,
        "range_frequency": range_frequency,
        "fallback": dict(fallback),
        "solve_node": solve_node,
    }
    if observed_bet_pct is not None:
        out["observed_bet_pct"] = observed_bet_pct
    if solver_bet_pct is not None:
        out["solver_bet_pct"] = solver_bet_pct
    return out


def _lookup_ev_row_optional(
    strategy_block: Mapping[str, Any], hh: str
) -> list[float] | None:
    """Resolve the EV vector for ``hh``, mirroring ``_lookup_prob_row`` fallbacks.

    Tries exact combo keys first, then class-average across same-class combos,
    then population-mean across all combos in the EV matrix.
    """
    evs_block = strategy_block.get("evs")
    if not isinstance(evs_block, dict):
        return None
    inner = evs_block.get("evs")
    if not isinstance(inner, dict):
        inner = evs_block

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
            return _avg_prob_rows(cls_rows)

    all_rows: list[list[float]] = []
    for v in inner.values():
        if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
            all_rows.append([float(x) for x in v])
    if all_rows:
        return _avg_prob_rows(all_rows)

    return None


def extract_decision_point(
    *,
    node: Mapping[str, Any],
    hero_hand: str,
    hero_action_taken: str | None,
    street: str,
    decision_index: int,
    node_path: str,
    history_tokens: list[str],
    board: str,
    villain_last_action: str | None,
    merge_cfg: list[int],
    solve_node: str,
    pot: float | None = None,
    observed_token: str | None = None,
) -> dict[str, Any]:
    """
    Build one ``decision_points`` entry: mixed strategy as a list with optional per-action EVs.
    """
    _reset_hero_row_fallback()
    labels = _action_labels_in_strategy_order(node)
    st = node.get("strategy")
    if not isinstance(st, dict):
        st = {}

    matrix = st.get("strategy") if isinstance(st, dict) else None
    inner_ready = isinstance(matrix, dict) and len(matrix) > 0
    uniform = False
    if inner_ready and isinstance(node.get("childrens"), dict):
        probs = _lookup_prob_row(st, hero_hand)
        if len(labels) != len(probs):
            raise ValueError("action labels and strategy vector length mismatch")
    else:
        uniform = True
        _note_action_uniform_shell()
        u = 1.0 / len(labels)
        probs = [u] * len(labels)

    ev_row: list[float] | None = None
    if inner_ready:
        ev_row = _lookup_ev_row_optional(st, hero_hand)
        if ev_row is None and isinstance(node.get("evs"), dict):
            ev_row = _lookup_ev_row_optional({"evs": node["evs"]}, hero_hand)
    if ev_row is not None and len(ev_row) != len(labels):
        ev_row = None

    raw_freq: dict[str, float] = defaultdict(float)
    raw_ev_num: dict[str, float] = defaultdict(float)
    raw_ev_den: dict[str, float] = defaultdict(float)
    raw_ev_bad: set[str] = set()
    for i, lab in enumerate(labels):
        nk = _normalize_action_label(lab, pot=pot)
        p = float(probs[i])
        raw_freq[nk] += p
        ev_i = ev_row[i] if ev_row is not None else None
        if ev_i is None or not math.isfinite(float(ev_i)):
            raw_ev_bad.add(nk)
        else:
            raw_ev_num[nk] += p * float(ev_i)
            raw_ev_den[nk] += p

    raw_ev_map: dict[str, float | None] = {}
    for nk in raw_freq:
        if nk in raw_ev_bad:
            raw_ev_map[nk] = None
        elif raw_ev_den.get(nk, 0) > 0:
            raw_ev_map[nk] = raw_ev_num[nk] / raw_ev_den[nk]
        else:
            raw_ev_map[nk] = None

    merged_f, merged_e2 = _merge_freq_and_ev(dict(raw_freq), raw_ev_map, configured_pot_pcts=merge_cfg)

    rec_list: list[dict[str, Any]] = []
    for k in sorted(merged_f.keys(), key=lambda x: (0 if x in ("fold", "check", "call") else 1, x)):
        rec_list.append(_rec_key_to_output_entry(k, merged_f[k], merged_e2.get(k)))

    range_frequency = compute_range_frequency(node, pot=pot, merge_cfg=merge_cfg)

    def _match_key_to_display(mk: str) -> str:
        m = _BET_KEY.match(mk)
        if m:
            return f"bet_{int(m.group(1))}"
        if mk.startswith("raise"):
            return mk
        return mk

    sized = sized_action_fields(observed_token or hero_action_taken or "", street)
    obs_pct = sized.get("observed_bet_pct")
    solver_pct = sized.get("solver_bet_pct")
    solver_label = sized.get("hero_action_label")

    hero_out: str | None = None
    match_tok = str(solver_label or hero_action_taken or "")
    if match_tok:
        hk = _match_hero_key(merged_f, match_tok)
        if hk is None:
            hk0 = _line_token_to_hero_match_keys(match_tok)[0]
            if hk0 in merged_f:
                hk = hk0
        hero_out = _match_key_to_display(hk) if hk else (str(solver_label) if solver_label else None)
    if hero_out is None:
        raw_tok = str(observed_token or hero_action_taken or "").strip().upper()
        if raw_tok in ("X", "CHECK"):
            hero_out = "check"
        elif raw_tok in ("C", "CALL"):
            hero_out = "call"
        elif raw_tok in ("F", "FOLD"):
            hero_out = "fold"

    evs = compute_decision_evs(rec_list, hero_out)

    hrf = hero_strategy_row_fallback()
    fb = {
        "hero_row": hrf,
        "uniform_action": bool(uniform or action_uniform_shell_fallback()),
    }
    return build_decision_point(
        street=street,
        decision_index=decision_index,
        node_path=node_path,
        history_tokens=history_tokens,
        board=board,
        hero_action_taken=hero_out,
        villain_last_action=villain_last_action,
        observed_bet_pct=obs_pct if isinstance(obs_pct, int) else None,
        solver_bet_pct=solver_pct if isinstance(solver_pct, int) else None,
        recommendation=rec_list,
        range_frequency=range_frequency,
        fallback=fb,
        solve_node=solve_node,
        best_action=evs["best_action"],
        best_action_ev=evs["best_action_ev"],
        hero_action_ev=evs["hero_action_ev"],
        ev_loss=evs["ev_loss"],
    )


def build_decision_summary(decision_points: list[Mapping[str, Any]]) -> dict[str, Any]:
    n = len(decision_points)
    if n == 0:
        return {
            "num_decision_points": 0,
            "total_ev_loss": 0.0,
            "largest_ev_loss": 0.0,
            "largest_ev_loss_street": None,
        }
    losses: list[tuple[float, str | None]] = []
    total = 0.0
    for d in decision_points:
        el = d.get("ev_loss")
        if el is not None:
            v = float(el)
            total += v
            losses.append((v, str(d.get("street")) if d.get("street") is not None else None))
    largest = max((x[0] for x in losses), default=0.0)
    street_max = None
    for v, s in losses:
        if v == largest:
            street_max = s
            break
    return {
        "num_decision_points": n,
        "total_ev_loss": round(total, 3),
        "largest_ev_loss": round(largest, 3),
        "largest_ev_loss_street": street_max,
    }


def _street_node_tag(street: str, line_used: bool) -> str:
    if street == "flop":
        return "flop_traversal" if line_used else "flop_root"
    if street == "turn":
        return "turn_traversal" if line_used else "turn_root"
    return "river_traversal" if line_used else "river_root"


def _append_street_points(
    out: list[dict[str, Any]],
    *,
    street: str,
    street_root: Mapping[str, Any],
    tokens: list[str],
    hero_ip: bool,
    hero_hh: str,
    board: str,
    merge_cfg: list[int],
    decision_counter: list[int],
    pot: float | None = None,
) -> None:
    tag = _street_node_tag(street, bool(tokens))

    if not tokens:
        return

    from solver_adapter.street_sizing import map_line_token_to_solver

    for dec_node, tok, hist in _iter_hero_turns_street(
        street_root,
        tokens,
        hero_ip=hero_ip,
        configured_bet_pcts=merge_cfg,
        pot=pot,
        street=street,
    ):
        decision_counter[0] += 1
        hist_str = "_".join(hist) if hist else "root"
        np = f"{street}:{hist_str}"
        vil = _line_token_to_villain_label(hist[-1]) if hist else None
        hist_solver_prefix = [map_line_token_to_solver(t, street) for t in hist]
        node_pot = (
            _pot_after_line_tokens(pot, hist_solver_prefix, configured_bet_pcts=merge_cfg)
            if pot is not None and hist
            else pot
        )
        out.append(
            extract_decision_point(
                node=dec_node,
                hero_hand=hero_hh,
                hero_action_taken=tok,
                observed_token=tok,
                street=street,
                decision_index=decision_counter[0],
                node_path=np,
                history_tokens=hist,
                board=board,
                villain_last_action=vil,
                merge_cfg=merge_cfg,
                solve_node=tag,
                pot=node_pot,
            )
        )


def collect_hero_decision_points(
    result_json: Mapping[str, Any],
    scenario: Scenario,
    *,
    flop_cfg: list[int],
    turn_cfg: list[int],
    river_cfg: list[int],
) -> list[dict[str, Any]]:
    bd = str(scenario.board_compact).strip()
    out: list[dict[str, Any]] = []
    ctr = [0]

    flop_solver = map_line_tokens_to_solver(scenario.flop_line_tokens, "flop")
    turn_solver = map_line_tokens_to_solver(scenario.turn_line_tokens, "turn")

    flop_pot = scenario.pot_bb
    turn_pot = _pot_after_line_tokens(
        flop_pot, flop_solver, configured_bet_pcts=flop_cfg
    )
    river_pot = _pot_after_line_tokens(
        turn_pot, turn_solver, configured_bet_pcts=turn_cfg
    )

    if len(bd) == 6:
        _append_street_points(
            out,
            street="flop",
            street_root=result_json,
            tokens=scenario.flop_line_tokens,
            hero_ip=scenario.hero_ip,
            hero_hh=scenario.hero_hh,
            board=bd[:6],
            merge_cfg=flop_cfg,
            decision_counter=ctr,
            pot=flop_pot,
        )
        return out

    if len(bd) not in (8, 10):
        return out

    _append_street_points(
        out,
        street="flop",
        street_root=result_json,
        tokens=scenario.flop_line_tokens,
        hero_ip=scenario.hero_ip,
        hero_hh=scenario.hero_hh,
        board=bd[:6],
        merge_cfg=flop_cfg,
        decision_counter=ctr,
        pot=flop_pot,
    )

    n_turn = resolve_turn_street_root_after_flop(
        result_json,
        board_compact=bd,
        flop_line_tokens=scenario.flop_line_tokens,
        hero_ip=scenario.hero_ip,
        configured_bet_pcts=flop_cfg,
        pot=flop_pot,
    )
    if n_turn is None:
        return out
    if len(bd) == 8:
        _append_street_points(
            out,
            street="turn",
            street_root=n_turn,
            tokens=scenario.turn_line_tokens,
            hero_ip=scenario.hero_ip,
            hero_hh=scenario.hero_hh,
            board=bd[:8],
            merge_cfg=turn_cfg,
            decision_counter=ctr,
            pot=turn_pot,
        )
        return out

    _append_street_points(
        out,
        street="turn",
        street_root=n_turn,
        tokens=scenario.turn_line_tokens,
        hero_ip=scenario.hero_ip,
        hero_hh=scenario.hero_hh,
        board=bd[:8],
        merge_cfg=turn_cfg,
        decision_counter=ctr,
        pot=turn_pot,
    )

    turn_chance = resolve_chance_node_after_street(
        n_turn,
        scenario.turn_line_tokens,
        hero_ip=scenario.hero_ip,
        configured_bet_pcts=turn_cfg,
        pot=turn_pot,
        street="turn",
    )
    if turn_chance is None:
        return out
    n_river = _descend_chance_card(turn_chance, bd[8:10])
    _append_street_points(
        out,
        street="river",
        street_root=n_river,
        tokens=scenario.river_line_tokens,
        hero_ip=scenario.hero_ip,
        hero_hh=scenario.hero_hh,
        board=bd[:10],
        merge_cfg=river_cfg,
        decision_counter=ctr,
        pot=river_pot,
    )
    return out
