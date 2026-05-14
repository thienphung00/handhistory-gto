from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from .builder import Node, Position, PREFLOP_ACT_ORDER_8MAX, is_ip_vs
from .defaults import (
    VS_FOURBET_CALL_CONTINUE_MASS_FRAC,
    VS_FOURBET_CALL_PREMIUM_CAP,
    VS_FOURBET_TOP_PREMIUM_FOR_CAP,
)
from .ranges import Range, combos_for_hand_class, hand_strength_key, split_by_fractions
from .sizing import PreflopSizing, fmt_bb
from .threebet_policy_v2 import ThreeBetPolicy, derive_defense_vs_open


@dataclass(frozen=True)
class ExportConfig:
    out_dir: Path


def _write_range_file(dir_path: Path, pos: str, r: Range) -> None:
    dir_path.mkdir(parents=True, exist_ok=True)
    (dir_path / f"{pos}_range.txt").write_text(r.to_compact_str(), encoding="utf-8")


def _write_range_text(dir_path: Path, pos: str, text: str) -> None:
    dir_path.mkdir(parents=True, exist_ok=True)
    (dir_path / f"{pos}_range.txt").write_text((text or "").strip(), encoding="utf-8")


def _keep_top_fraction(base: Range, keep_frac: float) -> Range:
    """
    Keep the top `keep_frac` mass of a range, dropping the rest.
    Uses `split_by_fractions` ordering so it's deterministic.
    """
    keep_frac = float(keep_frac)
    if keep_frac <= 0:
        return Range(weights={})
    if keep_frac >= 1:
        return base
    top, _, _ = split_by_fractions(base, raise_frac=keep_frac, call_frac=0.0, fold_frac=1.0 - keep_frac)
    return top


def _intersect_weighted(base: Range, gate: Range) -> Range:
    """
    Per-hand weighting gate: out[h] = base[h] * gate[h].
    """
    out: dict[str, float] = {}
    for h, w in base.weights.items():
        g = gate.weights.get(h, 0.0)
        ww = w * g
        if ww > 0:
            out[h] = ww
    return Range(weights=out)


def _cap_fourbet_by_opener_minus_call_display(
    opener: Range, call_display: Range, fourbet: Range
) -> Range:
    """
    Per-hand enforce ``call_display + fourbet <= opener`` for exports that replace the tree's
    natural call bucket (e.g. SB open vs BB 3bet intersection display).
    """

    out: dict[str, float] = {}
    for h, fw in fourbet.weights.items():
        cap = opener.weights.get(h, 0.0) - call_display.weights.get(h, 0.0)
        if cap <= 1e-12:
            continue
        v = min(fw, cap)
        if v > 1e-12:
            out[h] = v
    return Range(weights=out)


def _subtract_non_negative(a: Range, b: Range) -> Range:
    out: dict[str, float] = {}
    for h, aw in a.weights.items():
        ww = aw - b.weights.get(h, 0.0)
        if ww > 1e-12:
            out[h] = ww
    return Range(weights=out)


def _complement_of_full(excluded: Range) -> Range:
    """
    Full 169-hand space minus `excluded` per hand-class weight.
    """
    return _subtract_non_negative(Range.full(), excluded)


def _support_mask(r: Range) -> Range:
    """
    Convert any weighted range to a pure support mask (present -> 1.0).
    """
    return Range(weights={h: 1.0 for h, w in r.weights.items() if w > 0})


def derive_threebettor_call_vs_fourbet_range(threebet: Range) -> Range:
    """
    Produce a narrower, capped continuation range after the opener fourbets.

    The naive mistake is to recycle the unconditional 3bet range at the deeper ``Call`` node; solver
    lines instead keep only part of that mass and materially down-weight core premiums.
    """

    if threebet.total_weight() <= 0:
        return Range(weights={})

    # IMPORTANT: this is NOT a generic "top X%" strength cut.
    #
    # In low-SPR 4bet pots (common in this tree), solver-ish continue sets tend to retain:
    # - suited broadways + some suited connectors for board coverage
    # - the AK/AQ region
    # while shedding a lot of the small/medium pair density that naive strength ordering creates.
    #
    # We approximate that by using a custom ordering that reduces the dominance of pairs.

    def _rank_value(r: str) -> int:
        return "23456789TJQKA".index(r) + 2

    def fourbet_call_order_key(hand: str) -> tuple[float, str]:
        # Pairs: keep strong ones, but don't let them eclipse suited broadways/connectors.
        if len(hand) == 2 and hand[0] == hand[1]:
            v = _rank_value(hand[0])
            # AA=156, KK=153, ... 22=126 (still high, but not "always above everything").
            return (120.0 + v * 3.0, hand)

        # Non-pairs: reuse the repo's "strength-ish" key which already boosts suitedness,
        # connectivity, broadways and wheel A5.
        return hand_strength_key(hand)

    # Custom split (like split_by_fractions) with the above ordering.
    call_target = threebet.total_weight() * float(VS_FOURBET_CALL_CONTINUE_MASS_FRAC)
    ordered = sorted(threebet.weights.items(), key=lambda kv: fourbet_call_order_key(kv[0]), reverse=True)
    cont_w: dict[str, float] = {}
    called = 0.0
    for h, w in ordered:
        if w <= 0:
            continue
        if called >= call_target - 1e-12:
            break
        take = min(w, call_target - called)
        if take > 1e-12:
            cont_w[h] = cont_w.get(h, 0.0) + take
            called += take

    cont = Range(weights=cont_w)

    ww = dict(cont.weights)
    for hand in list(ww.keys()):
        if hand in VS_FOURBET_TOP_PREMIUM_FOR_CAP:
            ww[hand] = min(ww[hand], VS_FOURBET_CALL_PREMIUM_CAP)

    cleaned = {k: v for k, v in ww.items() if v > 1e-12}
    return Range(weights=cleaned)


def _complement_of_full_support(excluded: Range) -> Range:
    """
    Full 169-hand support minus support(excluded), with unit weights.
    """
    full = Range.full().weights
    excluded_hands = set(h for h, w in excluded.weights.items() if w > 0)
    return Range(weights={h: 1.0 for h in full if h not in excluded_hands})


def _load_bb_defense_ranges(data_path: Path) -> dict:
    if not data_path.exists():
        raise FileNotFoundError(f"missing BB defense ranges json: {data_path}")
    return json.loads(data_path.read_text(encoding="utf-8"))


def validate_btn_defense_joint(*, call: Range, raise_: Range, eps: float = 1e-6) -> None:
    """
    Legacy helper kept for dataset sanity-checking.

    NOTE: BTN defense is no longer sourced from a dedicated dataset at export time; BTN is derived
    via the same `derive_defense_vs_open` policy as other non-BB positions.
    """

    for h in set(call.weights) | set(raise_.weights):
        s = call.weights.get(h, 0.0) + raise_.weights.get(h, 0.0)
        if s > 1.0 + eps:
            raise ValueError(f"BTN defense joint frequency > 1 for {h!r}: call+raise={s}")


def _bb_defense_vs_open(*, opener: Position, bb_defense_db: dict) -> tuple[Range, Range]:
    by_opener = bb_defense_db.get("by_opener") or {}
    ent = by_opener.get(opener)
    if not ent:
        raise KeyError(f"missing BB defense entry for opener {opener}")
    return (Range.parse_compact(ent.get("call", "")), Range.parse_compact(ent.get("raise", "")))


def _rebalance_bb_call_raise_suited_bias(*, call: Range, raise_: Range) -> tuple[Range, Range]:
    """
    BB-only adjustment:
    - Move weight of suited non-pairs from BB call -> BB 3bet (raise) when they are call-heavy.
    - Pay for it by moving equal combo-mass from BB 3bet -> BB call on offsuit donors.

    Invariants:
    - For every hand class, call_w + raise_w stays constant (we only swap between actions).
    - Total combo-mass of `raise_` is preserved (swaps are combo-balanced).
    """
    call_w = dict(call.weights)
    raise_w = dict(raise_.weights)

    def combos(h: str) -> int:
        return combos_for_hand_class(h)

    suited_receivers = [h for h in call_w.keys() if len(h) == 3 and h.endswith("s")]
    suited_receivers.sort(key=hand_strength_key, reverse=True)

    # Prefer moving mass away from offsuit hands in the 3bet range.
    donors = [h for h in raise_w.keys() if len(h) == 3 and h.endswith("o")]
    donors.sort(key=hand_strength_key)  # weakest donors first

    def swap(*, receiver: str, desired_raise_ge_call: bool = True) -> None:
        rc = raise_w.get(receiver, 0.0)
        cc = call_w.get(receiver, 0.0)
        if cc <= 0:
            return
        if desired_raise_ge_call and rc >= cc - 1e-12:
            return

        # Move just enough to make raise >= call for this hand class.
        # If total is t=rc+cc, target is raise'=ceil(t/2) and call'=floor(t/2) in weights.
        t = rc + cc
        move_w = max(0.0, (t / 2.0) - rc)
        move_w = min(move_w, cc)
        if move_w <= 1e-12:
            return

        # Apply receiver swap: call -> raise
        call_w[receiver] = cc - move_w
        if call_w[receiver] <= 1e-12:
            call_w.pop(receiver, None)
        raise_w[receiver] = rc + move_w

        need_combo = combos(receiver) * move_w

        # Pay for it from donors: raise -> call, combo-balanced.
        for d in donors:
            if need_combo <= 1e-9:
                break
            dr = raise_w.get(d, 0.0)
            if dr <= 1e-12:
                continue
            can_combo = combos(d) * dr
            take_combo = min(need_combo, can_combo)
            take_w = take_combo / combos(d)
            raise_w[d] = dr - take_w
            if raise_w[d] <= 1e-12:
                raise_w.pop(d, None)
            call_w[d] = call_w.get(d, 0.0) + take_w
            need_combo -= take_combo

    for h in suited_receivers:
        swap(receiver=h)

    # Cleanup tiny weights
    call_w = {h: w for h, w in call_w.items() if w > 1e-12}
    raise_w = {h: w for h, w in raise_w.items() if w > 1e-12}
    return Range(weights=call_w), Range(weights=raise_w)


def export_open_vs_threebet_tree(
    tree: Node,
    *,
    cfg: ExportConfig,
    opening_ranges: dict[Position, Range],
    vs_threebet_policy: dict[Position, object],
    threebet_policy: ThreeBetPolicy,
    sizing: PreflopSizing,
    bb_defense_db_path: Path | None = None,
    btn_defense_vs_open_path: Path | None = None,
) -> None:
    """
    Export a minimal open-vs-3bet tree into a folder structure mirroring `ranges/6max_range`.

    Layout (8-max v2, capped at 4bet layer):

      <out_dir>/
        <OPENER>/<OPEN_TO_BB>/
          <THREEBETTOR>/<THREEBET_TO_BB>/
            <OPENER>/Call/
            <OPENER>/<FOURBET_TO_BB>/<THREEBETTOR>/Call/

    Each terminal node folder contains one `<pos>_range.txt` per player still in the hand.

    Notes:
    - We do not export `Fold` leaves (redundant vs `Call` in this workflow).
    - We do not create stub/anchor folders for non-played lines; only the requested line is emitted.
    """
    if "3bet" not in tree.children:
        raise ValueError("expected open node to have a '3bet' child")

    n3 = tree.children["3bet"]
    if n3.threebettor is None or n3.threebet_to is None:
        raise ValueError("3bet node missing threebettor/threebet_to")

    opener = tree.opener
    threebettor = n3.threebettor

    open_dir = cfg.out_dir / opener / f"{tree.open_to:.1f}bb"
    threebet_dir = open_dir / threebettor / f"{n3.threebet_to:.1f}bb"

    opener_open = opening_ranges[opener]

    if threebettor == "BB":
        if bb_defense_db_path is None:
            raise ValueError("bb_defense_db_path is required when BB is the threebettor")
        bb_db = _load_bb_defense_ranges(bb_defense_db_path)
        bb_call, bb_raise = _bb_defense_vs_open(opener=opener, bb_defense_db=bb_db)
        bb_call, bb_raise = _rebalance_bb_call_raise_suited_bias(call=bb_call, raise_=bb_raise)
        threebettor_3bet = bb_raise
    else:
        _call_r, threebettor_3bet = derive_defense_vs_open(
            opener=opener,
            defender=threebettor,
            defender_open_range=opening_ranges[threebettor],
            utg_reference=opening_ranges[opener],
            policy=threebet_policy,
        )

    threebettor_is_ip = is_ip_vs(threebettor, opener)
    pol_op = vs_threebet_policy.get(opener)
    if pol_op is None:
        raise KeyError(f"missing vs-3bet policy for opener {opener}")
    call_frac, fold_frac, raise_frac = (
        pol_op.vs_threebet_ip if threebettor_is_ip else pol_op.vs_threebet_oop  # type: ignore[attr-defined]
    )
    _ = (call_frac, fold_frac, raise_frac)  # policy validated; fractions used in builder splits.

    # Clean up stale Fold leaf from older exports (Fold is not exported in v2).
    fold_dir = threebet_dir / opener / "Fold"
    if fold_dir.exists():
        shutil.rmtree(fold_dir)

    # Call branch: opener continues + 3bettor continues (3bet range).
    opener_call_export: Range | None = None
    n_call = n3.children.get("call")
    if n_call is not None:
        d = threebet_dir / opener / "Call"
        # Opener call range is sourced from the built tree (can include hand overrides).
        opener_call_r = n_call.ranges.get(opener, Range(weights={}))
        if opener == "SB" and threebettor == "BB":
            # In SB special mode, split SB mass by BB action for conservation:
            #   open->BB call + open->BB 3bet == SB open branch.
            opener_call_r = _intersect_weighted(opener_open, threebettor_3bet)
        opener_call_export = opener_call_r
        _write_range_file(d, opener, opener_call_r)
        _write_range_file(d, threebettor, threebettor_3bet)

    # 4bet branch: opener 4bets + 3bettor calls (tree capped at 4bet layer).
    n_4bet = n3.children.get("4bet")
    if n_4bet is not None and n_4bet.fourbet_to is not None:
        d = threebet_dir / opener / f"{n_4bet.fourbet_to:.1f}bb" / threebettor / "Call"
        opener_4bet_r = n_4bet.ranges.get(opener, Range(weights={}))
        if opener == "SB" and threebettor == "BB" and opener_call_export is not None:
            opener_4bet_r = _cap_fourbet_by_opener_minus_call_display(
                opener_open, opener_call_export, opener_4bet_r
            )
        threeb_vs_4bet_call = derive_threebettor_call_vs_fourbet_range(threebettor_3bet)
        _write_range_file(d, opener, opener_4bet_r)
        _write_range_file(d, threebettor, threeb_vs_4bet_call)


def export_open_vs_call_leaf(
    *,
    cfg: ExportConfig,
    opener: Position,
    caller: Position,
    sizing: PreflopSizing,
    opening_ranges: dict[Position, Range],
    opening_ranges_raw: dict[Position, str] | None = None,
    bb_defense_db_path: Path,
    btn_defense_vs_open_path: Path | None = None,
    threebet_policy: ThreeBetPolicy | None = None,
    sb_keep_top_frac: float = 0.55,
    nonblind_keep_top_frac: float = 0.50,
) -> None:
    """
    Export a simple open -> (caller) call leaf:

      <out_dir>/<OPENER>/<OPEN_TO_BB>/<CALLER>/Call/{OPENER_range.txt,CALLER_range.txt}

    Notes:
    - BB call range is sourced from `bb_defense_ranges.json` (deterministic, opener-specific).
    - SB call range is a deterministic top-fraction of SB's predefined range (until SB defense data is added).
    """
    open_to = sizing.open_to_bb(opener)
    d = cfg.out_dir / opener / f"{open_to:.1f}bb" / caller / "Call"

    opener_r = opening_ranges[opener]
    opener_raw = (opening_ranges_raw or {}).get(opener)
    if caller == "BB":
        bb_db = _load_bb_defense_ranges(bb_defense_db_path)
        bb_call, bb_raise = _bb_defense_vs_open(opener=opener, bb_defense_db=bb_db)
        bb_call, bb_raise = _rebalance_bb_call_raise_suited_bias(call=bb_call, raise_=bb_raise)
        if opener == "SB":
            # SB special mode: split SB mass by BB action.
            _write_range_file(d, opener, _intersect_weighted(opener_r, bb_call))
        elif opener_raw is not None:
            _write_range_text(d, opener, opener_raw)
        else:
            _write_range_file(d, opener, opener_r)
        _write_range_file(d, caller, bb_call)
        return

    if caller == "SB":
        if threebet_policy is not None:
            sb_call, _sb_3bet = derive_defense_vs_open(
                opener=opener,
                defender=caller,
                defender_open_range=opening_ranges[caller],
                utg_reference=opening_ranges[opener],
                policy=threebet_policy,
            )
        else:
            sb_call = _keep_top_fraction(opening_ranges["SB"], sb_keep_top_frac)
        if opener_raw is not None:
            _write_range_text(d, opener, opener_raw)
        else:
            _write_range_file(d, opener, opener_r)
        _write_range_file(d, caller, sb_call)
        return

    if threebet_policy is not None and caller != "BB":
        caller_call, _caller_3bet = derive_defense_vs_open(
            opener=opener,
            defender=caller,
            defender_open_range=opening_ranges[caller],
            utg_reference=opening_ranges[opener],
            policy=threebet_policy,
        )
    else:
        caller_call = _keep_top_fraction(opening_ranges[caller], nonblind_keep_top_frac)
    if opener_raw is not None:
        _write_range_text(d, opener, opener_raw)
    else:
        _write_range_file(d, opener, opener_r)
    _write_range_file(d, caller, caller_call)


def export_sb_limp_vs_bb_check_leaf(
    *,
    cfg: ExportConfig,
    limp_range_sb: Range,
    bb_range: Range | None = None,
) -> None:
    """
    Export SB limp/complete -> BB checks leaf:

      <out_dir>/SB/1.0bb/BB/Call/{SB_range.txt,BB_range.txt}

    We use "Call" folder name to mirror existing open-vs-call structure, even though BB is checking.
    """
    d = cfg.out_dir / "SB" / "1.0bb" / "BB" / "Call"
    if bb_range is None:
        _write_range_file(d, "SB", limp_range_sb)
        _write_range_file(d, "BB", Range.full())
        return

    bb_raise = _support_mask(bb_range)
    bb_check = _complement_of_full_support(bb_raise)

    sb_vs_iso = _intersect_weighted(limp_range_sb, bb_raise)
    sb_vs_check = _subtract_non_negative(limp_range_sb, sb_vs_iso)
    _write_range_file(d, "SB", sb_vs_check)
    _write_range_file(d, "BB", bb_check)


def export_sb_limp_vs_bb_iso_call_leaf(
    *,
    tree: Node,
    cfg: ExportConfig,
    bb_defense_db_path: Path,
) -> None:
    """
    Export SB limp -> BB iso-raise -> SB call leaf:

      <out_dir>/SB/1.0bb/BB/<ISO_TO_BB>/SB/Call/{SB_range.txt,BB_range.txt}

    BB iso range is proxied from BB "raise vs SB open" in bb_defense db.
    """
    if "iso" not in tree.children:
        raise ValueError("expected limp root to have an 'iso' child")
    n_iso = tree.children["iso"]
    if n_iso.threebettor != "BB" or n_iso.threebet_to is None:
        raise ValueError("iso node missing BB/iso size")

    n_call = n_iso.children.get("call")
    if n_call is None:
        raise ValueError("iso node missing 'call' child")

    bb_db = _load_bb_defense_ranges(bb_defense_db_path)
    _bb_call, bb_raise = _bb_defense_vs_open(opener="SB", bb_defense_db=bb_db)
    bb_raise = _support_mask(bb_raise)

    d = cfg.out_dir / "SB" / "1.0bb" / "BB" / f"{n_iso.threebet_to:.1f}bb" / "SB" / "Call"
    sb_base = n_call.ranges.get("SB", Range(weights={}))
    _write_range_file(d, "SB", _intersect_weighted(sb_base, bb_raise))
    _write_range_file(d, "BB", bb_raise)

