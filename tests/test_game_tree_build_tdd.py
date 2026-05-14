from __future__ import annotations

import json
from pathlib import Path

import pytest

from game_tree_build.builder import PREFLOP_ACT_ORDER_8MAX, PreflopGameTreeBuilder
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
from game_tree_build.exporter import (
    ExportConfig,
    _bb_defense_vs_open,
    _load_bb_defense_ranges,
    export_open_vs_call_leaf,
    export_open_vs_threebet_tree,
    export_sb_limp_vs_bb_check_leaf,
    export_sb_limp_vs_bb_iso_call_leaf,
)
from game_tree_build.predefined import parse_predefined_ranges_md
from game_tree_build.ranges import Range, split_by_fractions


OPENERS = ["UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB"]


class ParsedRange:
    def __init__(self, weights: dict[str, float]) -> None:
        self.weights = weights

    @property
    def hands(self) -> set[str]:
        return set(self.weights)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_predefined_baselines() -> dict[str, ParsedRange]:
    md_path = _repo_root() / "src" / "game_tree_build" / "predefined_ranges.md"
    opening_by_pos = parse_predefined_ranges_md(md_path.read_text(encoding="utf-8"))
    return {pos: parse_range_file(text) for pos, text in opening_by_pos.items()}


def _load_bb_defense_base() -> ParsedRange:
    db_path = _repo_root() / "src" / "game_tree_build" / "bb_defense_ranges.json"
    db = json.loads(db_path.read_text(encoding="utf-8"))
    return parse_range_file(db["bb_base_range"])


def _read_parsed(path: Path) -> ParsedRange:
    assert path.exists(), f"missing expected range file: {path}"
    return parse_range_file(path.read_text(encoding="utf-8"))


def parse_range_file(text: str) -> ParsedRange:
    tokens = [tok.strip() for tok in (text or "").replace("\n", ",").split(",")]
    out: dict[str, float] = {}
    for tok in tokens:
        if not tok:
            continue
        if ":" not in tok:
            hand, w = tok, 1.0
        else:
            hand, raw_w = tok.split(":", 1)
            hand = hand.strip()
            w = float(raw_w.strip())
        if hand in out:
            raise ValueError(f"duplicate hand token: {hand}")
        if not (0.0 <= w <= 1.0):
            raise ValueError(f"weight out of bounds for {hand}: {w}")
        if w == 0:
            continue
        out[hand] = w
    return ParsedRange(out)


def _build_full_8max_export(out_dir: Path) -> None:
    predefined = _load_predefined_baselines()
    opening_raw = {p: ",".join(f"{h}:{w}" for h, w in r.weights.items()) for p, r in predefined.items()}
    opening_ranges = parse_opening_ranges(opening_raw)
    vs3 = default_vs_threebet_policy_8max()
    vs3_forced = default_vs_threebet_forced_8max()
    vs3_hand_splits = default_vs_threebet_hand_splits_8max()
    no4bet_vs_blinds_for = default_no_4bet_vs_blinds_for_8max()
    tb = default_threebet_policy_8max()
    vs_iso = default_vs_iso_after_limp_policy_8max()
    builder = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_ranges,
        vs_threebet_policy=vs3,
        vs_threebet_forced=vs3_forced,
        vs_threebet_hand_splits=vs3_hand_splits,
        no_4bet_vs_blinds_for=no4bet_vs_blinds_for,
        vs_iso_after_limp_policy=vs_iso,
    )

    bb_db = _repo_root() / "src" / "game_tree_build" / "bb_defense_ranges.json"
    btn_db = _repo_root() / "src" / "game_tree_build" / "btn_defense_vs_open_ranges.json"

    cfg = ExportConfig(out_dir=out_dir / "8max_range")

    for opener in OPENERS:
        opener_i = PREFLOP_ACT_ORDER_8MAX.index(opener)
        behind = PREFLOP_ACT_ORDER_8MAX[opener_i + 1 :]
        for caller in behind:
            export_open_vs_call_leaf(
                cfg=cfg,
                opener=opener,
                caller=caller,
                sizing=DEFAULT_SIZING,
                opening_ranges=opening_ranges,
                opening_ranges_raw=opening_raw,
                bb_defense_db_path=bb_db,
                btn_defense_vs_open_path=btn_db,
                threebet_policy=tb,
                nonblind_keep_top_frac=0.60,
            )
            tree = builder.build_open_vs_threebet_tree(opener=opener, threebettor=caller)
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

    # SB special lines, mirroring CLI behavior.
    sb_base = opening_ranges["SB"]
    sb_raise, sb_limp, _ = split_by_fractions(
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
        vs_threebet_policy=vs3,
        vs_iso_after_limp_policy=vs_iso,
    )
    builder_limp = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_for_limp,
        vs_threebet_policy=vs3,
        vs_iso_after_limp_policy=vs_iso,
    )
    tree_open = builder_open.build_open_vs_threebet_tree(opener="SB", threebettor="BB")
    tree_limp = builder_limp.build_sb_limp_vs_bb_iso_tree()

    bb_db_data = _load_bb_defense_ranges(bb_db)
    _bb_call_sb, bb_raise_sb = _bb_defense_vs_open(opener="SB", bb_defense_db=bb_db_data)
    export_sb_limp_vs_bb_check_leaf(cfg=cfg, limp_range_sb=opening_for_limp["SB"], bb_range=bb_raise_sb)
    export_sb_limp_vs_bb_iso_call_leaf(tree=tree_limp, cfg=cfg, bb_defense_db_path=bb_db)
    export_open_vs_call_leaf(
        cfg=cfg,
        opener="SB",
        caller="BB",
        sizing=DEFAULT_SIZING,
        opening_ranges=opening_for_open,
        opening_ranges_raw=None,
        bb_defense_db_path=bb_db,
        btn_defense_vs_open_path=btn_db,
        threebet_policy=tb,
    )
    export_open_vs_threebet_tree(
        tree_open,
        cfg=cfg,
        opening_ranges=opening_for_open,
        vs_threebet_policy=vs3,
        threebet_policy=tb,
        sizing=DEFAULT_SIZING,
        bb_defense_db_path=bb_db,
        btn_defense_vs_open_path=btn_db,
    )


def test_red_sb_mass_conservation(tmp_path: Path) -> None:
    out = tmp_path / "ranges"
    _build_full_8max_export(out)

    baseline = _load_predefined_baselines()["SB"]
    sb_paths = [
        out / "8max_range" / "SB" / "1.0bb" / "BB" / "Call" / "SB_range.txt",
        out / "8max_range" / "SB" / "1.0bb" / "BB" / "3.5bb" / "SB" / "Call" / "SB_range.txt",
        out / "8max_range" / "SB" / "3.5bb" / "BB" / "Call" / "SB_range.txt",
        out / "8max_range" / "SB" / "3.5bb" / "BB" / "12.5bb" / "SB" / "Call" / "SB_range.txt",
    ]
    children = [_read_parsed(p) for p in sb_paths]

    summed: dict[str, float] = {}
    for r in children:
        for hand, w in r.weights.items():
            summed[hand] = summed.get(hand, 0.0) + w

    assert set(summed).issubset(set(baseline.weights))
    for hand, w in baseline.weights.items():
        assert summed.get(hand, 0.0) == pytest.approx(w, abs=1e-9), hand


def test_red_sb_range_validity(tmp_path: Path) -> None:
    out = tmp_path / "ranges"
    _build_full_8max_export(out)

    allowed = set()
    for r in _load_predefined_baselines().values():
        allowed |= r.hands

    for p in (out / "8max_range" / "SB").rglob("SB_range.txt"):
        parsed = _read_parsed(p)
        assert parsed.hands.issubset(allowed), f"{p} contains undefined hand classes"


def test_red_bb_ranges_respect_scenario_baselines(tmp_path: Path) -> None:
    out = tmp_path / "ranges"
    _build_full_8max_export(out)

    full_space = set(Range.full().weights)
    bb_defense = _load_bb_defense_base().hands

    bb_limp_iso = _read_parsed(
        out / "8max_range" / "SB" / "1.0bb" / "BB" / "3.5bb" / "SB" / "Call" / "BB_range.txt"
    )
    assert bb_limp_iso.hands.issubset(full_space)

    bb_raise_call = _read_parsed(out / "8max_range" / "SB" / "3.5bb" / "BB" / "Call" / "BB_range.txt")
    bb_raise_3bet = _read_parsed(
        out / "8max_range" / "SB" / "3.5bb" / "BB" / "12.5bb" / "SB" / "Call" / "BB_range.txt"
    )
    assert bb_raise_call.hands.issubset(bb_defense)
    assert bb_raise_3bet.hands.issubset(bb_defense)


def test_red_bb_limp_check_and_raise_are_disjoint_and_complete(tmp_path: Path) -> None:
    out = tmp_path / "ranges"
    _build_full_8max_export(out)

    bb_check = _read_parsed(out / "8max_range" / "SB" / "1.0bb" / "BB" / "Call" / "BB_range.txt")
    bb_raise = _read_parsed(
        out / "8max_range" / "SB" / "1.0bb" / "BB" / "3.5bb" / "SB" / "Call" / "BB_range.txt"
    )

    overlap = set(bb_check.weights) & set(bb_raise.weights)
    assert not overlap, f"BB limp-check and iso-raise ranges overlap: {sorted(overlap)[:10]}"

    full_support = set(Range.full().weights)
    assert set(bb_check.weights) | set(bb_raise.weights) == full_support


def test_red_tree_integrity_and_determinism(tmp_path: Path) -> None:
    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    _build_full_8max_export(out_a)
    _build_full_8max_export(out_b)

    files_a = sorted((out_a / "8max_range").rglob("*_range.txt"))
    files_b = sorted((out_b / "8max_range").rglob("*_range.txt"))
    rel_a = [p.relative_to(out_a) for p in files_a]
    rel_b = [p.relative_to(out_b) for p in files_b]
    assert rel_a == rel_b

    for pa, pb in zip(files_a, files_b):
        assert pa.read_text(encoding="utf-8") == pb.read_text(encoding="utf-8")

    allowed_positions = set(PREFLOP_ACT_ORDER_8MAX)
    pos_rank = {p: i for i, p in enumerate(PREFLOP_ACT_ORDER_8MAX)}
    for p in files_a:
        rel_parts = p.relative_to(out_a / "8max_range").parts
        assert len(rel_parts) in {5, 7, 9}, f"illegal tree depth: {p}"
        opener = rel_parts[0]
        assert opener in allowed_positions
        assert rel_parts[1].endswith("bb")
        villain = rel_parts[2]
        assert villain in allowed_positions
        if opener != "SB":
            assert pos_rank[opener] < pos_rank[villain], f"illegal turn order path: {p}"


def test_red_utg_vs_utg1_forced_4bet_and_fold_policy() -> None:
    """
    Spec for forced routing slice:
    - AA/KK are always 4bet
    - offsuit broadways like KJo/KQo/QJo are folded (not called)

    This is intentionally *hand-based* (not just top-X% by strength ordering).
    """
    utg = Range.parse_compact(
        "AA:1,KK:1,QQ:1,JJ:1,TT:1,99:1,88:1,77:1,66:1,55:1,44:1,"
        "AKs:1,AQs:1,AJs:1,ATs:1,A9s:1,A8s:1,A7s:1,A6s:1,A5s:1,"
        "KQs:1,KJs:1,KTs:1,QJs:1,JTs:1,"
        "AKo:1,AQo:1,KQo:1,KJo:0.25,QJo:0.25,ATo:0.25"
    )
    opening = {"UTG": utg, "UTG1": Range.parse_compact("AA:1")}
    b = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening,
        vs_threebet_policy=default_vs_threebet_policy_8max(),
        vs_threebet_forced=default_vs_threebet_forced_8max(),
        vs_threebet_hand_splits=default_vs_threebet_hand_splits_8max(),
        no_4bet_vs_blinds_for=default_no_4bet_vs_blinds_for_8max(),
        vs_iso_after_limp_policy=default_vs_iso_after_limp_policy_8max(),
    )
    tree = b.build_open_vs_threebet_tree(opener="UTG", threebettor="UTG1")
    n3 = tree.children["3bet"]

    assert "4bet" in n3.children
    fourbet_r = n3.children["4bet"].ranges["UTG"].weights
    call_r = n3.children["call"].ranges["UTG"].weights

    for forced_4b in ["AA", "KK"]:
        assert forced_4b in fourbet_r
        assert forced_4b not in call_r

    for folded in ["KJo", "KQo", "QJo"]:
        assert folded not in call_r


def test_red_aq_structured_splits_apply_ep_vs_btn() -> None:
    utg = Range.parse_compact("AKs:1,AQs:1,AKo:1,AQo:1")
    opening = {"UTG": utg, "BTN": Range.parse_compact("AA:1")}
    forced = default_vs_threebet_forced_8max()
    splits = default_vs_threebet_hand_splits_8max()
    b = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening,
        vs_threebet_policy=default_vs_threebet_policy_8max(),
        vs_threebet_forced=forced,
        vs_threebet_hand_splits=splits,
        no_4bet_vs_blinds_for=default_no_4bet_vs_blinds_for_8max(),
        vs_iso_after_limp_policy=default_vs_iso_after_limp_policy_8max(),
    )
    tree = b.build_open_vs_threebet_tree(opener="UTG", threebettor="BTN")
    n3 = tree.children["3bet"]
    assert "4bet" in n3.children
    fourbet_w = n3.children["4bet"].ranges["UTG"].weights
    call_w = n3.children["call"].ranges["UTG"].weights

    assert fourbet_w.get("AQs", 0.0) == pytest.approx(0.35, abs=1e-9)
    assert call_w.get("AQs", 0.0) == pytest.approx(0.65, abs=1e-9)

    assert fourbet_w.get("AQo", 0.0) == pytest.approx(0.15, abs=1e-9)
    assert call_w.get("AQo", 0.0) == pytest.approx(0.55, abs=1e-9)


def test_red_ak_is_mostly_4bet_not_pure() -> None:
    """
    Policy intent: AK is "mostly 4bet", not necessarily 100%.
    """
    utg = Range.parse_compact("AKs:1,AKo:1")
    opening = {"UTG": utg, "BTN": Range.parse_compact("AA:1")}
    b = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening,
        vs_threebet_policy=default_vs_threebet_policy_8max(),
        vs_threebet_forced=default_vs_threebet_forced_8max(),
        vs_threebet_hand_splits=default_vs_threebet_hand_splits_8max(),
        no_4bet_vs_blinds_for=default_no_4bet_vs_blinds_for_8max(),
        vs_iso_after_limp_policy=default_vs_iso_after_limp_policy_8max(),
    )
    tree = b.build_open_vs_threebet_tree(opener="UTG", threebettor="BTN")
    n3 = tree.children["3bet"]
    assert "4bet" in n3.children
    fourbet_w = n3.children["4bet"].ranges["UTG"].weights
    call_w = n3.children["call"].ranges["UTG"].weights

    assert fourbet_w.get("AKs", 0.0) == pytest.approx(0.80, abs=1e-9)
    assert call_w.get("AKs", 0.0) == pytest.approx(0.20, abs=1e-9)
    assert fourbet_w.get("AKo", 0.0) == pytest.approx(0.80, abs=1e-9)
    assert call_w.get("AKo", 0.0) == pytest.approx(0.20, abs=1e-9)


def test_red_ep_vs_bb_has_no_4bet_branch() -> None:
    utg = Range.parse_compact("AKs:1,AQs:1,AKo:1,AQo:1")
    opening = {"UTG": utg, "BB": Range.parse_compact("AA:1")}
    b = PreflopGameTreeBuilder(
        sizing=DEFAULT_SIZING,
        opening_ranges=opening,
        vs_threebet_policy=default_vs_threebet_policy_8max(),
        vs_threebet_forced=default_vs_threebet_forced_8max(),
        vs_threebet_hand_splits=default_vs_threebet_hand_splits_8max(),
        no_4bet_vs_blinds_for=default_no_4bet_vs_blinds_for_8max(),
        vs_iso_after_limp_policy=default_vs_iso_after_limp_policy_8max(),
    )
    tree = b.build_open_vs_threebet_tree(opener="UTG", threebettor="BB")
    n3 = tree.children["3bet"]
    assert "4bet" not in n3.children


def test_red_opener_uncapped_invariance_and_3bet_guardrail(tmp_path: Path) -> None:
    out = tmp_path / "ranges"
    _build_full_8max_export(out)
    baselines = _load_predefined_baselines()

    # Cross-position UTG consistency at uncapped nodes.
    utg_base = baselines["UTG"]
    utg_i = PREFLOP_ACT_ORDER_8MAX.index("UTG")
    for caller in PREFLOP_ACT_ORDER_8MAX[utg_i + 1 :]:
        p = out / "8max_range" / "UTG" / "2.1bb" / caller / "Call" / "UTG_range.txt"
        assert _read_parsed(p).weights == utg_base.weights

    # Generalized uncapped opener invariance.
    for opener in [p for p in OPENERS if p != "SB"]:
        base = baselines[opener]
        opener_i = PREFLOP_ACT_ORDER_8MAX.index(opener)
        open_to = "2.1bb"
        for caller in PREFLOP_ACT_ORDER_8MAX[opener_i + 1 :]:
            p = out / "8max_range" / opener / open_to / caller / "Call" / f"{opener}_range.txt"
            assert _read_parsed(p).weights == base.weights

    # SB is pre-split into limp/open branches; open branch is therefore capped.
    sb_uncapped = _read_parsed(out / "8max_range" / "SB" / "3.5bb" / "BB" / "Call" / "SB_range.txt")
    assert sb_uncapped.hands.issubset(baselines["SB"].hands)

    # Negative case: after 3bet, opener can shrink.
    utg_vs_btn_after_3bet = _read_parsed(
        out / "8max_range" / "UTG" / "2.1bb" / "BTN" / "7.5bb" / "UTG" / "Call" / "UTG_range.txt"
    )
    assert utg_vs_btn_after_3bet.hands.issubset(utg_base.hands)
