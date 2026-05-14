from __future__ import annotations

from dataclasses import dataclass

from .builder import Position, VsIsoAfterLimpPolicy, VsThreeBetPolicy
from .ranges import Range
from .sizing import PreflopSizing
from .threebet_policy_v2 import ThreeBetPolicy


DEFAULT_SIZING = PreflopSizing(
    open_ip_to_bb=2.1,
    open_sb_to_bb=3.5,
    threebet_ip_mult=3.5,
    threebet_oop_mult=5.0,
    fourbet_ip_mult=2.2,
    fourbet_oop_mult=2.5,
)

# Shapes the preflop 3bettor's *call vs 4bet* export from their 3bet range (capped vs uncapped 3bet line).
VS_FOURBET_CALL_CONTINUE_MASS_FRAC = 0.44
VS_FOURBET_CALL_PREMIUM_CAP = 0.58
VS_FOURBET_TOP_PREMIUM_FOR_CAP = frozenset({"AA", "KK", "QQ", "AKs", "AKo"})


def default_vs_threebet_policy_8max() -> dict[str, VsThreeBetPolicy]:
    # Only UTG is defined from your message so far.
    return {
        "UTG": VsThreeBetPolicy(
            vs_threebet_ip=(0.469, 0.367, 0.165),
            vs_threebet_oop=(0.463, 0.489, 0.048),
        ),
        "UTG1": VsThreeBetPolicy(
            vs_threebet_ip=(0.422, 0.421, 0.157),
            vs_threebet_oop=(0.459, 0.494, 0.046),
        ),
        "CO": VsThreeBetPolicy(
            # user provided order:
            # - vs IP 3bet: C=32.2%, 4bet=16.5%, F=51.3%
            # - vs OOP 3bet: C=43.6%, R(4bet)=6.1%, F=50.4%
            vs_threebet_ip=(0.322, 0.513, 0.165),
            vs_threebet_oop=(0.436, 0.504, 0.061),
        ),
        "BTN": VsThreeBetPolicy(
            # Derived (simple mean) from UTG / UTG1 / CO policies:
            # - vs IP 3bet mean:
            #   call=(0.469+0.422+0.322)/3=0.4043
            #   fold=(0.367+0.421+0.513)/3=0.4337
            #   4bet=(0.165+0.157+0.165)/3=0.1623
            # - vs OOP 3bet mean:
            #   call=(0.463+0.459+0.436)/3=0.4527
            #   fold=(0.489+0.494+0.504)/3=0.4957
            #   4bet=(0.048+0.046+0.061)/3=0.0517
            vs_threebet_ip=(0.4043, 0.4337, 0.1623),
            vs_threebet_oop=(0.4527, 0.4957, 0.0517),
        ),
        "LJ": VsThreeBetPolicy(
            # Derived (simple mean) from UTG / UTG1 / CO policies (same method as BTN).
            vs_threebet_ip=(0.4043, 0.4337, 0.1623),
            vs_threebet_oop=(0.4527, 0.4957, 0.0517),
        ),
        "HJ": VsThreeBetPolicy(
            # Derived (simple mean) from UTG / UTG1 / CO policies (same method as BTN).
            vs_threebet_ip=(0.4043, 0.4337, 0.1623),
            vs_threebet_oop=(0.4527, 0.4957, 0.0517),
        ),
        "SB": VsThreeBetPolicy(
            # SB Option 2: raise -> faces 3bet.
            # user provided order: C, R(4bet), F
            # 40.0% C, 11.8% R, 48.2% F
            vs_threebet_ip=(0.400, 0.482, 0.118),
            # SB is always OOP postflop, but we keep both keys for interface consistency.
            vs_threebet_oop=(0.400, 0.482, 0.118),
        ),
    }


def position_group_8max(pos: Position) -> str:
    if pos in {"UTG", "UTG1"}:
        return "EP"
    if pos in {"LJ", "HJ"}:
        return "MP"
    if pos in {"CO", "BTN"}:
        return "LP"
    if pos in {"SB", "BB"}:
        return "BLIND"
    raise ValueError(f"unknown position: {pos}")


def default_no_4bet_vs_blinds_for_8max() -> set[Position]:
    """
    From user policy: EP and MP do not 4bet vs blind 3bets (only call/fold).
    """
    return {"UTG", "UTG1", "LJ", "HJ"}


def _expand_pairs_for_opener_group(*, opener_group: str) -> list[tuple[Position, Position]]:
    """
    Expand "opener group vs behind positions" into concrete (opener, threebettor) pairs.
    For now: apply to 3bettors behind the opener excluding blinds unless explicitly listed.
    """
    if opener_group == "EP":
        openers: list[Position] = ["UTG", "UTG1"]
    elif opener_group == "MP":
        openers = ["LJ", "HJ"]
    elif opener_group == "LP":
        openers = ["CO", "BTN"]
    else:
        raise ValueError(f"unknown opener_group: {opener_group}")

    behind: list[Position] = ["UTG1", "LJ", "HJ", "CO", "BTN"]
    out: list[tuple[Position, Position]] = []
    for o in openers:
        for t in behind:
            if t == o:
                continue
            out.append((o, t))
    return out


def default_vs_threebet_forced_8max() -> dict[tuple[Position, Position], tuple[set[str], set[str]]]:
    """
    Forced hand-class routing for opener response vs 3bet.

    Policy:
    - AA/KK always 4bet for EP/MP/LP vs non-blinds
    - KQo/KJo/QJo, offsuit weakness (ATo/A9o), plus selected dominated suited Ax fold
      for EP/MP/LP vs non-blinds
    """
    force_4bet = {"AA", "KK"}
    force_fold = {
        "KQo",
        "KJo",
        "QJo",
        "ATo",
        "A9o",
        "A8s",
        "A7s",
        "A6s",
        "A3s",
        "A2s",
    }
    out: dict[tuple[Position, Position], tuple[set[str], set[str]]] = {}
    for opener_group in ["EP", "MP", "LP"]:
        for pair in _expand_pairs_for_opener_group(opener_group=opener_group):
            out[pair] = (set(force_4bet), set(force_fold))
    return out


def default_vs_threebet_hand_splits_8max(
    *,
    cfg: "VsThreeBetHandSplitConfig8Max | None" = None,
) -> dict[tuple[Position, Position], dict[str, tuple[float, float, float]]]:
    """
    Structured per-hand split directives.

    Example inputs (user policy):
    - AQs: 4bet 0.35, call 0.65
    - AQo: 4bet 0.15, call 0.55, fold 0.30
    """
    cfg = cfg or DEFAULT_VS_THREEBET_HAND_SPLIT_CFG_8MAX

    def rcff(r: float, c: float, f: float) -> tuple[float, float, float]:
        return (float(r), float(c), float(f))

    aqs = rcff(cfg.aqs_4bet, 1.0 - float(cfg.aqs_4bet), 0.0)
    aqo = rcff(cfg.aqo_4bet, cfg.aqo_call, 1.0 - float(cfg.aqo_4bet) - float(cfg.aqo_call))

    mostly_4bet = rcff(cfg.mostly_4bet_4bet, 1.0 - float(cfg.mostly_4bet_4bet), 0.0)  # AKs/AKo
    mixed_pair = rcff(cfg.mixed_pair_4bet, 1.0 - float(cfg.mixed_pair_4bet), 0.0)  # QQ/JJ/TT
    mixed_low_ax = rcff(cfg.mixed_low_ax_4bet, 1.0 - float(cfg.mixed_low_ax_4bet), 0.0)  # A5s/A4s (A2s–A8s folded by force_fold)
    mixed_kq_kj_qj = rcff(cfg.mixed_kq_kj_qj_4bet, 1.0 - float(cfg.mixed_kq_kj_qj_4bet), 0.0)  # KQs/KJs/QJs
    mixed_lp_suited = rcff(cfg.mixed_lp_suited_4bet, 1.0 - float(cfg.mixed_lp_suited_4bet), 0.0)  # JTs/T9s
    mostly_call = rcff(cfg.mostly_call_4bet, 1.0 - float(cfg.mostly_call_4bet), 0.0)  # ATs/AJs

    per = {
        # mostly_4bet
        "AKs": mostly_4bet,
        "AKo": mostly_4bet,
        # mixed_core (pairs)
        "QQ": mixed_pair,
        "JJ": mixed_pair,
        "TT": mixed_pair,
        # mixed_core (AQs/AQo already explicit)
        "AQs": aqs,
        "AQo": aqo,
        # mixed_core (low suited wheel / weak suited Ax mixers — A2s/A3s/A6s–A8s are force_fold)
        "A5s": mixed_low_ax,
        "A4s": mixed_low_ax,
        # mixed_core (strong suited realizers)
        "KQs": mixed_kq_kj_qj,
        "KJs": mixed_kq_kj_qj,
        "QJs": mixed_kq_kj_qj,
        # mixed_core (LP pressure hands)
        "JTs": mixed_lp_suited,
        "T9s": mixed_lp_suited,
        # mostly_call
        "ATs": mostly_call,
        "AJs": mostly_call,
    }

    out: dict[tuple[Position, Position], dict[str, tuple[float, float, float]]] = {}
    for opener_group in ["EP", "MP", "LP"]:
        for pair in _expand_pairs_for_opener_group(opener_group=opener_group):
            out[pair] = dict(per)
    return out


@dataclass(frozen=True)
class VsThreeBetHandSplitConfig8Max:
    # Exact user-specified examples.
    aqs_4bet: float = 0.35
    aqo_4bet: float = 0.15
    aqo_call: float = 0.55

    # Bucket frequencies (tunable).
    mostly_4bet_4bet: float = 0.80
    mixed_pair_4bet: float = 0.45
    mixed_low_ax_4bet: float = 0.35
    mixed_kq_kj_qj_4bet: float = 0.20
    mixed_lp_suited_4bet: float = 0.15
    mostly_call_4bet: float = 0.05


DEFAULT_VS_THREEBET_HAND_SPLIT_CFG_8MAX = VsThreeBetHandSplitConfig8Max()


def default_vs_iso_after_limp_policy_8max() -> dict[str, VsIsoAfterLimpPolicy]:
    return {
        "SB": VsIsoAfterLimpPolicy(
            # SB Option 1: call/limp -> faces open raise (BB iso).
            # user provided order: C, R, F
            # 41.9% C, 11.2% R, 46.9% F
            vs_iso=(0.419, 0.469, 0.112),
        )
    }


def default_threebet_policy_8max() -> ThreeBetPolicy:
    # Baseline gap-driven policy. Specific opener-pair overrides can be applied at export time.
    return ThreeBetPolicy(
        base_3bet_combos=60,
        a_3bet_per_gap=3,
        base_call_combos=80,
        b_call_per_gap=30,
        value_frac=0.70,
        small_gap_max=1,
    )


def default_threebet_targets_vs_utg() -> dict[str, tuple[int, int]]:
    """
    Calibration targets (combos out of 1326) when opener is UTG.
    Returns mapping: threebettor -> (target_3bet_combos, target_call_combos).
    """
    return {
        "UTG1": (67, 98),
        "BTN": (78, 257),
    }


def parse_opening_ranges(opening_by_pos: dict[str, str]) -> dict[str, Range]:
    def norm_pos(p: str) -> str:
        p = (p or "").strip()
        if p.upper() == "UTG+1":
            return "UTG1"
        return p

    return {norm_pos(pos): Range.parse_compact(s) for pos, s in opening_by_pos.items()}

