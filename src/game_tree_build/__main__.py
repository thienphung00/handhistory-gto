from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .gameplay_exporter import GameplayExportConfig, export_8max_range_from_gameplay
from .builder import PreflopGameTreeBuilder
from .builder import Node, Position
from .builder import PREFLOP_ACT_ORDER_8MAX
from .defaults import (
    DEFAULT_SIZING,
    default_threebet_policy_8max,
    default_vs_iso_after_limp_policy_8max,
    default_no_4bet_vs_blinds_for_8max,
    default_vs_threebet_policy_8max,
    default_vs_threebet_forced_8max,
    default_vs_threebet_hand_splits_8max,
    parse_opening_ranges,
)
from .predefined import parse_predefined_ranges_md
from .exporter import (
    ExportConfig,
    _bb_defense_vs_open,
    _load_bb_defense_ranges,
    export_open_vs_call_leaf,
    export_open_vs_threebet_tree,
    export_sb_limp_vs_bb_check_leaf,
    export_sb_limp_vs_bb_iso_call_leaf,
)
from .ranges import split_by_fractions


def _node_to_dict(n: Node) -> dict:
    return {
        "opener": n.opener,
        "threebettor": n.threebettor,
        "open_to": n.open_to,
        "threebet_to": n.threebet_to,
        "fourbet_to": n.fourbet_to,
        "action": n.action,
        "ranges": {p: r.to_compact_str() for p, r in n.ranges.items()},
        "children": {k: _node_to_dict(c) for k, c in n.children.items()},
    }


def _first_8max_open_vs_threebet_pair() -> tuple[Position, Position]:
    # Deterministic "first" for 8max: earliest opener with the next seat as 3bettor.
    # 8max order (preflop): UTG, UTG1, LJ, HJ, CO, BTN, SB, BB
    return ("UTG", "UTG1")


def _openers_8max_export() -> list[Position]:
    return ["UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB"]


def _export_full_8max_range(
    *,
    out_dir: Path,
    opening_by_pos: dict[str, str],
    opening_ranges: dict[str, object],
    vs3_policy: object,
    vs3_forced: object,
    vs3_hand_splits: object,
    no4bet_vs_blinds_for: set[Position],
    vs_iso_policy: object,
) -> Node:
    """
    Full TexasSolver-style folder export for 8-max: every opener vs every villain behind,
    including open→call leaves, open→3bet→call and open→3bet→4bet lines, and SB specials.
    """
    bb_defense_db = Path(__file__).with_name("bb_defense_ranges.json")
    btn_defense_db = Path(__file__).with_name("btn_defense_vs_open_ranges.json")
    tb_policy = default_threebet_policy_8max()

    builder = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_ranges,  # type: ignore[arg-type]
        vs_threebet_policy=vs3_policy,  # type: ignore[arg-type]
        vs_threebet_forced=vs3_forced,  # type: ignore[arg-type]
        vs_threebet_hand_splits=vs3_hand_splits,  # type: ignore[arg-type]
        no_4bet_vs_blinds_for=no4bet_vs_blinds_for,
        vs_iso_after_limp_policy=vs_iso_policy,  # type: ignore[arg-type]
    )

    cfg = ExportConfig(out_dir=out_dir)
    tree_utg_utg1: Node | None = None

    for opener in _openers_8max_export():
        opener_i = PREFLOP_ACT_ORDER_8MAX.index(opener)
        behind = PREFLOP_ACT_ORDER_8MAX[opener_i + 1 :]
        for caller in behind:
            export_open_vs_call_leaf(
                cfg=cfg,
                opener=opener,
                caller=caller,
                sizing=DEFAULT_SIZING,
                opening_ranges=opening_ranges,  # type: ignore[arg-type]
                opening_ranges_raw=opening_by_pos,
                bb_defense_db_path=bb_defense_db,
                btn_defense_vs_open_path=btn_defense_db,
                threebet_policy=tb_policy,
                nonblind_keep_top_frac=0.60,
            )
            tree = builder.build_open_vs_threebet_tree(opener=opener, threebettor=caller)
            if opener == "UTG" and caller == "UTG1":
                tree_utg_utg1 = tree
            export_open_vs_threebet_tree(
                tree,
                cfg=cfg,
                opening_ranges=opening_ranges,  # type: ignore[arg-type]
                vs_threebet_policy=vs3_policy,
                threebet_policy=tb_policy,
                sizing=DEFAULT_SIZING,
                bb_defense_db_path=bb_defense_db,
                btn_defense_vs_open_path=btn_defense_db,
            )

    sb_base = opening_ranges.get("SB")
    if sb_base is None:
        raise KeyError("missing SB range in opening ranges")

    sb_raise, sb_limp, _sb_fold = split_by_fractions(
        sb_base,
        raise_frac=5.0 / 17.0,
        call_frac=12.0 / 17.0,
        fold_frac=0.0,
    )
    opening_for_open = dict(opening_ranges)
    opening_for_open["SB"] = sb_raise
    opening_for_limp = dict(opening_ranges)
    opening_for_limp["SB"] = sb_limp

    builder_open = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_for_open,  # type: ignore[arg-type]
        vs_threebet_policy=vs3_policy,  # type: ignore[arg-type]
        vs_threebet_forced=vs3_forced,  # type: ignore[arg-type]
        vs_threebet_hand_splits=vs3_hand_splits,  # type: ignore[arg-type]
        no_4bet_vs_blinds_for=no4bet_vs_blinds_for,
        vs_iso_after_limp_policy=vs_iso_policy,  # type: ignore[arg-type]
    )
    builder_limp = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_for_limp,  # type: ignore[arg-type]
        vs_threebet_policy=vs3_policy,  # type: ignore[arg-type]
        vs_threebet_forced=vs3_forced,  # type: ignore[arg-type]
        vs_threebet_hand_splits=vs3_hand_splits,  # type: ignore[arg-type]
        no_4bet_vs_blinds_for=no4bet_vs_blinds_for,
        vs_iso_after_limp_policy=vs_iso_policy,  # type: ignore[arg-type]
    )
    tree_open = builder_open.build_open_vs_threebet_tree(opener="SB", threebettor="BB")
    tree_limp = builder_limp.build_sb_limp_vs_bb_iso_tree()

    bb_db_data = _load_bb_defense_ranges(bb_defense_db)
    _bb_call_sb, bb_raise_sb = _bb_defense_vs_open(opener="SB", bb_defense_db=bb_db_data)
    export_sb_limp_vs_bb_check_leaf(cfg=cfg, limp_range_sb=opening_for_limp["SB"], bb_range=bb_raise_sb)
    export_sb_limp_vs_bb_iso_call_leaf(tree=tree_limp, cfg=cfg, bb_defense_db_path=bb_defense_db)
    export_open_vs_call_leaf(
        cfg=cfg,
        opener="SB",
        caller="BB",
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_for_open,  # type: ignore[arg-type]
        opening_ranges_raw=None,
        bb_defense_db_path=bb_defense_db,
        btn_defense_vs_open_path=btn_defense_db,
        threebet_policy=tb_policy,
    )
    export_open_vs_threebet_tree(
        tree_open,
        cfg=cfg,
        opening_ranges=opening_for_open,  # type: ignore[arg-type]
        vs_threebet_policy=vs3_policy,
        threebet_policy=tb_policy,
        sizing=DEFAULT_SIZING,
        bb_defense_db_path=bb_defense_db,
        btn_defense_vs_open_path=btn_defense_db,
    )

    if tree_utg_utg1 is None:
        raise RuntimeError("expected UTG vs UTG1 tree in full export loop")
    return tree_utg_utg1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build a small preflop game tree (open -> 3bet -> fold/call/4bet).")
    ap.add_argument(
        "--export-gameplay-handhistory-dir",
        required=False,
        help="Directory of GG handhistory .txt files (exports Hero-only empirical 8max preflop tree).",
    )
    ap.add_argument(
        "--export-gameplay-out-dir",
        required=False,
        help="Output directory for gameplay-derived ranges (e.g. data/ranges/8max_range_from_gameplay).",
    )
    ap.add_argument("--opener", required=False, help="Position, e.g. UTG")
    ap.add_argument("--threebettor", required=False, help="Position, e.g. CO")
    ap.add_argument(
        "--sb-vs-bb",
        action="store_true",
        help="Export 4 SB-vs-BB first-layer lines: limp->check, limp->iso->call, open->call, open->3bet->call.",
    )
    ap.add_argument(
        "--auto-first-8max",
        action="store_true",
        help="Build the deterministic first 8max open-vs-3bet tree (UTG opens, UTG1 3bets).",
    )
    ap.add_argument(
        "--opening-ranges-json",
        required=False,
        help="JSON file mapping position -> compact range string",
    )
    ap.add_argument(
        "--opening-ranges-md",
        required=False,
        help="Markdown file: POS: blocks with comma-separated Hand:weight lines (see predefined_ranges.md)",
    )
    ap.add_argument(
        "--dump-tree-json",
        action="store_true",
        help="Dump the full tree structure as JSON (instead of a summarized view).",
    )
    ap.add_argument(
        "--export-ranges-dir",
        required=False,
        help=(
            "Export into a TexasSolver-like folder layout under this directory. "
            "Omit --opener/--threebettor for a full 8-max export (all openers × villains behind; includes 4bet depth). "
            "With both --opener and --threebettor, export only that opener's slice (call leaves behind opener + one 3bet line)."
        ),
    )
    args = ap.parse_args(argv)

    if args.export_gameplay_handhistory_dir and args.export_gameplay_out_dir:
        export_8max_range_from_gameplay(
            cfg=GameplayExportConfig(
                handhistory_dir=Path(args.export_gameplay_handhistory_dir),
                out_dir=Path(args.export_gameplay_out_dir),
            )
        )
        return 0

    if not args.opening_ranges_json and not args.opening_ranges_md:
        ap.error("must provide --opening-ranges-json or --opening-ranges-md")

    export_full_8max = bool(args.export_ranges_dir) and not args.sb_vs_bb and not (args.opener and args.threebettor)

    if args.auto_first_8max:
        opener, threebettor = _first_8max_open_vs_threebet_pair()
    else:
        if args.sb_vs_bb:
            opener, threebettor = "SB", "BB"
        elif export_full_8max:
            opener, threebettor = _first_8max_open_vs_threebet_pair()
        else:
            if not args.opener or not args.threebettor:
                ap.error(
                    "must provide --opener and --threebettor (or use --export-ranges-dir without them for full 8-max, "
                    "or --auto-first-8max, or --sb-vs-bb)"
                )
            opener, threebettor = args.opener, args.threebettor

    if args.opening_ranges_json:
        with open(args.opening_ranges_json, "r", encoding="utf-8") as f:
            opening_by_pos = json.load(f)
    else:
        with open(args.opening_ranges_md, "r", encoding="utf-8") as f:
            opening_by_pos = parse_predefined_ranges_md(f.read())

    opening_ranges = parse_opening_ranges(opening_by_pos)
    vs3_policy = default_vs_threebet_policy_8max()
    vs3_forced = default_vs_threebet_forced_8max()
    vs3_hand_splits = default_vs_threebet_hand_splits_8max()
    no4bet_vs_blinds_for = default_no_4bet_vs_blinds_for_8max()
    vs_iso = default_vs_iso_after_limp_policy_8max()
    tree: Node | None = None
    tree_open: Node | None = None
    tree_limp: Node | None = None

    if args.sb_vs_bb:
        # Split SB combined range into Raise vs Limp portions (5:12 ratio).
        sb_base = opening_ranges.get("SB")
        if sb_base is None:
            raise KeyError("missing SB range in opening ranges")
        sb_raise, sb_limp, _sb_fold = split_by_fractions(
            sb_base,
            raise_frac=5.0 / 17.0,
            call_frac=12.0 / 17.0,
            fold_frac=0.0,
        )
        opening_for_open = dict(opening_ranges)
        opening_for_open["SB"] = sb_raise
        opening_for_limp = dict(opening_ranges)
        opening_for_limp["SB"] = sb_limp

        builder_open = PreflopGameTreeBuilder(
            sizing=DEFAULT_SIZING,
            opening_ranges=opening_for_open,
            vs_threebet_policy=vs3_policy,
            vs_threebet_forced=vs3_forced,
            vs_threebet_hand_splits=vs3_hand_splits,
            no_4bet_vs_blinds_for=no4bet_vs_blinds_for,
            vs_iso_after_limp_policy=vs_iso,
        )
        tree_open = builder_open.build_open_vs_threebet_tree(opener="SB", threebettor="BB")

        builder_limp = PreflopGameTreeBuilder(
            sizing=DEFAULT_SIZING,
            opening_ranges=opening_for_limp,
            vs_threebet_policy=vs3_policy,
            vs_threebet_forced=vs3_forced,
            vs_threebet_hand_splits=vs3_hand_splits,
            no_4bet_vs_blinds_for=no4bet_vs_blinds_for,
            vs_iso_after_limp_policy=vs_iso,
        )
        tree_limp = builder_limp.build_sb_limp_vs_bb_iso_tree()
    elif not export_full_8max:
        builder = PreflopGameTreeBuilder(
            sizing=DEFAULT_SIZING,
            opening_ranges=opening_ranges,
            vs_threebet_policy=vs3_policy,
            vs_threebet_forced=vs3_forced,
            vs_threebet_hand_splits=vs3_hand_splits,
            no_4bet_vs_blinds_for=no4bet_vs_blinds_for,
            vs_iso_after_limp_policy=vs_iso,
        )
        tree = builder.build_open_vs_threebet_tree(opener=opener, threebettor=threebettor)

    if args.export_ranges_dir:
        out_dir = Path(args.export_ranges_dir)
        # Export the "first layer" open->call leaves for all callers behind the opener.
        bb_defense_db = Path(__file__).with_name("bb_defense_ranges.json")
        btn_defense_db = Path(__file__).with_name("btn_defense_vs_open_ranges.json")
        tb_policy = default_threebet_policy_8max()
        try:
            opener_i = PREFLOP_ACT_ORDER_8MAX.index(opener)
        except ValueError:
            opener_i = -1
        callers = PREFLOP_ACT_ORDER_8MAX[opener_i + 1 :] if opener_i >= 0 else ["SB", "BB"]

        if export_full_8max:
            tree = _export_full_8max_range(
                out_dir=out_dir,
                opening_by_pos=opening_by_pos,
                opening_ranges=opening_ranges,
                vs3_policy=vs3_policy,
                vs3_forced=vs3_forced,
                vs3_hand_splits=vs3_hand_splits,
                no4bet_vs_blinds_for=no4bet_vs_blinds_for,
                vs_iso_policy=vs_iso,
            )
        elif args.sb_vs_bb:
            cfg = ExportConfig(out_dir=out_dir)
            bb_db = _load_bb_defense_ranges(bb_defense_db)
            _bb_call_sb, bb_raise_sb = _bb_defense_vs_open(opener="SB", bb_defense_db=bb_db)

            # 1) SB Call (limp/complete) -> BB Checks
            export_sb_limp_vs_bb_check_leaf(
                cfg=cfg,
                limp_range_sb=opening_for_limp["SB"],
                bb_range=bb_raise_sb,
            )

            # 2) SB Call (limp/complete) -> BB Raise (iso) -> SB Call
            export_sb_limp_vs_bb_iso_call_leaf(tree=tree_limp, cfg=cfg, bb_defense_db_path=bb_defense_db)

            # 3) SB Raise (open) -> BB Call
            export_open_vs_call_leaf(
                cfg=cfg,
                opener="SB",
                caller="BB",
                sizing=DEFAULT_SIZING,
                opening_ranges=opening_for_open,
                opening_ranges_raw=None,
                bb_defense_db_path=bb_defense_db,
                btn_defense_vs_open_path=btn_defense_db,
                threebet_policy=tb_policy,
            )

            # 4) SB Raise (open) -> BB Raise (3bet) -> SB Call
            export_open_vs_threebet_tree(
                tree_open,
                cfg=cfg,
                opening_ranges=opening_for_open,
                vs_threebet_policy=vs3_policy,
                threebet_policy=tb_policy,
                sizing=DEFAULT_SIZING,
                bb_defense_db_path=bb_defense_db,
                btn_defense_vs_open_path=btn_defense_db,
            )
        else:
            for caller in callers:
                export_open_vs_call_leaf(
                    cfg=ExportConfig(out_dir=out_dir),
                    opener=opener,
                    caller=caller,
                    sizing=DEFAULT_SIZING,
                    opening_ranges=opening_ranges,
                    opening_ranges_raw=opening_by_pos,
                    bb_defense_db_path=bb_defense_db,
                    btn_defense_vs_open_path=btn_defense_db,
                    threebet_policy=tb_policy,
                    nonblind_keep_top_frac=0.60,
                )
            export_open_vs_threebet_tree(
                tree,
                cfg=ExportConfig(out_dir=out_dir),
                opening_ranges=opening_ranges,
                vs_threebet_policy=vs3_policy,
                threebet_policy=tb_policy,
                sizing=DEFAULT_SIZING,
                bb_defense_db_path=bb_defense_db,
                btn_defense_vs_open_path=btn_defense_db,
            )

    if args.dump_tree_json:
        dump_node = tree_open if args.sb_vs_bb else tree
        if dump_node is None:
            ap.error(
                "--dump-tree-json needs a tree: use full export (--export-ranges-dir without --opener/--threebettor), "
                "or --auto-first-8max, or --opener/--threebettor, or --sb-vs-bb"
            )
        sys.stdout.write(json.dumps(_node_to_dict(dump_node), ensure_ascii=False, indent=2) + "\n")
        return 0

    # Print the key outputs for the opener at the 3bet node.
    base_tree = tree_open if args.sb_vs_bb else tree
    if base_tree is None:
        ap.error("internal: no tree available for summary output")
    n3 = base_tree.children["3bet"]
    out = {
        "open_to": base_tree.open_to,
        "threebet_to": n3.threebet_to,
        "call": n3.children["call"].ranges[base_tree.opener].to_compact_str(),
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

