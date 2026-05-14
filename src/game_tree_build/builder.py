from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

from .ranges import Range, split_by_fractions, split_by_fractions_with_forced, split_by_fractions_with_hand_splits
from .sizing import PreflopSizing, fmt_bb

Position = Literal["UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
Action = Literal["Open", "Fold", "Call", "3Bet", "4Bet", "Limp", "IsoRaise", "ReRaise"]

# First preflop betting round order (used for range-folder siblings like `ranges/6max_range`).
PREFLOP_ACT_ORDER_8MAX: list[Position] = ["UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB", "BB"]


POSTFLOP_ORDER: list[Position] = ["SB", "BB", "UTG", "UTG1", "LJ", "HJ", "CO", "BTN"]
_POSTFLOP_RANK = {p: i for i, p in enumerate(POSTFLOP_ORDER)}


def is_ip_vs(a: Position, b: Position) -> bool:
    """
    True if a acts later postflop than b (i.e., has position).
    """
    return _POSTFLOP_RANK[a] > _POSTFLOP_RANK[b]


@dataclass(frozen=True)
class VsThreeBetPolicy:
    """
    Fractions are applied to the *opener's opening range mass*.
    """

    vs_threebet_ip: tuple[float, float, float]  # (call, fold, raise/4bet)
    vs_threebet_oop: tuple[float, float, float]  # (call, fold, raise/4bet)


@dataclass(frozen=True)
class VsIsoAfterLimpPolicy:
    """
    Fractions are applied to the limper's limp range mass at the point they face an iso-raise.
    """

    vs_iso: tuple[float, float, float]  # (call, fold, raise/reraise)


@dataclass(frozen=True)
class Node:
    opener: Position
    threebettor: Optional[Position]
    open_to: float
    threebet_to: Optional[float]
    fourbet_to: Optional[float]

    action: Action
    # Ranges at this node for each player that remains in the hand.
    ranges: dict[Position, Range]

    # Simple tree structure (4bet-only cap).
    children: dict[str, "Node"]

    def path_key(self) -> str:
        parts: list[str] = [self.opener, fmt_bb(self.open_to)]
        if self.threebettor and self.threebet_to is not None:
            parts += [self.threebettor, fmt_bb(self.threebet_to)]
        if self.action == "Open":
            parts += [self.opener, "Open"]
        elif self.action == "3Bet":
            parts += [self.threebettor or "?", "3Bet"]
        elif self.action == "4Bet":
            parts += [self.opener, fmt_bb(self.fourbet_to or 0.0), self.threebettor or "?", "Call"]
        else:
            parts += [self.opener, self.action]
        return "/".join(parts)


class PreflopGameTreeBuilder:
    def __init__(
        self,
        *,
        sizing: PreflopSizing,
        opening_ranges: dict[Position, Range],
        vs_threebet_policy: dict[Position, VsThreeBetPolicy],
        vs_threebet_forced: dict[tuple[Position, Position], tuple[set[str], set[str]]] | None = None,
        vs_threebet_hand_splits: dict[tuple[Position, Position], dict[str, tuple[float, float, float]]] | None = None,
        no_4bet_vs_blinds_for: set[Position] | None = None,
        vs_iso_after_limp_policy: dict[Position, VsIsoAfterLimpPolicy] | None = None,
    ) -> None:
        self.sizing = sizing
        self.opening_ranges = opening_ranges
        self.vs_threebet_policy = vs_threebet_policy
        # Mapping: (opener, threebettor) -> (force_4bet, force_fold)
        self.vs_threebet_forced = vs_threebet_forced or {}
        # Mapping: (opener, threebettor) -> {hand: (4bet, call, fold)}.
        self.vs_threebet_hand_splits = vs_threebet_hand_splits or {}
        # If opener in this set and the 3bettor is SB/BB: do not create 4bet branch; 4bet fraction mass is added to call.
        self.no_4bet_vs_blinds_for = no_4bet_vs_blinds_for or set()
        self.vs_iso_after_limp_policy = vs_iso_after_limp_policy or {}

    def build_open_vs_threebet_tree(self, *, opener: Position, threebettor: Position) -> Node:
        """
        Build a minimal preflop tree:
          open -> 3bet -> opener call (stop here)
        """
        open_to = self.sizing.open_to_bb(opener)
        opener_range = self.opening_ranges[opener]

        root = Node(
            opener=opener,
            threebettor=None,
            open_to=open_to,
            threebet_to=None,
            fourbet_to=None,
            action="Open",
            ranges={opener: opener_range},
            children={},
        )

        threebettor_is_ip = is_ip_vs(threebettor, opener)
        threebet_to = self.sizing.threebet_to_bb(open_to_bb=open_to, threebettor_is_ip=threebettor_is_ip)

        n3 = Node(
            opener=opener,
            threebettor=threebettor,
            open_to=open_to,
            threebet_to=threebet_to,
            fourbet_to=None,
            action="3Bet",
            ranges={opener: opener_range},
            children={},
        )
        root.children["3bet"] = n3

        pol = self.vs_threebet_policy.get(opener)
        if pol is None:
            raise KeyError(f"missing vs-3bet policy for opener {opener}")

        call_frac, fold_frac, raise_frac = (pol.vs_threebet_ip if threebettor_is_ip else pol.vs_threebet_oop)

        if opener in self.no_4bet_vs_blinds_for and threebettor in {"SB", "BB"}:
            call_frac = call_frac + raise_frac
            raise_frac = 0.0

        # Opener continuation after facing a 3bet MUST be a split of the opener's open range.
        # VsThreeBetPolicy is only used for this opener response (call/fold/4bet).
        force_4bet, force_fold = self.vs_threebet_forced.get((opener, threebettor), (set(), set()))
        hand_splits = self.vs_threebet_hand_splits.get((opener, threebettor))
        raise_r, call_r, _fold_r = split_by_fractions_with_hand_splits(
            opener_range,
            raise_frac=raise_frac,
            call_frac=call_frac,
            fold_frac=fold_frac,
            force_raise=force_4bet,
            force_fold=force_fold,
            hand_splits=hand_splits,
        )

        n3.children["call"] = Node(
            opener=opener,
            threebettor=threebettor,
            open_to=open_to,
            threebet_to=threebet_to,
            fourbet_to=None,
            action="Call",
            ranges={opener: call_r},
            children={},
        )

        # 4bet branch (tree is capped here).
        if raise_r.total_weight() > 0 and not (opener in self.no_4bet_vs_blinds_for and threebettor in {"SB", "BB"}):
            fourbettor_is_ip = is_ip_vs(opener, threebettor)
            fourbet_to = self.sizing.fourbet_to_bb(threebet_to_bb=threebet_to, fourbettor_is_ip=fourbettor_is_ip)
            n3.children["4bet"] = Node(
                opener=opener,
                threebettor=threebettor,
                open_to=open_to,
                threebet_to=threebet_to,
                fourbet_to=fourbet_to,
                action="4Bet",
                ranges={opener: raise_r},
                children={},
            )

        return root

    def build_sb_limp_vs_bb_iso_tree(self) -> Node:
        """
        SB-only special:
          SB limp -> BB iso-raise -> SB call (stop here)

        Sizing assumptions:
          - BB iso-raise size is treated as SB's open size (3.5bb) for v1.
          - SB reraise size is treated like an OOP 3bet multiplier applied to the iso size.
        """
        limper: Position = "SB"
        iso_raiser: Position = "BB"

        limp_to = 1.0  # completing to 1bb
        sb_range = self.opening_ranges[limper]

        root = Node(
            opener=limper,
            threebettor=None,
            open_to=limp_to,
            threebet_to=None,
            fourbet_to=None,
            action="Limp",
            ranges={limper: sb_range},
            children={},
        )

        iso_to = self.sizing.open_to_bb("SB")
        n_iso = Node(
            opener=limper,
            threebettor=iso_raiser,
            open_to=limp_to,
            threebet_to=iso_to,
            fourbet_to=None,
            action="IsoRaise",
            ranges={limper: sb_range},
            children={},
        )
        root.children["iso"] = n_iso

        pol = self.vs_iso_after_limp_policy.get(limper)
        if pol is None:
            raise KeyError(f"missing vs-iso-after-limp policy for limper {limper}")

        call_frac, fold_frac, raise_frac = pol.vs_iso
        _ = (call_frac, fold_frac, raise_frac)
        c = sb_range

        n_iso.children["call"] = Node(
            opener=limper,
            threebettor=iso_raiser,
            open_to=limp_to,
            threebet_to=iso_to,
            fourbet_to=None,
            action="Call",
            ranges={limper: c},
            children={},
        )

        return root

