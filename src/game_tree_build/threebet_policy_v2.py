from dataclasses import dataclass, field

from .builder import PREFLOP_ACT_ORDER_8MAX, Position
from .ranges import Range, combos_for_hand_class, hand_strength_key

TOTAL_COMBOS = 1326


def pos_gap(*, opener: Position, defender: Position) -> int:
    return PREFLOP_ACT_ORDER_8MAX.index(defender) - PREFLOP_ACT_ORDER_8MAX.index(opener)


def total_combos(r: Range) -> float:
    return sum(combos_for_hand_class(h) * w for h, w in r.weights.items() if w > 0)


def _by_strength_candidates(r: Range) -> list[str]:
    items = [(h, w) for h, w in r.weights.items() if w > 0]
    items.sort(key=lambda kv: hand_strength_key(kv[0]), reverse=True)
    return [h for h, _w in items]


def _blocker_score(hand: str) -> float:
    r1, r2 = hand[0], hand[1]
    if "A" in (r1, r2):
        return 3.0
    if "K" in (r1, r2):
        return 2.0
    if "Q" in (r1, r2):
        return 1.0
    return 0.0


def _playability_score(hand: str) -> float:
    if len(hand) == 2:
        return 0.2
    suited_bonus = 0.8 if hand[2] == "s" else 0.0
    r1, r2 = hand[0], hand[1]
    ranks = "23456789TJQKA"
    hi = max(ranks.index(r1), ranks.index(r2))
    lo = min(ranks.index(r1), ranks.index(r2))
    gap_ = hi - lo
    connector_bonus = 0.6 if gap_ == 1 else (0.3 if gap_ == 2 else 0.0)
    broadway_bonus = 0.4 if hi >= ranks.index("J") and lo >= ranks.index("T") else 0.0
    return suited_bonus + connector_bonus + broadway_bonus


def _bluff_score(hand: str) -> float:
    return _blocker_score(hand) + _playability_score(hand)


def _take_combos_from_candidates(*, candidates: list[str], available: Range, target_combos: float) -> Range:
    if target_combos <= 0:
        return Range(weights={})

    out: dict[str, float] = {}
    used = 0.0
    for h in candidates:
        aw = available.weights.get(h, 0.0)
        if aw <= 0:
            continue

        combos_avail = combos_for_hand_class(h) * aw
        if combos_avail <= 0:
            continue

        remain = target_combos - used
        if remain <= 1e-9:
            break

        if combos_avail <= remain + 1e-9:
            out[h] = out.get(h, 0.0) + aw
            used += combos_avail
        else:
            frac = max(0.0, min(1.0, remain / combos_avail))
            out[h] = out.get(h, 0.0) + aw * frac
            used += remain
            break

    return Range(weights=out)


@dataclass(frozen=True)
class ThreeBetPolicy:
    """
    Defender-vs-open construction policy (flat-call + 3bet), combo-targeted.

    Independent of VsThreeBetPolicy (opener response vs 3bet).
    """

    base_3bet_combos: int = 60
    a_3bet_per_gap: int = 3

    base_call_combos: int = 80
    b_call_per_gap: int = 30

    value_frac: float = 0.70
    bluff_frac: float = 0.30

    small_gap_max: int = 1

    utg_overrides: dict[Position, tuple[int, int]] = field(
        default_factory=lambda: {
            "UTG1": (67, 98),
            "BTN": (78, 257),
        }
    )

    def targets_vs_open(self, *, opener: Position, defender: Position) -> tuple[int, int]:
        if opener == "UTG" and defender in self.utg_overrides:
            return self.utg_overrides[defender]
        g = pos_gap(opener=opener, defender=defender)
        t3 = int(round(self.base_3bet_combos + self.a_3bet_per_gap * g))
        tc = int(round(self.base_call_combos + self.b_call_per_gap * g))
        return t3, tc


def derive_threebet_range(
    *,
    opener: Position,
    threebettor: Position,
    threebettor_open_range: Range,
    utg_reference: Range,
    policy: ThreeBetPolicy,
) -> Range:
    target_3bet, _target_call = policy.targets_vs_open(opener=opener, defender=threebettor)
    target = float(target_3bet)
    value_target = target * float(policy.value_frac)
    bluff_target = target * float(policy.bluff_frac)

    value_candidates = _by_strength_candidates(threebettor_open_range)
    value_r = _take_combos_from_candidates(
        candidates=value_candidates, available=threebettor_open_range, target_combos=value_target
    )

    g = pos_gap(opener=opener, defender=threebettor)
    if g <= policy.small_gap_max:
        pool = [
            h
            for h, w in threebettor_open_range.weights.items()
            if w > 0 and utg_reference.weights.get(h, 0.0) > 0 and value_r.weights.get(h, 0.0) <= 0
        ]
    else:
        pool = [h for h, w in threebettor_open_range.weights.items() if w > 0 and value_r.weights.get(h, 0.0) <= 0]
    pool.sort(key=_bluff_score, reverse=True)
    bluff_r = _take_combos_from_candidates(candidates=pool, available=threebettor_open_range, target_combos=bluff_target)

    out: dict[str, float] = {}
    for h, w in value_r.weights.items():
        if w > 0:
            out[h] = out.get(h, 0.0) + w
    for h, w in bluff_r.weights.items():
        if w > 0:
            out[h] = out.get(h, 0.0) + w

    # Post-pass strategic biasing:
    # - Prefer 3betting AK (esp. AKo) more than flatting.
    # - Reduce 3bet frequency of mid pocket pairs (JJ..66).
    # We keep the overall 3bet combo target constant by moving weight from "donors" to "receivers".
    desired_min: dict[str, float] = {"AKs": 1.0, "AKo": 0.70}
    desired_max: dict[str, float] = {pp: 0.50 for pp in ["JJ", "TT", "99", "88", "77", "66"]}

    out = _rebalance_range_weights(
        out=out,
        available=threebettor_open_range,
        desired_min=desired_min,
        desired_max=desired_max,
    )

    return Range(weights=out)


def _rebalance_range_weights(
    *,
    out: dict[str, float],
    available: Range,
    desired_min: dict[str, float],
    desired_max: dict[str, float],
) -> dict[str, float]:
    """
    Adjust `out` weights toward per-hand min/max preferences without changing total combo mass.

    Strategy:
    - First trim any hands above desired_max (these create "budget" we can re-allocate).
    - Then top up hands below desired_min by consuming budget.
    - If we need additional budget (rare), trim weakest-by-strength hands (excluding receivers).
    - If we have leftover budget after meeting mins, return it to strongest hands under their max
      (so overall target stays constant).
    """
    out = dict(out)

    def w_avail(h: str) -> float:
        return max(0.0, available.weights.get(h, 0.0))

    def w_out(h: str) -> float:
        return max(0.0, out.get(h, 0.0))

    def add(h: str, dw: float) -> float:
        if dw <= 0:
            return 0.0
        cap = w_avail(h)
        cur = w_out(h)
        take = min(dw, max(0.0, cap - cur))
        if take > 0:
            out[h] = cur + take
        return take

    def sub(h: str, dw: float) -> float:
        if dw <= 0:
            return 0.0
        cur = w_out(h)
        take = min(dw, cur)
        if take > 0:
            out[h] = cur - take
            if out[h] <= 1e-12:
                out.pop(h, None)
        return take

    def to_combos(h: str, dw: float) -> float:
        return combos_for_hand_class(h) * dw

    def from_combos(h: str, dc: float) -> float:
        c = combos_for_hand_class(h)
        if c <= 0:
            return 0.0
        return dc / c

    budget_combos = 0.0
    # 1) Trim to max caps (generate budget).
    for h, mx in desired_max.items():
        mx = float(mx)
        if mx < 0:
            continue
        cur = w_out(h)
        if cur > mx + 1e-12:
            trimmed = sub(h, cur - mx)
            budget_combos += to_combos(h, trimmed)

    # 2) Ensure mins (consume budget).
    receivers = list(desired_min.items())
    receivers.sort(key=lambda kv: hand_strength_key(kv[0]), reverse=True)
    for h, mn in receivers:
        mn = float(mn)
        if mn <= 0:
            continue
        cur = w_out(h)
        need_w = max(0.0, min(w_avail(h), mn) - cur)
        if need_w <= 1e-12:
            continue
        need_c = to_combos(h, need_w)
        take_c = min(budget_combos, need_c)
        if take_c > 1e-12:
            took_w = add(h, from_combos(h, take_c))
            budget_combos -= to_combos(h, took_w)

    # 3) If still missing mins, create extra budget by trimming weakest hands (excluding receivers and capped pairs).
    missing: list[tuple[str, float]] = []
    for h, mn in receivers:
        cur = w_out(h)
        mn = float(mn)
        need_w = max(0.0, min(w_avail(h), mn) - cur)
        if need_w > 1e-12:
            missing.append((h, to_combos(h, need_w)))

    if missing:
        needed_total = sum(dc for _h, dc in missing)
        donor_blacklist = set(desired_min)  # don't trim the hands we are trying to boost
        donor_blacklist |= set(desired_max)  # keep caps stable
        donors = [h for h, w in available.weights.items() if w > 0 and h in out and h not in donor_blacklist]
        donors.sort(key=lambda hh: hand_strength_key(hh))  # weakest first
        for d in donors:
            if budget_combos >= needed_total - 1e-9:
                break
            curw = w_out(d)
            if curw <= 1e-12:
                continue
            # don't remove entirely unless required; trim at most 50% per donor pass for stability
            trim_w = curw * 0.5
            trimmed = sub(d, trim_w)
            budget_combos += to_combos(d, trimmed)

        # Retry filling mins with the new budget.
        for h, dc_need in missing:
            if budget_combos <= 1e-12:
                break
            take_c = min(budget_combos, dc_need)
            if take_c > 1e-12:
                took_w = add(h, from_combos(h, take_c))
                budget_combos -= to_combos(h, took_w)

    # 4) If we still have budget, give it back to strongest hands not at cap (keep total combos constant).
    if budget_combos > 1e-9:
        # Eligible hands: already in out, have remaining capacity, and not explicitly capped.
        eligible = [h for h in out.keys() if w_out(h) + 1e-12 < w_avail(h) and h not in desired_max]
        eligible.sort(key=lambda hh: hand_strength_key(hh), reverse=True)
        for h in eligible:
            if budget_combos <= 1e-12:
                break
            cap_w = w_avail(h) - w_out(h)
            if cap_w <= 1e-12:
                continue
            take_c = min(budget_combos, to_combos(h, cap_w))
            took_w = add(h, from_combos(h, take_c))
            budget_combos -= to_combos(h, took_w)

    return out


def derive_call_range(
    *,
    opener: Position,
    caller: Position,
    caller_open_range: Range,
    utg_reference: Range,
    policy: ThreeBetPolicy,
) -> Range:
    _target_3bet, target_call = policy.targets_vs_open(opener=opener, defender=caller)
    target = float(target_call)

    core = [h for h, w in utg_reference.weights.items() if w > 0 and caller_open_range.weights.get(h, 0.0) > 0]
    core.sort(key=lambda h: hand_strength_key(h), reverse=True)
    core_r = _take_combos_from_candidates(candidates=core, available=caller_open_range, target_combos=target)
    if total_combos(core_r) >= target - 1e-6:
        return core_r

    g = pos_gap(opener=opener, defender=caller)
    remaining = Range(
        weights={h: max(0.0, caller_open_range.weights.get(h, 0.0) - core_r.weights.get(h, 0.0)) for h in caller_open_range.weights}
    )
    if g <= policy.small_gap_max:
        exp_candidates = _by_strength_candidates(remaining)
    else:
        expansion = [
            "A2s",
            "A3s",
            "A4s",
            "A5s",
            "A6s",
            "A7s",
            "A8s",
            "A9s",
            "ATs",
            "K9s",
            "KTs",
            "KJs",
            "QTs",
            "QJs",
            "JTs",
            "T9s",
            "98s",
        ]
        exp_candidates = [h for h in expansion if remaining.weights.get(h, 0.0) > 0]
        exp_candidates.sort(key=_bluff_score, reverse=True)
        exp_candidates += _by_strength_candidates(remaining)

    exp_r = _take_combos_from_candidates(
        candidates=exp_candidates,
        available=remaining,
        target_combos=max(0.0, target - total_combos(core_r)),
    )

    out = dict(core_r.weights)
    for h, w in exp_r.weights.items():
        if w > 0:
            out[h] = out.get(h, 0.0) + w
    return Range(weights=out)


def derive_defense_vs_open(
    *,
    opener: Position,
    defender: Position,
    defender_open_range: Range,
    utg_reference: Range,
    policy: ThreeBetPolicy,
) -> tuple[Range, Range]:
    threebet_r = derive_threebet_range(
        opener=opener,
        threebettor=defender,
        threebettor_open_range=defender_open_range,
        utg_reference=utg_reference,
        policy=policy,
    )

    # IMPORTANT:
    # Call and 3bet are intended to be disjoint "defense vs open" actions.
    # If we size them independently and then subtract overlap, the call range can
    # become far smaller than its target (especially when strong hands appear in both).
    # Instead, reserve the 3bet portion first, then size the flat-call range from the remainder.
    remaining_for_call = Range(
        weights={
            h: max(0.0, defender_open_range.weights.get(h, 0.0) - threebet_r.weights.get(h, 0.0))
            for h in defender_open_range.weights
        }
    )

    call_r = derive_call_range(
        opener=opener,
        caller=defender,
        caller_open_range=remaining_for_call,
        utg_reference=utg_reference,
        policy=policy,
    )
    return call_r, threebet_r

