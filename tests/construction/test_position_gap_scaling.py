from __future__ import annotations

from __future__ import annotations

from pathlib import Path

import pytest

from game_tree_build.builder import PREFLOP_ACT_ORDER_8MAX
from game_tree_build.threebet_policy_v2 import pos_gap, total_combos
from tests._export_harness import export_defense_vs_open_spot


@pytest.mark.parametrize("opener", [p for p in PREFLOP_ACT_ORDER_8MAX if p != "BB"])
def test_construction_scales_monotonically_with_position_gap(tmp_path: Path, opener: str) -> None:
    """
    Generalized policy (construction):
      Construction outputs should scale with positional gap, i.e. a later defender should not
      get *less* 3bet/call allocation than an earlier defender (all else equal).

    This captures the intended invariant without overfitting to one matchup or assuming
    the implementation perfectly hits numeric combo targets.
    """
    defenders = [d for d in PREFLOP_ACT_ORDER_8MAX if pos_gap(opener=opener, defender=d) > 0]

    # Only evaluate defenders that are currently policy-derived on both call and 3bet lines.
    defenders = [d for d in defenders if d not in {"BB", "BTN", "SB"}]

    # Need at least 2 to check monotonicity.
    if len(defenders) < 2:
        pytest.skip("not enough derived defenders for monotonic scaling check")

    rows: list[tuple[int, float, float]] = []
    for d in defenders:
        spot = export_defense_vs_open_spot(tmp_path=tmp_path, opener=opener, defender=d)
        g = pos_gap(opener=opener, defender=d)
        rows.append((g, float(total_combos(spot.defender_raise)), float(total_combos(spot.defender_call))))

    rows.sort(key=lambda t: t[0])
    for (g1, r1, c1), (g2, r2, c2) in zip(rows, rows[1:]):
        assert g2 > g1
        assert r2 + 1e-6 >= r1, (opener, (g1, r1), (g2, r2))
        assert c2 + 1e-6 >= c1, (opener, (g1, c1), (g2, c2))

