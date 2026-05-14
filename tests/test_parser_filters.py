from __future__ import annotations

from io import StringIO

from parser.gg import filter_and_enrich, iter_hand_blocks, parse_file_to_json, parse_hand_block, to_compact_hand


def _parse_first_hand(block: str) -> dict:
    blocks = list(iter_hand_blocks(StringIO(block)))
    assert len(blocks) == 1
    h = parse_hand_block(blocks[0])
    assert h is not None
    return h


HU_OK_HAND = """
Poker Hand #TM_OK: Tournament #1, Test Hold'em No Limit - Level1(25/50(5)) - 2026/01/01 12:00:00
Table 'T' 2-max Seat #1 is the button
Seat 1: Hero (5000 in chips)
Seat 2: Villain (5000 in chips)
Hero: posts small blind 25
Villain: posts big blind 50
Hero: posts the ante 5
Villain: posts the ante 5
*** HOLE CARDS ***
Dealt to Hero [Ah Kh]
Hero: raises 75 to 100
Villain: calls 50
*** FLOP *** [2c 3d 4h]
Hero: checks
Villain: checks
"""

HERO_FOLD_PREFLOP_HAND = """
Poker Hand #TM_FOLD: Tournament #1, Test Hold'em No Limit - Level1(25/50(5)) - 2026/01/01 12:00:00
Table 'T' 2-max Seat #1 is the button
Seat 1: Hero (5000 in chips)
Seat 2: Villain (5000 in chips)
Hero: posts small blind 25
Villain: posts big blind 50
Hero: posts the ante 5
Villain: posts the ante 5
*** HOLE CARDS ***
Dealt to Hero [7h 2c]
Hero: folds
Villain collected 85 from pot
"""

MW_CONVERTIBLE_OK_HAND = """
Poker Hand #TM_MW_OK: Tournament #1, Test Hold'em No Limit - Level1(25/50(5)) - 2026/01/01 12:00:00
Table 'T' 7-max Seat #3 is the button
Seat 1: Hero (5000 in chips)
Seat 2: VillainAgg (5000 in chips)
Seat 7: ThirdWheel (5000 in chips)
ThirdWheel: posts the ante 5
Hero: posts the ante 5
VillainAgg: posts the ante 5
ThirdWheel: posts small blind 25
Hero: posts big blind 50
*** HOLE CARDS ***
Dealt to Hero [Ah Kh]
VillainAgg: raises 50 to 100
ThirdWheel: calls 75
Hero: calls 50
*** FLOP *** [2c 3d 4h]
ThirdWheel: checks
VillainAgg: bets 150
Hero: calls 150
ThirdWheel: folds
*** TURN *** [2c 3d 4h] [Td]
Hero: checks
VillainAgg: checks
*** RIVER *** [2c 3d 4h Td] [6s]
Hero: checks
VillainAgg: checks
"""

MW_REJECT_TWO_VILLAINS_COMMIT_FLOP = """
Poker Hand #TM_MW_BAD: Tournament #1, Test Hold'em No Limit - Level1(25/50(5)) - 2026/01/01 12:00:00
Table 'T' 7-max Seat #3 is the button
Seat 1: Hero (5000 in chips)
Seat 2: VillainAgg (5000 in chips)
Seat 7: ThirdWheel (5000 in chips)
ThirdWheel: posts the ante 5
Hero: posts the ante 5
VillainAgg: posts the ante 5
ThirdWheel: posts small blind 25
Hero: posts big blind 50
*** HOLE CARDS ***
Dealt to Hero [Ah Kh]
VillainAgg: raises 50 to 100
ThirdWheel: calls 75
Hero: calls 50
*** FLOP *** [2c 3d 4h]
ThirdWheel: checks
VillainAgg: bets 150
Hero: calls 150
ThirdWheel: calls 150
"""

HERO_RAISE_ALL_FOLD_HAND = """
Poker Hand #TM_WALK: Tournament #1, Test Hold'em No Limit - Level1(25/50(5)) - 2026/01/01 12:00:00
Table 'T' 2-max Seat #1 is the button
Seat 1: Hero (5000 in chips)
Seat 2: Villain (5000 in chips)
Hero: posts small blind 25
Villain: posts big blind 50
Hero: posts the ante 5
Villain: posts the ante 5
*** HOLE CARDS ***
Dealt to Hero [Ah Kh]
Hero: raises 75 to 100
Villain: folds
Uncalled bet (50) returned to Hero
Hero collected 105 from pot
"""


def test_exclude_hero_fold_preflop() -> None:
    h = _parse_first_hand(HERO_FOLD_PREFLOP_HAND)
    assert filter_and_enrich(h) is None


def test_exclude_hero_raise_everyone_folds_preflop() -> None:
    h = _parse_first_hand(HERO_RAISE_ALL_FOLD_HAND)
    assert filter_and_enrich(h) is None


def test_keeps_heads_up_flop_hand() -> None:
    h = _parse_first_hand(HU_OK_HAND)
    enriched = filter_and_enrich(h)
    assert enriched is not None
    assert enriched["villain"]["player"] == "Villain"
    assert enriched.get("was_multiway") is False
    assert enriched.get("flop_active_players") == 2


def test_keeps_convertible_three_way_flop() -> None:
    h = _parse_first_hand(MW_CONVERTIBLE_OK_HAND)
    enriched = filter_and_enrich(h)
    assert enriched is not None
    assert enriched["villain"]["player"] == "VillainAgg"
    assert enriched["was_multiway"] is True
    assert enriched["flop_active_players"] == 3


def test_rejects_two_villains_both_matching_flop() -> None:
    h = _parse_first_hand(MW_REJECT_TWO_VILLAINS_COMMIT_FLOP)
    assert filter_and_enrich(h) is None


def test_compact_hand_includes_pf_aggressor_last_raiser() -> None:
    h = _parse_first_hand(HU_OK_HAND)
    enriched = filter_and_enrich(h)
    assert enriched is not None
    compact = to_compact_hand(enriched)
    # Hero opens from BTN in 2-max; last preflop raiser seat label on BTN.
    assert compact.get("pf-aggressor") == "BTN"


def test_compact_hand_sorted_hole_cards_high_rank_first() -> None:
    h = _parse_first_hand(HU_OK_HAND)
    enriched = filter_and_enrich(h)
    assert enriched is not None
    compact = to_compact_hand(enriched)
    assert compact["hh"] == "AhKh"


def test_compact_hand_includes_hero_pos_and_winner_and_villain_hh_if_shown() -> None:
    hand = """
Poker Hand #TM_SHOW: Tournament #1, Test Hold'em No Limit - Level1(25/50(5)) - 2026/01/01 12:00:00
Table 'T' 2-max Seat #1 is the button
Seat 1: Hero (5000 in chips)
Seat 2: Villain (5000 in chips)
Hero: posts small blind 25
Villain: posts big blind 50
Hero: posts the ante 5
Villain: posts the ante 5
*** HOLE CARDS ***
Dealt to Hero [Ah Kh]
Hero: raises 75 to 100
Villain: calls 50
*** FLOP *** [2c 3d 4h]
*** TURN *** [2c 3d 4h] [Td]
*** RIVER *** [2c 3d 4h Td] [6s]
*** SHOWDOWN ***
Hero: shows [Ah Kh]
Villain: shows [7h 7d]
Villain collected 210 from pot
*** SUMMARY ***
Total pot 210 | Rake 0 | Jackpot 0 | Bingo 0 | Fortune 0 | Tax 0
Board [2c 3d 4h Td 6s]
"""
    h = _parse_first_hand(hand)
    enriched = filter_and_enrich(h)
    assert enriched is not None
    compact = to_compact_hand(enriched)
    assert compact.get("hero_pos") == "BTN"
    assert compact.get("villain_pos") == "BB"
    assert compact.get("villain_hh") == "7d7h"
    winners = compact.get("winners")
    assert isinstance(winners, list) and winners
    assert winners[0]["pos"] == "BB"


def test_parse_file_metadata_documents_preflop_filters(tmp_path) -> None:
    p = tmp_path / "one.txt"
    p.write_text(HU_OK_HAND, encoding="utf-8")
    out = parse_file_to_json(str(p))
    f = out["filter"]
    assert f["exclude_hero_folded_preflop"] is True
    assert f["exclude_uncontested_preflop_no_flop"] is True
    assert f["require_flop"] is True
    assert f["allow_convertible_multiway_flop"] is True
    assert f["require_heads_up_at_flop"] is False
    assert "FLOP" in f["notes"]
    assert out["stats"]["hands_convertible_multiway"] == 0


def test_parse_file_convertible_multiway_stats(tmp_path) -> None:
    p = tmp_path / "mixed.txt"
    p.write_text(HU_OK_HAND + "\n\n" + MW_CONVERTIBLE_OK_HAND + "\n", encoding="utf-8")
    out = parse_file_to_json(str(p))
    assert out["stats"]["hands_kept"] >= 2
    assert out["stats"]["hands_convertible_multiway"] == 1


def test_flop_turn_river_board_parsed_when_street_lines_have_trailing_whitespace() -> None:
    """GG exports occasionally carry trailing spaces; street regexes must still match."""
    hand = """
Poker Hand #TM_TRAIL_WS: Tournament #1, Test Hold'em No Limit - Level1(25/50(5)) - 2026/01/01 12:00:00
Table 'T' 2-max Seat #1 is the button
Seat 1: Hero (5000 in chips)
Seat 2: Villain (5000 in chips)
Hero: posts small blind 25
Villain: posts big blind 50
Hero: posts the ante 5
Villain: posts the ante 5
*** HOLE CARDS ***
Dealt to Hero [Ah Kh]
Hero: raises 75 to 100
Villain: calls 50
*** FLOP *** [2c 3d 4h]\t 
Hero: checks
Villain: checks
*** TURN *** [2c 3d 4h] [Td] 
Hero: checks
Villain: checks
*** RIVER *** [2c 3d 4h Td] [6s]  
Hero: checks
Villain: checks
""".strip()
    h = _parse_first_hand(hand)
    assert h["board"] == ["2c", "3d", "4h", "Td", "6s"]
    flop_street = next(a for a in h["actions"] if a.get("name") == "flop" and a.get("type") == "street")
    assert flop_street["board"] == ["2c", "3d", "4h"]


def test_bet_call_and_raise_accept_k_suffix_and_scientific_seat_chips() -> None:
    hand = """
Poker Hand #TM_K_SCI: Tournament #1, Test Hold'em No Limit - Level1(25/50(5)) - 2026/01/01 12:00:00
Table 'T' 2-max Seat #1 is the button
Seat 1: Hero (1.2e4 in chips)
Seat 2: Villain (5e3 in chips)
Hero: posts small blind 25
Villain: posts big blind 50
Hero: posts the ante 5
Villain: posts the ante 5
*** HOLE CARDS ***
Dealt to Hero [Ah Kh]
Hero: raises 75 to 100
Villain: calls 50
*** FLOP *** [2c 3d 4h]
Hero: bets 1.2K
Villain: calls 1200
*** TURN *** [2c 3d 4h] [Td]
Hero: raises 1.5e3 to 3e3
Villain: calls 1500
""".strip()
    h = _parse_first_hand(hand)
    assert h["hero"]["cards"] == ["Ah", "Kh"]
    seats = {s["player"]: s["starting_stack_chips"] for s in h["seats"]}
    assert seats["Hero"] == 12000
    assert seats["Villain"] == 5000
    bets = [a for a in h["actions"] if a.get("type") == "bet"]
    assert bets and bets[0]["amount"] == 1200
    raises = [a for a in h["actions"] if a.get("type") == "raise" and a.get("street") == "turn"]
    assert len(raises) == 1
    assert raises[0]["raise_by"] == 1500
    assert raises[0]["to"] == 3000
