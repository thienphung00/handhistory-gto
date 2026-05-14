from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from game_tree_build.builder import PreflopGameTreeBuilder, Position
from game_tree_build.defaults import (
    DEFAULT_SIZING,
    default_threebet_policy_8max,
    default_vs_iso_after_limp_policy_8max,
    default_no_4bet_vs_blinds_for_8max,
    default_vs_threebet_policy_8max,
    default_vs_threebet_forced_8max,
    default_vs_threebet_hand_splits_8max,
    parse_opening_ranges,
)
from game_tree_build.exporter import ExportConfig, export_open_vs_call_leaf, export_open_vs_threebet_tree
from game_tree_build.predefined import parse_predefined_ranges_md
from game_tree_build.ranges import Range


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class SpotExport:
    opener: Position
    defender: Position
    defender_call: Range
    defender_raise: Range
    defender_parent: Range | None
    btn_dataset_used: bool


def export_defense_vs_open_spot(*, tmp_path: Path, opener: Position, defender: Position) -> SpotExport:
    """
    Produce defender call + defender 3bet ranges for a single (opener, defender) spot using
    the project's default policies and exporter layout.

    Returns `defender_parent` when the defender has a predefined "open range" (i.e., non-BB).
    """
    repo = _repo_root()
    md_path = repo / "src" / "game_tree_build" / "predefined_ranges.md"
    opening_raw = parse_predefined_ranges_md(md_path.read_text(encoding="utf-8"))
    opening_ranges = parse_opening_ranges(opening_raw)

    vs3 = default_vs_threebet_policy_8max()
    vs3_forced = default_vs_threebet_forced_8max()
    vs3_hand_splits = default_vs_threebet_hand_splits_8max()
    no4bet_vs_blinds_for = default_no_4bet_vs_blinds_for_8max()
    tb = default_threebet_policy_8max()
    builder = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_ranges,
        vs_threebet_policy=vs3,
        vs_threebet_forced=vs3_forced,
        vs_threebet_hand_splits=vs3_hand_splits,
        no_4bet_vs_blinds_for=no4bet_vs_blinds_for,
        vs_iso_after_limp_policy=default_vs_iso_after_limp_policy_8max(),
    )

    bb_db = repo / "src" / "game_tree_build" / "bb_defense_ranges.json"
    btn_db = repo / "src" / "game_tree_build" / "btn_defense_vs_open_ranges.json"
    btn_dataset_used = False
    if defender == "BTN" and btn_db.exists():
        try:
            import json

            btn_data = json.loads(btn_db.read_text(encoding="utf-8"))
            btn_dataset_used = bool(((btn_data.get("by_opener") or {}).get(opener)) is not None)
        except Exception:
            btn_dataset_used = False

    out = tmp_path / "out"
    cfg = ExportConfig(out_dir=out / "8max_range")

    export_open_vs_call_leaf(
        cfg=cfg,
        opener=opener,
        caller=defender,
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_ranges,
        opening_ranges_raw=opening_raw,
        bb_defense_db_path=bb_db,
        btn_defense_vs_open_path=btn_db,
        threebet_policy=tb,
    )

    tree = builder.build_open_vs_threebet_tree(opener=opener, threebettor=defender)
    export_open_vs_threebet_tree(
        tree,
        cfg=cfg,
        opening_ranges=opening_ranges,
        vs_threebet_policy=vs3,
        threebet_policy=tb,
        sizing=DEFAULT_SIZING,
        bb_defense_db_path=bb_db,
        btn_defense_vs_open_path=btn_db,
    )

    call_path = out / "8max_range" / opener / f"{tree.open_to:.1f}bb" / defender / "Call" / f"{defender}_range.txt"
    raise_path = (
        out
        / "8max_range"
        / opener
        / f"{tree.open_to:.1f}bb"
        / defender
        / f"{tree.children['3bet'].threebet_to:.1f}bb"
        / opener
        / "Call"
        / f"{defender}_range.txt"
    )
    defender_call = Range.parse_compact(call_path.read_text(encoding="utf-8"))
    defender_raise = Range.parse_compact(raise_path.read_text(encoding="utf-8"))

    defender_parent = opening_ranges.get(defender)
    return SpotExport(
        opener=opener,
        defender=defender,
        defender_call=defender_call,
        defender_raise=defender_raise,
        defender_parent=defender_parent,
        btn_dataset_used=btn_dataset_used,
    )

