"""
TDD-style regression + GTO-alignment checks for ``data/ranges/8max_range_4bet``.

Targets are derived from ``gto-preflop-ranges-100bb-8max-analysis.md`` and the
tree documentation (blind 3-bet structure, IP 3-bet / OOP defense / OOP 4-bet).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from game_tree_build.eightmax_fourbet_eval import (
    blind_threebet_spots,
    nonblind_ip_threebet_oop_call_fourbet,
    nonblind_threebet_spots,
    parse_range,
    range_pct_of_full_deck,
)
from game_tree_build.range_tree_validation import validators_for_entire_export


def _root() -> Path:
    return Path(__file__).resolve().parents[1] / "data" / "ranges" / "8max_range_4bet"


def _approx(x: float, y: float, *, tol: float = 0.12) -> bool:
    return abs(x - y) <= tol


@pytest.fixture(scope="module")
def fourbet_root() -> Path:
    p = _root()
    if not p.is_dir():
        pytest.skip("no checked-in 8max_range_4bet snapshot")
    return p


def test_export_passes_tree_validators(fourbet_root: Path) -> None:
    report = validators_for_entire_export(fourbet_root)
    assert not report, report


def test_bb_threebet_frequency_rises_through_hj_then_co_beats_btn(fourbet_root: Path) -> None:
    """BB widens vs earlier openers through HJ; CO > BTN (BTN open wider → more flats)."""

    by_opener: dict[str, float] = {}
    for spot, d in blind_threebet_spots(fourbet_root):
        if spot.threebettor != "BB" or spot.threebet_size_bb != "10.5bb":
            continue
        by_opener[spot.opener] = range_pct_of_full_deck(parse_range(d / "BB_range.txt"))

    seq = ["UTG", "UTG1", "LJ", "HJ", "CO"]
    for a, b in zip(seq, seq[1:]):
        assert by_opener[a] < by_opener[b], (a, by_opener[a], b, by_opener[b])
    assert by_opener["CO"] > by_opener["BTN"]


def test_bb_vs_co_threebet_slightly_wider_than_prior_export(fourbet_root: Path) -> None:
    """Analysis: BB vs CO ~8.4–8.5%; we target ~8.15–8.85 after adding low suited play."""

    pct = None
    for spot, d in blind_threebet_spots(fourbet_root):
        if spot.opener == "CO" and spot.threebettor == "BB" and spot.threebet_size_bb == "10.5bb":
            pct = range_pct_of_full_deck(parse_range(d / "BB_range.txt"))
            break
    assert pct is not None
    assert 8.15 <= pct <= 8.85


def test_bb_vs_sb_limp_iso_trimmed_toward_solver_band(fourbet_root: Path) -> None:
    """Analysis: BB iso-raise vs SB limp ~4–5% (down from ~8%)."""

    pct = None
    for spot, d in blind_threebet_spots(fourbet_root):
        if spot.opener == "SB" and spot.open_size_bb == "1.0bb" and spot.threebettor == "BB":
            pct = range_pct_of_full_deck(parse_range(d / "BB_range.txt"))
            break
    assert pct is not None
    assert 4.0 <= pct <= 5.2


def test_sb_threebet_vs_all_rfis_in_analysis_band(fourbet_root: Path) -> None:
    """Analysis: widen SB 3-bets toward ~6–8% vs strong / late opens."""

    for spot, d in blind_threebet_spots(fourbet_root):
        if spot.threebettor != "SB" or spot.threebet_size_bb != "10.5bb":
            continue
        pct = range_pct_of_full_deck(parse_range(d / "SB_range.txt"))
        assert 5.75 <= pct <= 7.2, (spot.opener, pct)


def test_nonblind_section_two_reference_table(fourbet_root: Path) -> None:
    """
    Regression on IP 3-bet / OOP call / OOP 4-bet (stable rows; CO/BTN OOP call
    unchanged by blind-only edits).
    """

    ref: dict[tuple[str, str], tuple[float, float, float]] = {
        ("UTG", "UTG1"): (4.83, 8.22, 3.24),
        ("UTG", "LJ"): (4.83, 8.22, 3.24),
        ("UTG", "HJ"): (4.86, 8.22, 3.24),
        ("UTG", "CO"): (5.01, 8.22, 3.24),
        ("UTG", "BTN"): (5.51, 8.22, 3.24),
        ("UTG1", "LJ"): (4.76, 8.21, 3.37),
        ("UTG1", "HJ"): (4.83, 8.21, 3.37),
        ("UTG1", "CO"): (4.86, 8.21, 3.37),
        ("UTG1", "BTN"): (5.01, 8.21, 3.37),
        ("LJ", "HJ"): (4.76, 8.70, 4.07),
        ("LJ", "CO"): (4.83, 8.70, 4.07),
        ("LJ", "BTN"): (4.86, 8.70, 4.07),
        ("HJ", "CO"): (4.76, 9.48, 4.66),
        ("HJ", "BTN"): (4.83, 9.48, 4.66),
        ("CO", "BTN"): (4.76, 10.43, 5.82),
    }
    for (op, ip), (e_a, e_b, e_c) in ref.items():
        a, b, c = nonblind_ip_threebet_oop_call_fourbet(fourbet_root, op, ip)
        assert c is not None
        assert _approx(a, e_a, tol=0.06), (op, ip, a, e_a)
        assert _approx(b, e_b, tol=0.06), (op, ip, b, e_b)
        assert _approx(c, e_c, tol=0.06), (op, ip, c, e_c)


def test_oop_call_widens_with_opener_position(fourbet_root: Path) -> None:
    """Use BTN as IP 3-bettor so OOP defender is the only moving variable."""

    utg = nonblind_ip_threebet_oop_call_fourbet(fourbet_root, "UTG", "BTN")[1]
    utg1 = nonblind_ip_threebet_oop_call_fourbet(fourbet_root, "UTG1", "BTN")[1]
    lj = nonblind_ip_threebet_oop_call_fourbet(fourbet_root, "LJ", "BTN")[1]
    hj = nonblind_ip_threebet_oop_call_fourbet(fourbet_root, "HJ", "BTN")[1]
    co = nonblind_ip_threebet_oop_call_fourbet(fourbet_root, "CO", "BTN")[1]
    assert utg <= utg1 + 0.02
    assert utg1 < lj < hj < co


def test_ip_threebet_spots_cover_expected_edges(fourbet_root: Path) -> None:
    spots = {(s.opener, s.threebettor) for s, _ in nonblind_threebet_spots(fourbet_root)}
    assert ("UTG", "BTN") in spots
    assert ("CO", "BTN") in spots
    assert len(spots) == 15
