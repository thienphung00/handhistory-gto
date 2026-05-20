from __future__ import annotations

import json
import logging
import tempfile
from pathlib import Path
from typing import Any, Mapping

logger = logging.getLogger(__name__)

from solver_adapter.canonical_spot import spot_metadata
from solver_adapter.line_sizes import (
    flop_configured_pot_bet_pcts,
    primary_flop_bet_pct,
    river_configured_pot_bet_pcts,
    solver_line_string,
    turn_configured_pot_bet_pcts,
)
from solver_adapter.street_sizing import map_line_tokens_to_solver
from solver_adapter.preflight import (
    assert_preflight_within_limits,
    preflight_metrics_dict,
)
from solver_adapter.runner import run_texassolver_script
from solver_adapter.scenario import Scenario, build_scenario_from_compact
from solver_adapter.script import build_solver_script
from solver_adapter.solve_cache import cache_read_result, cache_write_result, solve_script_cache_key
from solver_adapter.solver_export_validate import (
    assert_export_has_required_dealcards_depth,
    export_has_required_dealcards_depth,
    validate_solver_export_for_cache,
)
from solver_adapter.tree_selector import select_tree_spec
from solver_adapter.decision_points import (
    build_decision_summary,
    collect_hero_decision_points,
    compute_range_frequency,
)
from solver_adapter.strategy_extract import (
    action_uniform_shell_fallback,
    assert_probs_approx_closed,
    hero_strategy_row_fallback,
    recommendation_at_solved_spot,
)
from solver_adapter.errors import InvalidSolverOutputError

from compact_hand_schema import (
    SUMMARY_HERO_PREFLOP_ALL_IN_KEY,
    SUMMARY_PREFLOP_LINE_KEY,
    SUMMARY_VILLAIN_PREFLOP_ALL_IN_KEY,
    compact_preflop_line_value,
    normalized_preflop_all_in_flags,
)

def gto_summary_from_result(
    result_json: Mapping[str, Any],
    scenario: Scenario,
    *,
    compact_hand: Mapping[str, Any] | None = None,
    iterations: int,
    accuracy: float,
    threads: int,
    isomorphism: int,
    flop_bet_pct_used: int,
    cache_hit: bool | None = None,
    cache_key: str | None = None,
) -> dict[str, Any]:
    bd_len = len(scenario.board_compact)
    flop_cfg = flop_configured_pot_bet_pcts(
        scenario.flop_line_tokens, default=flop_bet_pct_used, board_len=bd_len
    )
    turn_cfg = turn_configured_pot_bet_pcts(
        scenario.turn_line_tokens, default=75, board_len=bd_len
    )
    river_cfg = river_configured_pot_bet_pcts(
        scenario.river_line_tokens, default=75, board_len=bd_len
    )
    flop_solver = map_line_tokens_to_solver(scenario.flop_line_tokens, "flop")
    turn_solver = map_line_tokens_to_solver(scenario.turn_line_tokens, "turn")
    river_solver = map_line_tokens_to_solver(scenario.river_line_tokens, "river")
    rec = recommendation_at_solved_spot(
        result_json,
        hero_hh=scenario.hero_hh,
        hero_ip=scenario.hero_ip,
        board_compact=scenario.board_compact,
        flop_line_tokens=flop_solver,
        turn_line_tokens=turn_solver,
        river_line_tokens=river_solver,
        configured_flop_bet_pcts=flop_cfg,
        configured_turn_bet_pcts=turn_cfg,
        configured_river_bet_pcts=river_cfg,
        pot_bb=scenario.pot_bb,
    )
    rec_row_fb = hero_strategy_row_fallback()
    rec_uni_fb = action_uniform_shell_fallback()
    bd_n = len(scenario.board_compact)
    if bd_n == 6:
        if scenario.flop_line_tokens:
            node_label = "flop_traversal"
        else:
            node_label = "flop_root"
    elif bd_n == 8:
        if scenario.turn_line_tokens:
            node_label = "turn_traversal"
        else:
            node_label = "turn_root"
    else:
        if scenario.river_line_tokens:
            node_label = "river_traversal"
        else:
            node_label = "river_root"
    line_used = bool(
        scenario.flop_line_tokens or scenario.turn_line_tokens or scenario.river_line_tokens
    )
    assert_probs_approx_closed(rec)
    rec = {k: round(v, 3) for k, v in rec.items()}

    # Range-level action frequencies at this node, aggregated across all solver rows.
    # This intentionally does not affect the existing hero-combo recommendation output.
    range_frequency: list[dict[str, Any]] = []
    try:
        # Use the same node selection for range aggregation as the summary recommendation:
        # traverse to the hero decision node implied by the line tokens & board length.
        from solver_adapter.strategy_extract import (
            _descend_chance_card,
            _hero_decision_node,
            _pot_after_line_tokens,
            _traverse_street_tokens,
            resolve_turn_street_root_after_flop,
        )

        bd = str(scenario.board_compact).strip()
        flop_pot = scenario.pot_bb
        turn_pot = _pot_after_line_tokens(
            flop_pot, flop_solver, configured_bet_pcts=flop_cfg
        ) if flop_pot is not None else None
        river_pot = _pot_after_line_tokens(
            turn_pot, turn_solver, configured_bet_pcts=turn_cfg
        ) if turn_pot is not None else None

        node_for_range: Mapping[str, Any] | None = None
        node_pot: float | None = None
        node_merge_cfg: list[int] = flop_cfg

        if len(bd) == 6:
            node_for_range = _hero_decision_node(result_json, hero_ip=scenario.hero_ip)
            node_pot = flop_pot
            node_merge_cfg = flop_cfg
        else:
            n_turn = resolve_turn_street_root_after_flop(
                result_json,
                board_compact=bd,
                flop_line_tokens=scenario.flop_line_tokens,
                hero_ip=scenario.hero_ip,
                configured_bet_pcts=flop_cfg,
                pot=flop_pot,
            )
            if n_turn is None:
                node_for_range = _hero_decision_node(result_json, hero_ip=scenario.hero_ip)
                node_pot = flop_pot
                node_merge_cfg = flop_cfg
            elif len(bd) == 8:
                node_for_range = _hero_decision_node(n_turn, hero_ip=scenario.hero_ip)
                node_pot = turn_pot
                node_merge_cfg = turn_cfg
            else:
                node_after_turn, _last_hero_turn = _traverse_street_tokens(
                    n_turn,
                    turn_solver,
                    hero_ip=scenario.hero_ip,
                    configured_bet_pcts=turn_cfg,
                    pot=turn_pot,
                )
                if "dealcards" not in node_after_turn:
                    node_for_range = _hero_decision_node(n_turn, hero_ip=scenario.hero_ip)
                    node_pot = turn_pot
                    node_merge_cfg = turn_cfg
                else:
                    n_river = _descend_chance_card(node_after_turn, bd[8:10])
                    node_for_range = _hero_decision_node(n_river, hero_ip=scenario.hero_ip)
                    node_pot = river_pot
                    node_merge_cfg = river_cfg

        if node_for_range is not None:
            range_frequency = compute_range_frequency(
                node_for_range, pot=node_pot, merge_cfg=node_merge_cfg
            )
    except Exception:
        range_frequency = []
    spot = (
        spot_metadata(compact_hand)
        if compact_hand is not None
        else None
    )
    tree = select_tree_spec(scenario)
    dps = collect_hero_decision_points(
        result_json,
        scenario,
        flop_cfg=flop_cfg,
        turn_cfg=turn_cfg,
        river_cfg=river_cfg,
    )
    dsum = build_decision_summary(dps)
    hero_pf_ai, vill_pf_ai = normalized_preflop_all_in_flags(compact_hand)
    return {
        "hand_id": scenario.hand_id,
        "canonical": spot,
        "solve": {
            "tree_id": tree.tree_id,
            "cache_hit": cache_hit,
            "cache_key": cache_key,
        },
        "assumptions": {
            "node": node_label,
            "line_used": line_used,
            "range_policy": "static_8max_preflop",
            "iterations": iterations,
            "accuracy": accuracy,
            "threads": threads,
            "isomorphism": isomorphism,
            "flop_bet_pct": flop_bet_pct_used,
            "flop_bet_pcts_configured": flop_cfg,
            "turn_bet_pct": turn_cfg[0] if turn_cfg else 75,
            "river_bet_pct": river_cfg[0] if river_cfg else 75,
            "turn_bet_pcts_configured": turn_cfg,
            "river_bet_pcts_configured": river_cfg,
            "flop_line_solver": solver_line_string(scenario.flop_line_tokens, "flop") or None,
            "turn_line_solver": solver_line_string(scenario.turn_line_tokens, "turn") or None,
            "river_line_solver": solver_line_string(scenario.river_line_tokens, "river") or None,
        },
        "spot": {
            "board": scenario.board_compact,
            "board_solver": scenario.board_solver,
            "pot_bb": scenario.pot_bb,
            "eff_stack_bb": scenario.eff_stack_bb,
            "pos": scenario.pos,
            "hero_seat": scenario.hero_seat,
            "villain_seat": scenario.villain_seat,
            "hero_ip": scenario.hero_ip,
            "ip_seat": scenario.ip_seat,
            "oop_seat": scenario.oop_seat,
        },
        "hero_hand": scenario.hero_hh,
        SUMMARY_PREFLOP_LINE_KEY: compact_preflop_line_value(compact_hand),
        SUMMARY_HERO_PREFLOP_ALL_IN_KEY: hero_pf_ai,
        SUMMARY_VILLAIN_PREFLOP_ALL_IN_KEY: vill_pf_ai,
        "flop_line": scenario.flop_line_raw,
        "turn_line": scenario.turn_line_raw,
        "river_line": scenario.river_line_raw,
        "recommendation": rec,
        "range_frequency": range_frequency,
        "recommendation_hero_row_fallback": rec_row_fb,
        "recommendation_uniform_action_fallback": rec_uni_fb,
        "decision_points": dps,
        "decision_summary": dsum,
    }


def solve_compact_hand_file(
    path: Path,
    *,
    hand_id: str | None,
    ranges_root: Path,
    output_json: Path | None = None,
    solver_timeout_s: float | None = None,
    iterations: int = 200,
    accuracy: float = 0.5,
    threads: int = 8,
    isomorphism: int = 1,
    cache_dir: Path | None = None,
    preflight_log: bool = False,
    preflight_max_board_cards: int | None = None,
    preflight_max_eff_stack_bb: float | None = None,
    preflight_max_total_action_tokens: int | None = None,
) -> dict[str, Any]:
    """
    End-to-end: compact JSON → scenario → run solver → GTO summary. Requires TEXASSOLVER_BIN.

    Solver knobs default to iterations=200, accuracy=0.5, threads=8, use_isomorphism=1
    (see build_solver_script); override via these keyword arguments when needed.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    hands = data.get("hands")
    if not isinstance(hands, list):
        raise ValueError("compact file must contain hands array")
    hand = None
    if hand_id:
        for h in hands:
            if isinstance(h, dict) and str(h.get("id")) == hand_id:
                hand = h
                break
        if hand is None:
            raise KeyError(f"hand id not found: {hand_id}")
    else:
        if not hands:
            raise ValueError("no hands in file")
        hand = hands[0]
        assert isinstance(hand, dict)

    return solve_compact_hand(
        hand,
        ranges_root=ranges_root,
        output_json=output_json,
        solver_timeout_s=solver_timeout_s,
        iterations=iterations,
        accuracy=accuracy,
        threads=threads,
        isomorphism=isomorphism,
        cache_dir=cache_dir,
        preflight_log=preflight_log,
        preflight_max_board_cards=preflight_max_board_cards,
        preflight_max_eff_stack_bb=preflight_max_eff_stack_bb,
        preflight_max_total_action_tokens=preflight_max_total_action_tokens,
    )


def solve_compact_hand(
    hand: Mapping[str, Any],
    *,
    ranges_root: Path,
    output_json: Path | None = None,
    solver_timeout_s: float | None = None,
    iterations: int = 200,
    accuracy: float = 0.5,
    threads: int = 8,
    isomorphism: int = 1,
    cache_dir: Path | None = None,
    preflight_log: bool = False,
    preflight_max_board_cards: int | None = None,
    preflight_max_eff_stack_bb: float | None = None,
    preflight_max_total_action_tokens: int | None = None,
) -> dict[str, Any]:
    """
    End-to-end: compact hand dict → scenario → run solver → GTO summary. Requires TEXASSOLVER_BIN.
    Used by batch cache warmers to avoid writing temporary files.

    When ``cache_dir`` is set, cache hits return before preflight guard rails are applied.
    Guards apply only when TexasSolver would actually run.
    """
    if not isinstance(hand, Mapping):
        raise TypeError("hand must be a mapping")

    scenario = build_scenario_from_compact(hand, ranges_root=ranges_root)
    if preflight_log:
        pf = preflight_metrics_dict(scenario)
        print(
            "[preflight] "
            f"hand_id={pf['hand_id']} pos={pf['pos']} board_cards={pf['board_cards']} "
            f"eff_stack_bb={pf['eff_stack_bb']} pot_bb={pf['pot_bb']} "
            f"action_tokens={pf['total_action_tokens']} "
            f"(flop={pf['flop_action_tokens']} turn={pf['turn_action_tokens']} "
            f"river={pf['river_action_tokens']})"
        )
    work = Path(tempfile.mkdtemp(prefix="solver_adapter_"))
    out = output_json or (work / "output_result.json")
    script = build_solver_script(
        scenario,
        output_json=out,
        max_iteration=iterations,
        accuracy=accuracy,
        threads=threads,
        use_isomorphism=isomorphism,
    )
    pct = primary_flop_bet_pct(scenario.flop_line_tokens, default=33)
    cache_key: str | None = None
    if cache_dir is not None:
        cache_key = solve_script_cache_key(script)
        cached = cache_read_result(cache_dir, cache_key)
        board = str(scenario.board_compact).strip()
        if cached is not None and not export_has_required_dealcards_depth(cached, board):
            logger.warning(
                "ignoring invalid solver cache hand_id=%s board_len=%d cache_key=%s",
                scenario.hand_id,
                len(board),
                cache_key,
            )
            cached = None
        if cached is not None:
            assert_export_has_required_dealcards_depth(cached, board)
            return gto_summary_from_result(
                cached,
                scenario,
                compact_hand=hand,
                iterations=iterations,
                accuracy=accuracy,
                threads=threads,
                isomorphism=isomorphism,
                flop_bet_pct_used=pct,
                cache_hit=True,
                cache_key=cache_key,
            )
    assert_preflight_within_limits(
        scenario,
        max_board_cards=preflight_max_board_cards,
        max_eff_stack_bb=preflight_max_eff_stack_bb,
        max_total_action_tokens=preflight_max_total_action_tokens,
    )
    run_texassolver_script(
        script_body=script,
        cwd=work,
        timeout_s=solver_timeout_s,
        hand_id=scenario.hand_id,
    )
    raw_text = out.read_text(encoding="utf-8")
    try:
        result = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise InvalidSolverOutputError(
            f"solver produced invalid JSON in {out}: {e}"
        ) from e
    if not isinstance(result, dict):
        preview = raw_text.strip().replace("\n", " ")
        if len(preview) > 200:
            preview = preview[:200] + "…"
        hint = ""
        if preview == "null":
            hint = (
                " Stock TexasSolver writes null when set_dump_rounds 0 (export depth 0). "
                "Rebuild with the patched PCfrSolver or use set_dump_rounds >= 1 (default 2 in script)."
            )
        raise InvalidSolverOutputError(
            f"solver output JSON must be an object; got {type(result).__name__} from {out}. "
            f"First bytes: {preview!r}.{hint}"
        )
    assert_export_has_required_dealcards_depth(result, str(scenario.board_compact).strip())
    cache_schema_ver = validate_solver_export_for_cache(result)
    if cache_dir is not None and cache_key is not None:
        cache_write_result(cache_dir, cache_key, result, schema_version=cache_schema_ver)
    return gto_summary_from_result(
        result,
        scenario,
        compact_hand=hand,
        iterations=iterations,
        accuracy=accuracy,
        threads=threads,
        isomorphism=isomorphism,
        flop_bet_pct_used=pct,
        cache_hit=False,
        cache_key=cache_key,
    )
