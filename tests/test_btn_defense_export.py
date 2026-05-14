from __future__ import annotations

import json
from pathlib import Path

import pytest

from game_tree_build.builder import PreflopGameTreeBuilder
from game_tree_build.defaults import (
    DEFAULT_SIZING,
    default_threebet_policy_8max,
    default_vs_iso_after_limp_policy_8max,
    default_vs_threebet_policy_8max,
    parse_opening_ranges,
)
from game_tree_build.exporter import (
    ExportConfig,
    export_open_vs_call_leaf,
    export_open_vs_threebet_tree,
    validate_btn_defense_joint,
)
from game_tree_build.ranges import Range


def test_validate_btn_defense_joint_rejects_over_one() -> None:
    with pytest.raises(ValueError, match="joint frequency"):
        validate_btn_defense_joint(
            call=Range.parse_compact("AA:0.6"),
            raise_=Range.parse_compact("AA:0.5"),
        )


def test_validate_btn_defense_joint_accepts_boundary() -> None:
    validate_btn_defense_joint(
        call=Range.parse_compact("AA:0.4"),
        raise_=Range.parse_compact("AA:0.6"),
    )


def test_export_btn_call_and_threebet_from_joint_dataset(tmp_path: Path) -> None:
    """
    BTN defense should NOT be sourced from a dedicated dataset at export time.

    Changing `btn_defense_vs_open_path` must not change exported BTN ranges; BTN should be derived
    via the same `derive_defense_vs_open` policy used by other non-BB positions.
    """
    btn_json_a = tmp_path / "btn_a.json"
    btn_json_a.write_text(json.dumps({"by_opener": {"UTG": {"call": "72o:1", "raise": "32o:1"}}}), encoding="utf-8")
    btn_json_b = tmp_path / "btn_b.json"
    btn_json_b.write_text(json.dumps({"by_opener": {"UTG": {"call": "AA:1", "raise": "AA:1"}}}), encoding="utf-8")

    opening_by_pos = {"UTG": "AA:1,AKo:1,AQs:1", "BTN": "AA:1,AKo:1,AQs:1"}
    opening_ranges = parse_opening_ranges(opening_by_pos)
    vs3 = default_vs_threebet_policy_8max()
    tb = default_threebet_policy_8max()
    builder = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_ranges,
        vs_threebet_policy=vs3,
        vs_iso_after_limp_policy=default_vs_iso_after_limp_policy_8max(),
    )
    tree = builder.build_open_vs_threebet_tree(opener="UTG", threebettor="BTN")
    out = tmp_path / "out"
    out2 = tmp_path / "out2"
    bb_stub = tmp_path / "bb.json"
    bb_stub.write_text(
        json.dumps({"by_opener": {"UTG": {"call": "22:1", "raise": "AA:1"}}}),
        encoding="utf-8",
    )

    export_open_vs_call_leaf(
        cfg=ExportConfig(out_dir=out),
        opener="UTG",
        caller="BTN",
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_ranges,
        opening_ranges_raw=opening_by_pos,
        bb_defense_db_path=bb_stub,
        btn_defense_vs_open_path=btn_json_a,
        threebet_policy=tb,
    )
    export_open_vs_threebet_tree(
        tree,
        cfg=ExportConfig(out_dir=out),
        opening_ranges=opening_ranges,
        vs_threebet_policy=vs3,
        threebet_policy=tb,
        sizing=DEFAULT_SIZING,
        bb_defense_db_path=bb_stub,
        btn_defense_vs_open_path=btn_json_a,
    )

    export_open_vs_call_leaf(
        cfg=ExportConfig(out_dir=out2),
        opener="UTG",
        caller="BTN",
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_ranges,
        opening_ranges_raw=opening_by_pos,
        bb_defense_db_path=bb_stub,
        btn_defense_vs_open_path=btn_json_b,
        threebet_policy=tb,
    )
    export_open_vs_threebet_tree(
        tree,
        cfg=ExportConfig(out_dir=out2),
        opening_ranges=opening_ranges,
        vs_threebet_policy=vs3,
        threebet_policy=tb,
        sizing=DEFAULT_SIZING,
        bb_defense_db_path=bb_stub,
        btn_defense_vs_open_path=btn_json_b,
    )

    call_leaf = out / "UTG" / "2.1bb" / "BTN" / "Call" / "BTN_range.txt"
    threebet_leaf = out / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "BTN_range.txt"
    call_leaf2 = out2 / "UTG" / "2.1bb" / "BTN" / "Call" / "BTN_range.txt"
    threebet_leaf2 = out2 / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "BTN_range.txt"

    assert Range.parse_compact(call_leaf.read_text(encoding="utf-8")) == Range.parse_compact(
        call_leaf2.read_text(encoding="utf-8")
    )
    assert Range.parse_compact(threebet_leaf.read_text(encoding="utf-8")) == Range.parse_compact(
        threebet_leaf2.read_text(encoding="utf-8")
    )
