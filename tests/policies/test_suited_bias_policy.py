from __future__ import annotations

import pytest

from tests._export_harness import export_defense_vs_open_spot
from tests._spots import uncapped_open_spots_8max


_SUITED_OFFSUIT_BROADWAYS: tuple[tuple[str, str], ...] = (
    ("AKs", "AKo"),
    ("AQs", "AQo"),
    ("AJs", "AJo"),
    ("ATs", "ATo"),
    ("KQs", "KQo"),
    ("KJs", "KJo"),
    ("KTs", "KTo"),
    ("QJs", "QJo"),
    ("QTs", "QTo"),
    ("JTs", "JTo"),
    ("T9s", "T9o"),
    ("98s", "98o"),
)


@pytest.mark.parametrize("opener,defender", uncapped_open_spots_8max())
def test_suited_variants_are_not_less_aggressive_than_offsuit_analogs(tmp_path, opener: str, defender: str) -> None:
    """
    Generalized policy:
      For common broadway / playable shapes, the suited variant should not be *less* likely
      to take the aggressive defense action than the offsuit analog.

    This is intentionally structural (shape-based), not tied to one specific position matchup.
    """
    spot = export_defense_vs_open_spot(tmp_path=tmp_path, opener=opener, defender=defender)
    eps = 1e-12
    for suited, offsuit in _SUITED_OFFSUIT_BROADWAYS:
        sw = float(spot.defender_raise.weights.get(suited, 0.0))
        ow = float(spot.defender_raise.weights.get(offsuit, 0.0))
        assert sw + eps >= ow, (opener, defender, suited, offsuit, sw, ow)

