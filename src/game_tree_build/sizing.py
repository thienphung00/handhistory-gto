from __future__ import annotations

from dataclasses import dataclass


def round_to_half_bb(x: float) -> float:
    # Deterministic: ties go away from zero via built-in round on .5? Python rounds to even,
    # so implement explicitly.
    scaled = x * 2.0
    if scaled >= 0:
        n = int(scaled + 0.5)
    else:
        n = int(scaled - 0.5)
    return n / 2.0


def fmt_bb(x: float) -> str:
    # Match existing "11.0bb" style.
    return f"{x:.1f}bb"


@dataclass(frozen=True)
class PreflopSizing:
    open_ip_to_bb: float  # e.g. 2.1
    open_sb_to_bb: float  # e.g. 3.5
    threebet_ip_mult: float  # e.g. 3.5x open
    threebet_oop_mult: float  # e.g. 5.0x open
    fourbet_ip_mult: float  # e.g. 2.2x 3bet
    fourbet_oop_mult: float  # e.g. 2.5x 3bet

    def open_to_bb(self, opener_pos: str) -> float:
        return self.open_sb_to_bb if opener_pos == "SB" else self.open_ip_to_bb

    def threebet_to_bb(self, *, open_to_bb: float, threebettor_is_ip: bool) -> float:
        mult = self.threebet_ip_mult if threebettor_is_ip else self.threebet_oop_mult
        return round_to_half_bb(open_to_bb * mult)

    def fourbet_to_bb(self, *, threebet_to_bb: float, fourbettor_is_ip: bool) -> float:
        mult = self.fourbet_ip_mult if fourbettor_is_ip else self.fourbet_oop_mult
        return round_to_half_bb(threebet_to_bb * mult)

