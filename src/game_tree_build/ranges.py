from __future__ import annotations

from dataclasses import dataclass


def _rank_value(r: str) -> int:
    order = "23456789TJQKA"
    i = order.find(r)
    if i < 0:
        raise ValueError(f"bad rank: {r!r}")
    return i + 2


def _hand_strength_key(hand: str) -> tuple[float, str]:
    """
    Deterministic preflop-ish ordering for 2-card hand *classes* (AA,AKs,AKo,...).

    We do NOT compute exact equity; we just need a stable, intuitive ordering so that
    "top X%" and "bottom Y%" splits behave reasonably.
    """
    # Supported classes:
    # - Pairs: "AA"
    # - Non-pairs: "AKs" / "AKo"
    if len(hand) == 2:
        r1, r2 = hand[0], hand[1]
        if r1 != r2:
            raise ValueError(f"expected pair hand like 'AA', got {hand!r}")
        v = _rank_value(r1)
        # Pairs dominate.
        return (300.0 + v * 10.0, hand)

    if len(hand) != 3:
        raise ValueError(f"bad hand class: {hand!r}")

    r1, r2, s = hand[0], hand[1], hand[2]
    if s not in ("s", "o"):
        raise ValueError(f"bad suitedness: {hand!r}")

    hi = max(_rank_value(r1), _rank_value(r2))
    lo = min(_rank_value(r1), _rank_value(r2))
    gap = hi - lo

    suited_bonus = 12.0 if s == "s" else 0.0
    broadway_bonus = 3.0 if hi >= 11 and lo >= 10 else 0.0
    connector_bonus = 6.0 if gap == 1 else (3.0 if gap == 2 else 0.0)
    wheel_bonus = 4.0 if {r1, r2} == {"A", "5"} else 0.0

    # High-card base, then kickers.
    base = hi * 10.0 + lo
    penalty = gap * 1.5
    score = base + suited_bonus + broadway_bonus + connector_bonus + wheel_bonus - penalty
    return (score, hand)


def hand_strength_key(hand: str) -> tuple[float, str]:
    """
    Public wrapper for the deterministic hand-class strength ordering.
    """
    return _hand_strength_key(hand)


def combos_for_hand_class(hand: str) -> int:
    """
    Combo count for a 169-class hand label.
      - Pairs: 6
      - Suited non-pairs: 4
      - Offsuit non-pairs: 12
    """
    if len(hand) == 2:
        return 6
    if len(hand) != 3:
        raise ValueError(f"bad hand class: {hand!r}")
    su = hand[2]
    if su == "s":
        return 4
    if su == "o":
        return 12
    raise ValueError(f"bad suitedness: {hand!r}")


def ordered_hand_classes(r: "Range") -> list[str]:
    """
    Strongest-to-weakest ordering over classes present in `r`.
    """
    return [h for h, w in sorted(r.weights.items(), key=lambda kv: _hand_strength_key(kv[0]), reverse=True) if w > 0]


@dataclass(frozen=True)
class Range:
    weights: dict[str, float]

    def total_weight(self) -> float:
        return sum(self.weights.values())

    def to_compact_str(self) -> str:
        # Stable output: strongest first.
        items = sorted(self.weights.items(), key=lambda kv: _hand_strength_key(kv[0]), reverse=True)
        return ",".join([f"{h}:{w:.3f}".rstrip("0").rstrip(".") for h, w in items if w > 0])

    @staticmethod
    def parse_compact(s: str) -> Range:
        s = (s or "").strip()
        if not s:
            return Range(weights={})
        out: dict[str, float] = {}
        for part in s.split(","):
            part = part.strip()
            if not part:
                continue
            if ":" not in part:
                raise ValueError(f"bad range token (missing ':'): {part!r}")
            hand, w = part.split(":", 1)
            hand = hand.strip()
            ww = float(w.strip())
            if ww <= 0:
                continue
            out[hand] = out.get(hand, 0.0) + ww
        return Range(weights=out)

    @staticmethod
    def full(*, weight: float = 1.0) -> "Range":
        """
        Full 169 hand-class range (AA,AKs,AKo,...), each with the same weight.
        Useful as a placeholder when a player can always continue (e.g. BB checks vs SB limp).
        """
        w = float(weight)
        if w <= 0:
            return Range(weights={})

        ranks = "AKQJT98765432"
        out: dict[str, float] = {}

        # Pairs
        for r in ranks:
            out[f"{r}{r}"] = w

        # Non-pairs
        for i, r1 in enumerate(ranks):
            for r2 in ranks[i + 1 :]:
                out[f"{r1}{r2}s"] = w
                out[f"{r1}{r2}o"] = w

        return Range(weights=out)


def split_by_fractions(
    base: Range,
    *,
    raise_frac: float,
    call_frac: float,
    fold_frac: float,
) -> tuple[Range, Range, Range]:
    """
    Split a base range into (raise, call, fold) subranges by *mass* fractions.

    - strongest combos go to raise
    - middle go to call
    - weakest go to fold

    If a hand class straddles a boundary, it can be partially allocated (weight split).
    """
    if base.total_weight() <= 0:
        return Range(weights={}), Range(weights={}), Range(weights={})

    total = base.total_weight()
    if raise_frac < 0 or call_frac < 0 or fold_frac < 0:
        raise ValueError("fractions must be non-negative")

    s = raise_frac + call_frac + fold_frac
    # People often round these; accept small drift and normalize deterministically.
    if abs(s - 1.0) > 1e-2:
        raise ValueError(f"fractions must sum to 1.0 (got {s})")
    if s <= 0:
        raise ValueError("fractions must sum to > 0")
    raise_frac, call_frac, fold_frac = raise_frac / s, call_frac / s, fold_frac / s

    raise_target = total * raise_frac
    call_target = total * call_frac
    # fold_target is remainder

    ordered = sorted(base.weights.items(), key=lambda kv: _hand_strength_key(kv[0]), reverse=True)

    raise_w: dict[str, float] = {}
    call_w: dict[str, float] = {}
    fold_w: dict[str, float] = {}

    raised = 0.0
    called = 0.0

    for hand, w in ordered:
        if w <= 0:
            continue

        # Allocate to raise (top of range)
        if raised < raise_target:
            take = min(w, raise_target - raised)
            if take > 0:
                raise_w[hand] = raise_w.get(hand, 0.0) + take
                raised += take
            w -= take

        # Allocate to call (middle)
        if w > 0 and called < call_target:
            take = min(w, call_target - called)
            if take > 0:
                call_w[hand] = call_w.get(hand, 0.0) + take
                called += take
            w -= take

        # Remainder folds (bottom)
        if w > 0:
            fold_w[hand] = fold_w.get(hand, 0.0) + w

    return Range(weights=raise_w), Range(weights=call_w), Range(weights=fold_w)


def split_by_fractions_with_forced(
    base: Range,
    *,
    raise_frac: float,
    call_frac: float,
    fold_frac: float,
    force_raise: set[str] | None = None,
    force_call: set[str] | None = None,
    force_fold: set[str] | None = None,
) -> tuple[Range, Range, Range]:
    """
    Like `split_by_fractions`, but with hard per-hand overrides.

    Any hand class present in `base` and in a force-* set is allocated fully to that bucket
    before running the fractional split on the remaining mass.

    If forced allocations exceed a bucket's fractional target, we keep the forced allocation
    and shrink the remaining bucket targets (call absorbs any remaining mass).
    """
    if base.total_weight() <= 0:
        return Range(weights={}), Range(weights={}), Range(weights={})

    fr = set(force_raise or set())
    fc = set(force_call or set())
    ff = set(force_fold or set())
    overlap = (fr & fc) | (fr & ff) | (fc & ff)
    if overlap:
        raise ValueError(f"forced sets overlap: {sorted(overlap)[:10]}")

    # Pluck forced allocations.
    raise_w: dict[str, float] = {}
    call_w: dict[str, float] = {}
    fold_w: dict[str, float] = {}
    remaining_w: dict[str, float] = {}

    for h, w in base.weights.items():
        if w <= 0:
            continue
        if h in fr:
            raise_w[h] = raise_w.get(h, 0.0) + w
        elif h in fc:
            call_w[h] = call_w.get(h, 0.0) + w
        elif h in ff:
            fold_w[h] = fold_w.get(h, 0.0) + w
        else:
            remaining_w[h] = remaining_w.get(h, 0.0) + w

    forced_raise = sum(raise_w.values())
    forced_call = sum(call_w.values())
    forced_fold = sum(fold_w.values())

    total = base.total_weight()
    remain_total = total - (forced_raise + forced_call + forced_fold)
    if remain_total <= 1e-12:
        return Range(weights=raise_w), Range(weights=call_w), Range(weights=fold_w)

    # Validate/normalize fractions using the same rules as split_by_fractions.
    if raise_frac < 0 or call_frac < 0 or fold_frac < 0:
        raise ValueError("fractions must be non-negative")
    s = raise_frac + call_frac + fold_frac
    if abs(s - 1.0) > 1e-2:
        raise ValueError(f"fractions must sum to 1.0 (got {s})")
    if s <= 0:
        raise ValueError("fractions must sum to > 0")
    raise_frac, call_frac, fold_frac = raise_frac / s, call_frac / s, fold_frac / s

    # Remaining targets after accounting for forced.
    raise_target = max(0.0, total * raise_frac - forced_raise)
    call_target = max(0.0, total * call_frac - forced_call)
    fold_target = max(0.0, total * fold_frac - forced_fold)

    # If forced consumes some buckets, remaining mass may exceed targets; call is the sink.
    # We allocate remaining in raise/call order, then dump rest into fold, but cap fold to target.
    ordered = sorted(remaining_w.items(), key=lambda kv: _hand_strength_key(kv[0]), reverse=True)

    raised = 0.0
    called = 0.0
    folded = 0.0

    for hand, w in ordered:
        if w <= 0:
            continue

        if raised < raise_target:
            take = min(w, raise_target - raised)
            if take > 0:
                raise_w[hand] = raise_w.get(hand, 0.0) + take
                raised += take
            w -= take

        if w > 0 and called < call_target:
            take = min(w, call_target - called)
            if take > 0:
                call_w[hand] = call_w.get(hand, 0.0) + take
                called += take
            w -= take

        if w > 0 and folded < fold_target:
            take = min(w, fold_target - folded)
            if take > 0:
                fold_w[hand] = fold_w.get(hand, 0.0) + take
                folded += take
            w -= take

        # Any remainder goes to call as a sink to preserve mass.
        if w > 0:
            call_w[hand] = call_w.get(hand, 0.0) + w

    return Range(weights=raise_w), Range(weights=call_w), Range(weights=fold_w)


def split_by_fractions_with_hand_splits(
    base: Range,
    *,
    raise_frac: float,
    call_frac: float,
    fold_frac: float,
    hand_splits: dict[str, tuple[float, float, float]] | None = None,
    force_raise: set[str] | None = None,
    force_call: set[str] | None = None,
    force_fold: set[str] | None = None,
) -> tuple[Range, Range, Range]:
    """
    Fractional split with optional per-hand directives.

    Order of precedence:
    - force_* sets (full allocation of that hand)
    - hand_splits[h] = (raise, call, fold) fractional allocation of that hand's weight
    - remaining mass is split by deterministic strength ordering to satisfy the leftover
      fractional targets (call is the sink if forced/directives overfill targets)
    """
    if base.total_weight() <= 0:
        return Range(weights={}), Range(weights={}), Range(weights={})

    fr = set(force_raise or set())
    fc = set(force_call or set())
    ff = set(force_fold or set())
    overlap = (fr & fc) | (fr & ff) | (fc & ff)
    if overlap:
        raise ValueError(f"forced sets overlap: {sorted(overlap)[:10]}")

    hs = dict(hand_splits or {})
    for h in set(hs) & (fr | fc | ff):
        # Avoid ambiguous rules.
        raise ValueError(f"hand {h!r} specified in both force_* and hand_splits")

    # Validate/normalize fractions using the same rules as split_by_fractions.
    if raise_frac < 0 or call_frac < 0 or fold_frac < 0:
        raise ValueError("fractions must be non-negative")
    s = raise_frac + call_frac + fold_frac
    if abs(s - 1.0) > 1e-2:
        raise ValueError(f"fractions must sum to 1.0 (got {s})")
    if s <= 0:
        raise ValueError("fractions must sum to > 0")
    raise_frac, call_frac, fold_frac = raise_frac / s, call_frac / s, fold_frac / s

    # Pluck forced + directive allocations; keep the rest for ordering split.
    raise_w: dict[str, float] = {}
    call_w: dict[str, float] = {}
    fold_w: dict[str, float] = {}
    remaining_w: dict[str, float] = {}

    def add(dst: dict[str, float], hand: str, w: float) -> None:
        if w <= 0:
            return
        dst[hand] = dst.get(hand, 0.0) + w

    for h, w in base.weights.items():
        if w <= 0:
            continue
        if h in fr:
            add(raise_w, h, w)
            continue
        if h in fc:
            add(call_w, h, w)
            continue
        if h in ff:
            add(fold_w, h, w)
            continue

        sp = hs.get(h)
        if sp is None:
            remaining_w[h] = remaining_w.get(h, 0.0) + w
            continue

        r, c, f = (float(sp[0]), float(sp[1]), float(sp[2]))
        if r < 0 or c < 0 or f < 0:
            raise ValueError(f"negative hand split for {h!r}: {sp}")
        ss = r + c + f
        if abs(ss - 1.0) > 1e-6:
            raise ValueError(f"hand split must sum to 1.0 for {h!r} (got {ss})")
        add(raise_w, h, w * r)
        add(call_w, h, w * c)
        add(fold_w, h, w * f)

    total = base.total_weight()
    forced_raise = sum(raise_w.values())
    forced_call = sum(call_w.values())
    forced_fold = sum(fold_w.values())
    remain_total = total - (forced_raise + forced_call + forced_fold)
    if remain_total <= 1e-12:
        return Range(weights=raise_w), Range(weights=call_w), Range(weights=fold_w)

    # Remaining targets after accounting for directives.
    raise_target = max(0.0, total * raise_frac - forced_raise)
    call_target = max(0.0, total * call_frac - forced_call)
    fold_target = max(0.0, total * fold_frac - forced_fold)

    ordered = sorted(remaining_w.items(), key=lambda kv: _hand_strength_key(kv[0]), reverse=True)
    raised = 0.0
    called = 0.0
    folded = 0.0

    for hand, w in ordered:
        if w <= 0:
            continue

        if raised < raise_target:
            take = min(w, raise_target - raised)
            add(raise_w, hand, take)
            raised += take
            w -= take

        if w > 0 and called < call_target:
            take = min(w, call_target - called)
            add(call_w, hand, take)
            called += take
            w -= take

        if w > 0 and folded < fold_target:
            take = min(w, fold_target - folded)
            add(fold_w, hand, take)
            folded += take
            w -= take

        # Sink: preserve mass deterministically.
        if w > 0:
            add(call_w, hand, w)

    return Range(weights=raise_w), Range(weights=call_w), Range(weights=fold_w)

