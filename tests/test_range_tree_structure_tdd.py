from __future__ import annotations

from pathlib import Path

import pytest

from game_tree_build.builder import PreflopGameTreeBuilder
from game_tree_build.defaults import (
    DEFAULT_SIZING,
    default_no_4bet_vs_blinds_for_8max,
    default_threebet_policy_8max,
    default_vs_iso_after_limp_policy_8max,
    default_vs_threebet_forced_8max,
    default_vs_threebet_hand_splits_8max,
    default_vs_threebet_policy_8max,
    parse_opening_ranges,
)
from game_tree_build.exporter import ExportConfig, export_open_vs_threebet_tree
from game_tree_build.predefined import parse_predefined_ranges_md
from game_tree_build.range_tree_validation import (
    aggregate_hand_frequencies,
    classify_branch_action,
    collect_sibling_ranges,
    compare_range_cap_strength,
    detect_tree_depth,
    frequency_conservation_violations,
    iter_opener_threebet_response_nodes,
    parse_range_file,
    ranges_nearly_equal,
    validators_for_entire_export,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _export_one_open_vs_threebet_spot(tmp_path: Path, *, subtree: str) -> Path:
    md_path = _repo_root() / "src" / "game_tree_build" / "predefined_ranges.md"
    bb_db = _repo_root() / "src" / "game_tree_build" / "bb_defense_ranges.json"
    btn_db = _repo_root() / "src" / "game_tree_build" / "btn_defense_vs_open_ranges.json"

    opening_raw = parse_predefined_ranges_md(md_path.read_text(encoding="utf-8"))
    opening_ranges = parse_opening_ranges(opening_raw)
    opener, threebettor = "UTG1", "BTN"

    builder = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_ranges,
        vs_threebet_policy=default_vs_threebet_policy_8max(),
        vs_threebet_forced=default_vs_threebet_forced_8max(),
        vs_threebet_hand_splits=default_vs_threebet_hand_splits_8max(),
        no_4bet_vs_blinds_for=default_no_4bet_vs_blinds_for_8max(),
        vs_iso_after_limp_policy=default_vs_iso_after_limp_policy_8max(),
    )
    cfg = ExportConfig(out_dir=tmp_path / subtree)
    tree = builder.build_open_vs_threebet_tree(opener=opener, threebettor=threebettor)
    export_open_vs_threebet_tree(
        tree,
        cfg=cfg,
        opening_ranges=opening_ranges,
        vs_threebet_policy=default_vs_threebet_policy_8max(),
        threebet_policy=default_threebet_policy_8max(),
        sizing=DEFAULT_SIZING,
        bb_defense_db_path=bb_db,
        btn_defense_vs_open_path=btn_db,
    )
    return cfg.out_dir


def test_parse_and_classify_infer_depth_without_hardcoded_stack(tmp_path: Path) -> None:
    d = tmp_path / "ranges" / "8max_tree"
    p = (
        d
        / "LJ"
        / "9.77bb"
        / "HJ"
        / "42.51bb"
        / "LJ"
        / "Call"
        / "HJ_range.txt"
    )
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("AA:0.5,KK:0.4", encoding="utf-8")

    rel = p.relative_to(d).parts
    assert detect_tree_depth(rel[:-1]) == 2

    capped = classify_branch_action(range_path_under_tree=rel, player="HJ")
    assert capped is not None
    assert capped.name == "UNCAPPED_AGG"


def test_frequency_conservation_flags_hand_across_true_siblings(tmp_path: Path) -> None:
    root = tmp_path / "8max_range_4bet"
    split = root / "UTG" / "2.05bb" / "CO" / "80.05bb" / "UTG"
    (split / "Call").mkdir(parents=True)
    (split / "50.0bb" / "CO" / "Call").mkdir(parents=True)

    (split / "Call" / "UTG_range.txt").write_text("AA:0.8", encoding="utf-8")
    (split / "50.0bb" / "CO" / "Call" / "UTG_range.txt").write_text("AA:0.5", encoding="utf-8")

    viol = frequency_conservation_violations(root, epsilon=1e-6)
    assert any(v[2] == "AA" for v in viol)


def test_compare_range_cap_strength_detects_identity() -> None:
    shallow = {"AA": 0.7, "72o": 0.2}
    deeper = {"AA": 0.7, "72o": 0.2}
    probs = compare_range_cap_strength(
        shallow,
        deeper,
        premium_set=frozenset({"AA"}),
    )
    assert any("identical" in p for p in probs)


def test_compare_range_cap_strength_uses_combo_weighted_mass() -> None:
    # Raw dict sums are both 1.0, but combo-weighted mass expands (AKs=4 combos, AA=6 combos).
    shallow = {"AKs": 1.0}
    deeper = {"AA": 1.0}
    probs = compare_range_cap_strength(shallow, deeper, premium_set=frozenset({"AA", "AKs"}), epsilon=1e-9)
    assert any("combo-weighted mass expands" in p for p in probs)


def test_compare_range_cap_strength_flags_new_hands_deeper() -> None:
    shallow = {"AKo": 0.5}
    deeper = {"AKo": 0.5, "A5s": 0.1}
    probs = compare_range_cap_strength(shallow, deeper, premium_set=frozenset({"AKo"}), epsilon=1e-9)
    assert any("A5s" in p and "rises deeper" in p for p in probs)


def test_export_utg1_btn_threeb_deep_call_differs_from_shallow(tmp_path: Path) -> None:
    subtree_root = _export_one_open_vs_threebet_spot(tmp_path, subtree="fourbet_utg1_btn")

    shallow = subtree_root / "UTG1" / "2.1bb" / "BTN" / "7.5bb" / "UTG1" / "Call" / "BTN_range.txt"
    assert shallow.is_file()
    siblings = sorted(
        (subtree_root / "UTG1" / "2.1bb" / "BTN" / "7.5bb" / "UTG1").glob("*.*bb")
    )
    assert siblings, "fourbet sizing folder missing"

    deeper = siblings[0] / "BTN" / "Call" / "BTN_range.txt"
    assert deeper.is_file()

    a = parse_range_file(shallow)
    b = parse_range_file(deeper)
    assert not ranges_nearly_equal(a, b, epsilon=1e-9)

    probs = compare_range_cap_strength(a, b, premium_set=frozenset({"AA", "KK", "QQ", "AKs", "AKo"}))
    assert not any("identical" in x for x in probs)


def test_committed_fourbet_snapshot_passes_validators_if_present() -> None:
    snapshot = _repo_root() / "data" / "ranges" / "8max_range_4bet"
    if not snapshot.is_dir():
        pytest.skip("no checked-in 8max_range_4bet snapshot")

    report = validators_for_entire_export(snapshot)
    assert not report


def test_collect_siblings_matches_opener_partitions(tmp_path: Path) -> None:
    subtree_root = _export_one_open_vs_threebet_spot(tmp_path, subtree="fourbet_splits")
    node = subtree_root / "UTG1" / "2.1bb" / "BTN" / "7.5bb" / "UTG1"
    grouped = collect_sibling_ranges(split_node_dir=node, position="UTG1")
    keys = set(grouped.keys())
    assert "call_branch" in keys
    assert any(k.startswith("fourbet::") for k in keys)


def test_aggregate_hand_frequencies_sums() -> None:
    s = aggregate_hand_frequencies({"a": {"AA": 0.25}, "b": {"AA": 0.5, "KK": 1}})
    assert s["AA"] == pytest.approx(0.75)
    assert s["KK"] == pytest.approx(1.0)


def test_iter_opener_threebet_response_nodes_skips_open_only_branches(tmp_path: Path) -> None:
    root = tmp_path / "8max_range_4bet"
    (root / "CO" / "2.1bb" / "BTN" / "Call").mkdir(parents=True)
    (root / "CO" / "2.1bb" / "BTN" / "7.5bb").mkdir(parents=True)

    assert iter_opener_threebet_response_nodes(root) == ()
