from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from solver_adapter.canonical_spot import board_texture_bucket, solve_cache_key, spot_metadata, stack_bb_bucket
from solver_adapter.line_sizes import primary_flop_bet_pct, tokenize_flop_line
from solver_adapter.positions import is_hero_ip, parse_pos
from solver_adapter.runner import (
    bundled_console_solver,
    resolve_texassolver_bin,
    resolve_texassolver_timeout_s,
    run_texassolver_script,
)
from solver_adapter.scenario import (
    build_scenario_from_compact,
    normalize_eff_stack_bb,
    normalize_pot_bb,
)
from solver_adapter.script import (
    build_solver_script,
    dump_rounds_for_board_len,
    solver_set_board_solver,
)
from solver_adapter.solve_cache import cache_read_result, solve_script_cache_key
from solver_adapter.tree_selector import select_tree_spec
from solver_adapter.strategy_extract import (
    assert_probs_approx_closed,
    hero_strategy_row_fallback,
    merge_recommendation_to_configured_flop_bets,
    recommendation_at_flop_line,
    recommendation_at_flop_pseudo_root,
    recommendation_at_solved_spot,
    _lookup_prob_row,
    _reset_hero_row_fallback,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _fixture_strategy() -> dict:
    p = _repo_root() / "tests" / "fixtures" / "solver_adapter_fixture_strategy.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _fixture_traversal_flop() -> dict:
    p = _repo_root() / "tests" / "fixtures" / "solver_traversal_flop.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _fixture_traversal_turn() -> dict:
    p = _repo_root() / "tests" / "fixtures" / "solver_traversal_turn.json"
    return json.loads(p.read_text(encoding="utf-8"))


def test_stack_bb_bucket_example_68bb() -> None:
    assert stack_bb_bucket(68) == "65_75bb"


def test_board_texture_low_paired_rainbow_doc_example() -> None:
    assert board_texture_bucket("3h2d3s") == "LOW_PAIRED_RAINBOW"


def test_spot_metadata_doc_style_hand() -> None:
    hand = {
        "id": "TM5905929033",
        "pos": "LJvsSB",
        "hero_seat": "SB",
        "villain_seat": "LJ",
        "pf": "R2_R8_C",
        "s": 68,
        "pf-aggressor": "LJ",
        "fl": {"bd": "3h2d3s", "p": 17, "ln": "B33_F"},
        "hh": "JhJd",
    }
    m = spot_metadata(hand)
    assert m["spot_type"] == "3BP"
    assert m["hero_ip"] is False
    assert m["players"] == 2
    assert m["flop_role"] == "OOP_CALLER"
    assert m["board_texture"] == "LOW_PAIRED_RAINBOW"
    assert m["stack_bb_bucket"] == "65_75bb"
    assert m["canonical_spot_id"].startswith("LJvsSB__3BP__OOP_CALLER__65_75bb__LOW_PAIRED_RAINBOW")
    assert "3BP__OOP_CALLER__65_75bb__LOW_PAIRED_RAINBOW" in solve_cache_key(hand)


def test_parse_pos_utg_vs_bb() -> None:
    assert parse_pos("UTGvsBB") == ("UTG", "BB")
    assert parse_pos("sbvsbb") == ("SB", "BB")


def test_is_hero_ip_heads_up_rules() -> None:
    assert is_hero_ip("UTGvsBB") is True
    assert is_hero_ip("BBvsUTG") is False
    assert is_hero_ip("SBvsBB") is False
    assert is_hero_ip("BBvsSB") is True
    assert is_hero_ip("BTNvsBB") is True
    assert is_hero_ip("UTGvsBB", hero_seat="BB") is False


def test_select_tree_spec_matches_line_primary_bet() -> None:
    path = _repo_root() / "data" / "parsed_sample_compact.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    hand = data["hands"][0]
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    spec = select_tree_spec(sc)
    assert spec.flop_bet_pct == 33
    assert "33" in spec.tree_id


def test_solve_script_cache_key_ignores_dump_result_path() -> None:
    a = "set_pot 1\nstart_solve\ndump_result /tmp/a.json\n"
    b = "set_pot 1\nstart_solve\ndump_result /other/b.json\n"
    assert solve_script_cache_key(a) == solve_script_cache_key(b)


def test_solve_cache_round_trip_then_hit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    runs = {"n": 0}

    def fake_run(
        *,
        script_body: str,
        cwd: Path,
        bin_path=None,
        resource_dir=None,
        timeout_s=None,
        hand_id=None,
        **kwargs: object,
    ) -> None:
        runs["n"] += 1
        for line in script_body.splitlines():
            if line.startswith("dump_result "):
                out = Path(line.split(maxsplit=1)[1].strip())
                out.write_text(json.dumps(_fixture_strategy()), encoding="utf-8")
                break

    monkeypatch.setattr("solver_adapter.api.run_texassolver_script", fake_run)
    from solver_adapter.api import solve_compact_hand_file

    compact = tmp_path / "compact.json"
    compact.write_text(
        json.dumps(
            {
                "hands": [
                    {
                        "id": "H1",
                        "s": 33,
                        "pos": "UTGvsBB",
                        "pf": "R2_C",
                        "fl": {"bd": "4sAcQc", "p": 5, "ln": ""},
                        "hh": "9c9h",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    cache_dir = tmp_path / "cache"
    s1 = solve_compact_hand_file(compact, hand_id=None, ranges_root=rr, cache_dir=cache_dir)
    s2 = solve_compact_hand_file(compact, hand_id=None, ranges_root=rr, cache_dir=cache_dir)
    assert runs["n"] == 1
    assert s1["solve"]["cache_hit"] is False
    assert s1["solve"]["cache_key"] is not None
    assert s2["solve"]["cache_hit"] is True
    assert s2["solve"]["cache_key"] == s1["solve"]["cache_key"]
    assert cache_read_result(cache_dir, s1["solve"]["cache_key"]) is not None


def test_solve_raises_clear_error_when_solver_dump_is_null(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fake_run(
        *,
        script_body: str,
        cwd: Path,
        bin_path=None,
        resource_dir=None,
        timeout_s=None,
        hand_id=None,
        **kwargs: object,
    ) -> None:
        for line in script_body.splitlines():
            if line.startswith("dump_result "):
                out = Path(line.split(maxsplit=1)[1].strip())
                out.write_text("null", encoding="utf-8")
                break

    monkeypatch.setattr("solver_adapter.api.run_texassolver_script", fake_run)
    from solver_adapter.api import solve_compact_hand_file
    from solver_adapter.errors import InvalidSolverOutputError

    compact = tmp_path / "compact.json"
    compact.write_text(
        json.dumps(
            {
                "hands": [
                    {
                        "id": "H1",
                        "s": 33,
                        "pos": "UTGvsBB",
                        "pf": "R2_C",
                        "fl": {"bd": "4sAcQc", "p": 5, "ln": ""},
                        "hh": "9c9h",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    with pytest.raises(InvalidSolverOutputError, match=r"got NoneType"):
        solve_compact_hand_file(compact, hand_id=None, ranges_root=rr, cache_dir=None)


def test_build_scenario_accepts_all_in_stack_string() -> None:
    hand = {
        "id": "A1",
        "s": "all-in",
        "pos": "UTGvsBB",
        "hero_seat": "UTG",
        "villain_seat": "BB",
        "pf": "R2_C",
        "fl": {"bd": "2c3d4h", "p": 6, "ln": ""},
        "hh": "AhKd",
    }
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    assert sc.eff_stack_bb == 1.0


def test_board_and_ranges_from_sample_compact() -> None:
    path = _repo_root() / "data" / "parsed_sample_compact.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    hand = data["hands"][0]
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    assert sc.board_solver == "4s,Ac,Qc"
    assert sc.pot_bb == 5.0
    assert sc.eff_stack_bb == 40.0
    # Ranges are scenario-dependent; premium hands may be allocated to 3bet lines and
    # therefore absent from some flat-call leaves. We only require non-empty ranges.
    assert sc.range_ip.strip()
    assert sc.range_oop.strip()
    assert sc.flop_line_tokens == ["X", "B33", "F"]


def test_script_turn_river_bet_pcts_from_scenario_lines() -> None:
    hand = {
        "id": "T1",
        "s": 40,
        "pos": "UTGvsBB",
        "pf": "R2_C",
        "fl": {
            "bd": "AsKhQsJc",  # through turn
            "p": 12,
            "ln": "X_X",
            "tln": "B50_F",
        },
        "hh": "TdTs",
    }
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    script = build_solver_script(sc, output_json=Path("/tmp/out.json"))
    assert "set_bet_sizes oop,turn,bet,50" in script
    assert "set_board As,Kh,Qs" in script


def test_normalize_pot_bb_half_bb_grid() -> None:
    assert normalize_pot_bb(5.23) == 5.0
    assert normalize_pot_bb(5.26) == 5.5
    assert normalize_pot_bb(13.74) == 13.5


def test_normalize_eff_stack_bb_nearest_bucket_tie_smaller() -> None:
    assert normalize_eff_stack_bb(37.8, raw_s=37.8) == 40.0
    assert normalize_eff_stack_bb(54.1, raw_s=54.1) == 50.0
    assert normalize_eff_stack_bb(91.2, raw_s=91.2) == 100.0
    assert normalize_eff_stack_bb(55.0, raw_s=55.0) == 50.0


def test_script_cache_key_stable_for_same_normalized_pot() -> None:
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    base = {
        "id": "K1",
        "s": 40,
        "pos": "UTGvsBB",
        "pf": "R2_C",
        "fl": {"bd": "4sAcQc", "ln": ""},
        "hh": "9c9h",
    }
    # Both normalize to 5.5 bb (nearest half-bb).
    h1 = {**base, "fl": {**base["fl"], "p": 5.26}}
    h2 = {**base, "fl": {**base["fl"], "p": 5.27}}
    s1 = build_solver_script(
        build_scenario_from_compact(h1, ranges_root=rr), output_json=Path("/tmp/out.json")
    )
    s2 = build_solver_script(
        build_scenario_from_compact(h2, ranges_root=rr), output_json=Path("/tmp/out.json")
    )
    assert solve_script_cache_key(s1) == solve_script_cache_key(s2)


def test_script_cache_key_differs_when_normalized_stack_differs() -> None:
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    h1 = {
        "id": "K2",
        "s": 37,
        "pos": "UTGvsBB",
        "pf": "R2_C",
        "fl": {"bd": "4sAcQc", "p": 5.0, "ln": ""},
        "hh": "9c9h",
    }
    h2 = {**h1, "id": "K3", "s": 54}
    s1 = build_solver_script(
        build_scenario_from_compact(h1, ranges_root=rr), output_json=Path("/tmp/out.json")
    )
    s2 = build_solver_script(
        build_scenario_from_compact(h2, ranges_root=rr), output_json=Path("/tmp/out.json")
    )
    assert solve_script_cache_key(s1) != solve_script_cache_key(s2)


def test_precompute_solver_cache_cli_default_solver_knobs() -> None:
    src = (_repo_root() / "scripts" / "precompute_solver_cache.py").read_text(encoding="utf-8")
    assert 'p.add_argument("--iterations", type=int, default=200)' in src
    assert 'p.add_argument("--accuracy", type=float, default=0.5)' in src
    assert '"--threads"' in src and "default=2" in src
    assert 'p.add_argument("--isomorphism", type=int, default=1)' in src


def test_script_uses_bb_pass_through_and_determinism_flags() -> None:
    path = _repo_root() / "data" / "parsed_sample_compact.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    hand = data["hands"][0]
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    script = build_solver_script(sc, output_json=Path("/tmp/out.json"))
    assert "set_pot 5" in script or "set_pot 5.0" in script
    assert "set_effective_stack 40" in script
    assert "set_board 4s,Ac,Qc" in script
    assert "set_thread_num 8" in script
    assert "set_use_isomorphism 1" in script
    assert "set_max_iteration 200" in script
    assert "set_accuracy 0.5" in script
    assert "set_dump_rounds 2" in script  # 6-char flop board
    assert "set_raise_limit 2" in script
    assert "set_bet_sizes oop,flop,bet,33" in script
    assert "set_bet_sizes ip,flop,bet,33" in script
    assert "set_bet_sizes oop,river,raise" in script or "set_bet_sizes oop,river,raise,100" in script
    assert "set_bet_sizes oop,river,allin" in script
    assert "set_bet_sizes ip,river,allin" in script
    assert ",250" not in script


def test_dump_rounds_scales_with_board_length() -> None:
    assert dump_rounds_for_board_len(6) == 2
    assert dump_rounds_for_board_len(8) == 3
    assert dump_rounds_for_board_len(10) == 4


def test_solver_set_board_defers_unseen_street_cards() -> None:
    assert solver_set_board_solver("4c7h9c3s7c") == "4c,7h,9c"
    assert solver_set_board_solver("3h2d3sTs") == "3h,2d,3s"
    assert solver_set_board_solver("4sAcQc") == "4s,Ac,Qc"


def test_script_dump_rounds_for_river_board() -> None:
    path = (
        _repo_root()
        / "data"
        / "may17_parsed"
        / "GG20260516-1130 - Bounty Hunters Special 2.50 [7-Max]"
        / "GG20260516-1130 - Bounty Hunters Special 2.50 [7-Max].json"
    )
    if not path.is_file():
        pytest.skip("may17 parsed sample not in workspace")
    data = json.loads(path.read_text(encoding="utf-8"))
    hand = next(h for h in data["hands"] if h.get("id") == "TM5958097192")
    rr = _repo_root() / "data" / "ranges" / "8max_range_4bet"
    if not rr.is_dir():
        rr = _repo_root() / "data" / "ranges" / "8max_range"
    sc = build_scenario_from_compact(hand, ranges_root=rr)
    script = build_solver_script(sc, output_json=Path("/tmp/out.json"))
    assert "set_dump_rounds 4" in script
    assert "set_board" in script
    assert sc.board_solver not in script.split("set_board ", 1)[1].split("\n", 1)[0]


def test_primary_flop_bet_pct_from_line_tokens() -> None:
    assert primary_flop_bet_pct(tokenize_flop_line("X_B33_F")) == 33
    assert primary_flop_bet_pct(tokenize_flop_line("B75_C")) == 75


def test_recommendation_oop_hero_uses_root_strategy() -> None:
    root = _fixture_strategy()
    rec = recommendation_at_flop_pseudo_root(root, hero_hh="9c9h", hero_ip=False)
    assert set(rec.keys()) == {"check", "bet_50"}
    assert rec["check"] == pytest.approx(0.4)
    assert rec["bet_50"] == pytest.approx(0.6)
    assert_probs_approx_closed(rec)


def test_recommendation_turn_root_after_xx_selects_turn_card() -> None:
    root = _fixture_traversal_turn()
    rec = recommendation_at_solved_spot(
        root,
        hero_hh="9c9h",
        hero_ip=False,
        board_compact="3h2d3sAh",
        flop_line_tokens=["X", "X"],
        turn_line_tokens=[],
        river_line_tokens=[],
        configured_flop_bet_pcts=[33],
        configured_turn_bet_pcts=[50],
        configured_river_bet_pcts=[50],
    )
    assert rec["check"] == pytest.approx(0.25)
    assert rec["bet_50"] == pytest.approx(0.75)
    assert_probs_approx_closed(rec)


def test_recommendation_turn_line_truncated_dump_empty_childrens() -> None:
    """Shallow dump_result may leave action nodes with strategy but no `childrens` edges."""
    root = json.loads(json.dumps(_fixture_traversal_turn()))
    turn_entry = root["childrens"]["CHECK"]["childrens"]["CHECK"]["dealcards"]["Ah"]
    turn_entry["childrens"] = {}
    rec = recommendation_at_solved_spot(
        root,
        hero_hh="9c9h",
        hero_ip=False,
        board_compact="3h2d3sAh",
        flop_line_tokens=["X", "X"],
        turn_line_tokens=["X"],
        river_line_tokens=[],
        configured_flop_bet_pcts=[33],
        configured_turn_bet_pcts=[50],
        configured_river_bet_pcts=[50],
    )
    assert rec["check"] == pytest.approx(0.25)
    assert rec["bet_50"] == pytest.approx(0.75)
    assert_probs_approx_closed(rec)


def test_recommendation_turn_ip_falls_back_when_line_leads_to_empty_shell() -> None:
    """Traversal can set last_hero to {} after descending into a truncated CHECK child."""
    root = json.loads(json.dumps(_fixture_traversal_turn()))
    ah = root["childrens"]["CHECK"]["childrens"]["CHECK"]["dealcards"]["Ah"]
    ah["childrens"]["CHECK"] = {}
    ah["childrens"]["BET 50.0"] = {}
    rec = recommendation_at_solved_spot(
        root,
        hero_hh="9c9h",
        hero_ip=True,
        board_compact="3h2d3sAh",
        flop_line_tokens=["X", "X"],
        turn_line_tokens=["X"],
        river_line_tokens=[],
        configured_flop_bet_pcts=[33],
        configured_turn_bet_pcts=[50],
        configured_river_bet_pcts=[50],
    )
    assert rec["check"] == pytest.approx(0.25)
    assert rec["bet_50"] == pytest.approx(0.75)
    assert_probs_approx_closed(rec)


def test_recommendation_turn_when_flop_has_no_dealcards_falls_back_to_result_root() -> None:
    """
    TexasSolver may omit `dealcards` on chance nodes; shallow dumps can also strip
    strategy from the last flop-line node. Extraction must fall back to the flop root.
    """
    root = json.loads(json.dumps(_fixture_traversal_turn()))
    ip_after_oop_check = root["childrens"]["CHECK"]
    ip_after_oop_check.pop("strategy", None)
    flop_end = ip_after_oop_check["childrens"]["CHECK"]
    flop_end.pop("dealcards", None)
    flop_end.clear()
    rec = recommendation_at_solved_spot(
        root,
        hero_hh="9c9h",
        hero_ip=True,
        board_compact="3h2d3sAh",
        flop_line_tokens=["X", "X"],
        turn_line_tokens=[],
        river_line_tokens=[],
        configured_flop_bet_pcts=[33],
        configured_turn_bet_pcts=[50],
        configured_river_bet_pcts=[50],
    )
    assert rec == {"check": pytest.approx(0.4), "bet_33": pytest.approx(0.6)}
    assert_probs_approx_closed(rec)


def test_lookup_prob_row_uses_class_average_when_exact_hero_combo_missing() -> None:
    block = {"strategy": {"AcJh": [0.1, 0.9], "AhJs": [0.3, 0.7]}}
    _reset_hero_row_fallback()
    row = _lookup_prob_row(block, "AsJd")
    assert row == [0.2, 0.8]
    assert hero_strategy_row_fallback() == "class_average"


def test_lookup_prob_row_uses_population_mean_when_class_absent() -> None:
    block = {"strategy": {"2c2d": [0.2, 0.8], "3c3d": [0.6, 0.4]}}
    _reset_hero_row_fallback()
    row = _lookup_prob_row(block, "AsJd")
    assert row[0] == pytest.approx(0.4)
    assert row[1] == pytest.approx(0.6)
    assert hero_strategy_row_fallback() == "population_mean"


def test_recommendation_line_oop_hero_bet_fold_matches_root_mix() -> None:
    root = _fixture_traversal_flop()
    rec = recommendation_at_flop_line(
        root,
        ["B33", "F"],
        hero_hh="9c9h",
        hero_ip=False,
        configured_flop_bet_pcts=[33],
    )
    assert rec == {"check": pytest.approx(0.4), "bet_33": pytest.approx(0.6)}
    assert_probs_approx_closed(rec)


def test_recommendation_line_ip_hero_folds_to_oop_bet() -> None:
    root = _fixture_traversal_flop()
    rec = recommendation_at_flop_line(
        root,
        ["B33", "F"],
        hero_hh="9c9h",
        hero_ip=True,
        configured_flop_bet_pcts=[33],
    )
    assert rec == {"fold": pytest.approx(0.25), "call": pytest.approx(0.75)}
    assert_probs_approx_closed(rec)


def test_recommendation_line_oop_xx_when_solver_omits_second_check_child() -> None:
    """Second CHECK may appear in `actions` but be pruned from `childrens` on shallow dumps."""
    root = json.loads(json.dumps(_fixture_traversal_turn()))
    ip_node = root["childrens"]["CHECK"]
    ch = ip_node["childrens"]
    if "CHECK" in ch:
        del ch["CHECK"]
    rec = recommendation_at_flop_line(
        root,
        ["X", "X"],
        hero_hh="9c9h",
        hero_ip=False,
        configured_flop_bet_pcts=[33],
    )
    # Stopped before the second check; last hero node is still the flop root (OOP acted first).
    assert rec["check"] == pytest.approx(0.4)
    assert rec["bet_33"] == pytest.approx(0.6)
    assert_probs_approx_closed(rec)


def test_recommendation_line_ip_fold_when_solver_omits_fold_child() -> None:
    """TexasSolver JSON may omit FOLD under childrens while the line still ends in F."""
    root = json.loads(json.dumps(_fixture_traversal_flop()))
    bet = root["childrens"]["BET 33.0"]
    bet["childrens"] = {"CALL": {}}
    rec = recommendation_at_flop_line(
        root,
        ["B33", "F"],
        hero_hh="9c9h",
        hero_ip=True,
        configured_flop_bet_pcts=[33],
    )
    assert rec == {"fold": pytest.approx(0.25), "call": pytest.approx(0.75)}
    assert_probs_approx_closed(rec)


def test_recommendation_line_empty_delegates_to_pseudo_root_ip() -> None:
    root = _fixture_traversal_flop()
    a = recommendation_at_flop_line(
        root,
        [],
        hero_hh="9c9h",
        hero_ip=True,
        configured_flop_bet_pcts=[33],
    )
    b = recommendation_at_flop_pseudo_root(
        root, hero_hh="9c9h", hero_ip=True, configured_flop_bet_pcts=[33]
    )
    assert a == b


def test_recommendation_line_oop_three_street_fold_to_ip_bet() -> None:
    root = _fixture_traversal_flop()
    rec = recommendation_at_flop_line(
        root,
        ["X", "B33", "F"],
        hero_hh="9c9h",
        hero_ip=False,
        configured_flop_bet_pcts=[33],
    )
    assert rec == {"fold": pytest.approx(0.15), "call": pytest.approx(0.85)}
    assert_probs_approx_closed(rec)


def test_recommendation_ip_partial_line_after_oop_check() -> None:
    root = _fixture_traversal_flop()
    rec = recommendation_at_flop_line(
        root,
        ["X"],
        hero_hh="9c9h",
        hero_ip=True,
        configured_flop_bet_pcts=[33],
    )
    assert rec == {"check": pytest.approx(0.11), "bet_33": pytest.approx(0.89)}
    assert_probs_approx_closed(rec)


def test_recommendation_ip_hero_descends_check_branch() -> None:
    root = _fixture_strategy()
    rec = recommendation_at_flop_pseudo_root(root, hero_hh="9c9h", hero_ip=True)
    assert rec == {"bet_33": pytest.approx(0.25), "check": pytest.approx(0.75)}
    assert_probs_approx_closed(rec)


def test_merge_nonconfigured_bet_mass_into_nearest_configured_size() -> None:
    rec = {"check": 0.9, "bet_2": 0.08, "bet_33": 0.02}
    merged = merge_recommendation_to_configured_flop_bets(rec, configured_pot_pcts=[33])
    assert merged == {"check": pytest.approx(0.9), "bet_33": pytest.approx(0.10)}
    assert_probs_approx_closed(merged)


def test_recommendation_uses_actions_order_not_childrens_key_order() -> None:
    """
    TexasSolver output lists strategy in `actions` order; `childrens` may permute keys.
    """
    root = {
        "node_type": "action_node",
        "childrens": {
            "CHECK": {
                "node_type": "action_node",
                "actions": ["CHECK", "BET 2.0", "BET 33.0"],
                "childrens": {
                    "BET 2.0": {},
                    "BET 33.0": {},
                    "CHECK": {},
                },
                "strategy": {
                    "strategy": {
                        "9c9h": [0.9, 0.08, 0.02],
                    }
                },
            }
        },
        "strategy": {"strategy": {"9c9h": [1.0, 0.0]}},
    }
    rec = recommendation_at_flop_pseudo_root(
        root, hero_hh="9c9h", hero_ip=True, configured_flop_bet_pcts=None
    )
    assert rec == {
        "check": pytest.approx(0.9),
        "bet_2": pytest.approx(0.08),
        "bet_33": pytest.approx(0.02),
    }
    rec_merged = recommendation_at_flop_pseudo_root(
        root, hero_hh="9c9h", hero_ip=True, configured_flop_bet_pcts=[33]
    )
    assert rec_merged == {"check": pytest.approx(0.9), "bet_33": pytest.approx(0.10)}


def test_hero_hand_suit_swap_lookup() -> None:
    root = {
        "node_type": "action_node",
        "childrens": {"CHECK": {}, "BET 1.0": {}},
        "strategy": {"strategy": {"9h9c": [0.1, 0.9]}},
    }
    rec = recommendation_at_flop_pseudo_root(root, hero_hh="9c9h", hero_ip=False)
    assert rec["check"] == pytest.approx(0.1)


def test_hero_hand_class_suitedness_fallback_lookup() -> None:
    """
    Some solver dumps / range tooling may collapse suitedness and key both 75o/75s as a single class.
    We should still find a strategy row for an exact combo like "7s5c".
    """
    root = {
        "node_type": "action_node",
        "childrens": {"CHECK": {}, "BET 1.0": {}},
        "strategy": {"strategy": {"75s": [0.2, 0.8]}},
    }
    rec = recommendation_at_flop_pseudo_root(root, hero_hh="7s5c", hero_ip=False)
    assert rec["check"] == pytest.approx(0.2)


def test_resolve_texassolver_timeout_default_when_env_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SOLVER_ADAPTER_TIMEOUT_S", raising=False)
    assert resolve_texassolver_timeout_s(None) == 3600.0


def test_resolve_texassolver_timeout_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOLVER_ADAPTER_TIMEOUT_S", "7200")
    assert resolve_texassolver_timeout_s(None) == 7200.0


def test_resolve_texassolver_timeout_explicit_overrides_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOLVER_ADAPTER_TIMEOUT_S", "9999")
    assert resolve_texassolver_timeout_s(120.0) == 120.0


def test_resolve_texassolver_timeout_unlimited_explicit_zero() -> None:
    assert resolve_texassolver_timeout_s(0) is None
    assert resolve_texassolver_timeout_s(-0.5) is None


def test_resolve_texassolver_timeout_unlimited_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for v in ("0", "none", "NONE", "unlimited"):
        monkeypatch.setenv("SOLVER_ADAPTER_TIMEOUT_S", v)
        assert resolve_texassolver_timeout_s(None) is None


def test_solve_compact_forwards_solver_timeout_s(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    recorded: dict[str, object] = {}

    def fake_run(
        *,
        script_body: str,
        cwd: Path,
        bin_path=None,
        resource_dir=None,
        timeout_s=None,
        hand_id=None,
        **kwargs: object,
    ) -> None:
        recorded["timeout_s"] = timeout_s
        for line in script_body.splitlines():
            if line.startswith("dump_result "):
                out = Path(line.split(maxsplit=1)[1].strip())
                out.write_text(json.dumps(_fixture_strategy()), encoding="utf-8")
                break

    monkeypatch.setattr("solver_adapter.api.run_texassolver_script", fake_run)
    from solver_adapter.api import solve_compact_hand_file

    compact = tmp_path / "compact.json"
    compact.write_text(
        json.dumps(
            {
                "hands": [
                    {
                        "id": "H_EMPTY_LINE",
                        "s": 33,
                        "pos": "UTGvsBB",
                        "pf": "R2_C",
                        "fl": {"bd": "4sAcQc", "p": 5, "ln": ""},
                        "hh": "9c9h",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    solve_compact_hand_file(compact, hand_id=None, ranges_root=rr, solver_timeout_s=8812.0)
    assert recorded["timeout_s"] == 8812.0


def test_run_texassolver_script_passes_resolved_timeout_to_subprocess(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rd = tmp_path / "resources"
    rd.mkdir()
    fake_bin = tmp_path / "console_solver"
    fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_bin.chmod(0o755)
    monkeypatch.delenv("TEXASSOLVER_BIN", raising=False)
    seen: dict[str, object] = {}

    class FakeStdout:
        def readline(self) -> str:
            return ""

    class FakeProc:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def __enter__(self) -> FakeProc:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def wait(self, timeout=None):
            seen["wait_timeout"] = timeout
            return 0

        stdout = FakeStdout()

    monkeypatch.setattr("solver_adapter.runner.subprocess.Popen", FakeProc)
    run_texassolver_script(
        script_body="set_max_iteration 1\n",
        bin_path=fake_bin,
        resource_dir=rd,
        cwd=tmp_path,
        timeout_s=42.0,
    )
    assert seen["wait_timeout"] == 42.0


def test_run_texassolver_script_sigkill_maps_to_solver_adapter_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from solver_adapter.errors import SolverAdapterError

    rd = tmp_path / "resources"
    rd.mkdir()
    fake_bin = tmp_path / "console_solver"
    fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_bin.chmod(0o755)
    monkeypatch.delenv("TEXASSOLVER_BIN", raising=False)

    class FakeStdout:
        def readline(self) -> str:
            return ""

    class FakeProc:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def __enter__(self) -> FakeProc:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def wait(self, timeout=None):
            return -9

        stdout = FakeStdout()

    monkeypatch.setattr("solver_adapter.runner.subprocess.Popen", FakeProc)
    with pytest.raises(SolverAdapterError, match="SIGKILL"):
        run_texassolver_script(
            script_body="set_max_iteration 1\n",
            bin_path=fake_bin,
            resource_dir=rd,
            cwd=tmp_path,
            timeout_s=10.0,
        )


def test_resolve_texassolver_bin_uses_bundled_console_when_env_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = bundled_console_solver()
    if not bundle.is_file():
        pytest.skip("vendored TexasSolver console_solver not present")
    monkeypatch.delenv("TEXASSOLVER_BIN", raising=False)
    monkeypatch.delenv("TEXASSOLVER_VER_BIN", raising=False)
    monkeypatch.delenv("DISABLE_BUNDLED_TEXASSOLVER", raising=False)
    got = resolve_texassolver_bin(explicit=None)
    assert got.resolve() == bundle.resolve()


def test_cli_solve_requires_texassolver_bin() -> None:
    repo = _repo_root()
    compact = repo / "data" / "parsed_sample_compact.json"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(repo / "src")
    env["DISABLE_BUNDLED_TEXASSOLVER"] = "1"
    env["TEXASSOLVER_BIN"] = ""
    env.pop("TEXASSOLVER_VER_BIN", None)
    r = subprocess.run(
        [sys.executable, "-m", "solver_adapter", str(compact), "--solve"],
        cwd=str(repo),
        env=env,
        capture_output=True,
        text=True,
    )
    out = json.loads(r.stdout)
    assert "error" in out
    assert "TEXASSOLVER" in out["error"]["message"]


@pytest.mark.slow
def test_live_texassolver_smoke_if_env_configured() -> None:
    if not os.environ.get("TEXASSOLVER_BIN", "").strip():
        pytest.skip(
            "TEXASSOLVER_BIN not set (point it at console_solver, e.g. "
            "<repo>/external_solver/TexasSolver-master/TexasSolver-v0.2.0-MacOs/console_solver)"
        )
    from solver_adapter.api import solve_compact_hand_file

    path = _repo_root() / "data" / "parsed_sample_compact.json"
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    summary = solve_compact_hand_file(path, hand_id=None, ranges_root=rr)
    assert summary["assumptions"]["node"] == "flop_traversal"
    assert summary["assumptions"]["line_used"] is True
    assert summary["solve"]["tree_id"].startswith("heads_up__flop_primary_")
    assert summary["assumptions"]["iterations"] == 200
    assert summary["assumptions"]["accuracy"] == 0.5
    assert summary["assumptions"]["threads"] == 8
    assert summary["assumptions"]["isomorphism"] == 1
    assert "recommendation" in summary
