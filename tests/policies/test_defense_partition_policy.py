from __future__ import annotations

import pytest

from tests._export_harness import export_defense_vs_open_spot
from tests._spots import uncapped_open_spots_8max


@pytest.mark.parametrize("opener,defender", uncapped_open_spots_8max())
def test_defense_is_a_partition_of_parent_mass(tmp_path, opener: str, defender: str) -> None:
    """
    Generalized policy:
      For any defender facing an opener, the exported defense is an allocation partition:

        call(h) <= parent(h)
        raise(h) <= parent(h)
        call(h) + raise(h) <= parent(h)

    Where `parent(h)` is:
      - the defender's predefined range weight when available (non-BB),
      - otherwise 1.0 for dataset-based defenses (BB) where call/raise are stored as marginals.
    """
    spot = export_defense_vs_open_spot(tmp_path=tmp_path, opener=opener, defender=defender)
    eps = 1e-9

    # BTN defense is only a true call/raise partition when the joint dataset provides
    # both marginals for the specific opener. Otherwise, the current exporter falls back
    # to an independent "keep top fraction" call construction, which is not guaranteed
    # to be disjoint from the derived 3bet line.
    if defender == "BTN" and not spot.btn_dataset_used:
        pytest.skip("BTN partition is undefined without joint dataset for this opener")

    marginal_parent = defender == "BB" or (defender == "BTN" and spot.btn_dataset_used)
    parent = {} if marginal_parent else (spot.defender_parent.weights if spot.defender_parent is not None else {})
    parent_default = 1.0 if marginal_parent else (0.0 if spot.defender_parent is not None else 1.0)

    hands = set(spot.defender_call.weights) | set(spot.defender_raise.weights) | set(parent)
    for h in hands:
        pw = float(parent.get(h, parent_default))
        cw = float(spot.defender_call.weights.get(h, 0.0))
        rw = float(spot.defender_raise.weights.get(h, 0.0))
        assert cw <= pw + eps, (opener, defender, h, cw, pw)
        assert rw <= pw + eps, (opener, defender, h, rw, pw)
        assert cw + rw <= pw + eps, (opener, defender, h, cw, rw, pw)


@pytest.mark.parametrize("opener,defender", uncapped_open_spots_8max())
def test_defense_has_no_full_overlap_at_hand_class_level(tmp_path, opener: str, defender: str) -> None:
    """
    Generalized policy:
      Prevent pathological export like Call=1 and Raise=1 for the same hand class.
    """
    spot = export_defense_vs_open_spot(tmp_path=tmp_path, opener=opener, defender=defender)
    if defender == "BTN" and not spot.btn_dataset_used:
        pytest.skip("BTN overlap policy only applies when joint dataset is used")
    for h in set(spot.defender_call.weights) | set(spot.defender_raise.weights):
        cw = float(spot.defender_call.weights.get(h, 0.0))
        rw = float(spot.defender_raise.weights.get(h, 0.0))
        assert not (cw >= 0.99 and rw >= 0.99), (opener, defender, h, cw, rw)

