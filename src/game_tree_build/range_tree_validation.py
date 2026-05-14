from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from enum import Enum
from pathlib import Path

from game_tree_build.builder import PREFLOP_ACT_ORDER_8MAX, Position


class BranchAction(Enum):
    """Semantic category for an exported player's range label at this tree branch."""

    UNCAPPED_AGG = "uncapped_agg"
    CAPPED_PASSIVE_CALL = "capped_passive_call"


_BB_DIR_RE = re.compile(r"^(?P<n>\d+(?:\.\d+)?)bb$")
_POSITION_SET: frozenset[str] = frozenset(PREFLOP_ACT_ORDER_8MAX)
_RANGE_SUFFIX = "_range.txt"

_HAND_RE = re.compile(r"^(?P<r1>[2-9TJQKA])(?P<r2>[2-9TJQKA])(?P<suited>[so])?$")


def combos_for_hand(hand: str) -> int:
    """
    Return number of distinct card combos for an abstract hand label.

    Supports:
    - Pairs: ``AA`` -> 6
    - Suited: ``AKs`` -> 4
    - Offsuit: ``AKo`` -> 12
    """

    m = _HAND_RE.match(hand.strip())
    if not m:
        # Keep validator robust for extended labels; treat unknowns as 1 combo.
        return 1

    r1 = m.group("r1")
    r2 = m.group("r2")
    suited = m.group("suited")

    if r1 == r2:
        return 6
    if suited == "s":
        return 4
    if suited == "o":
        return 12
    # Unsuited / "both" notation isn't used in this repo; treat as 16 (AK) as a safe upper bound.
    return 16


def combo_weighted_mass(range_map: Mapping[str, float]) -> float:
    return sum(float(w) * combos_for_hand(str(h)) for h, w in range_map.items())


def compare_lineage_monotonicity(
    parent: Mapping[str, float],
    child: Mapping[str, float],
    *,
    epsilon: float = 5e-3,
) -> list[str]:
    """
    Enforce lineage invariants for conditional strategy frequencies:

    - Per-hand monotonicity: child(h) <= parent(h) for every h
    - Combo-weighted mass monotonicity: Sum_h child(h)*Combos(h) <= Sum_h parent(h)*Combos(h)
    """

    problems: list[str] = []

    pm = combo_weighted_mass(parent)
    cm = combo_weighted_mass(child)
    if pm > epsilon and cm - pm > epsilon:
        problems.append(f"combo-weighted mass expands deeper ({cm:g}) vs shallow ({pm:g})")

    for h, cw in sorted(((str(k), float(v)) for k, v in child.items()), key=lambda kv: kv[0]):
        pw = float(parent.get(h, 0.0))
        if cw > pw + epsilon:
            problems.append(f"hand {h} frequency rises deeper ({cw:g} vs {pw:g})")

    return problems


def detect_tree_depth(relative_parts: Sequence[str]) -> int:
    return sum(1 for p in relative_parts if _BB_DIR_RE.match(str(p)))


def _player_from_filename(name: str) -> str | None:
    if not name.endswith(_RANGE_SUFFIX):
        return None
    return name[: -len(_RANGE_SUFFIX)]


def classify_branch_action(
    *,
    range_path_under_tree: Sequence[str],
    player: Position,
) -> BranchAction | None:
    """
    Classify capped vs uncapped aggression for ``player`` at ``range_path_under_tree``

    Components should be RELATIVE segments under ``<tree>/<subtree>/``, including the ending
    ``<POS>_range.txt`` component.
    """

    parts = tuple(range_path_under_tree)
    if len(parts) < 2:
        return None

    fname = parts[-1]
    if _player_from_filename(fname) != player:
        return None

    segments = parts[:-1]
    opener = segments[0]
    if opener not in _POSITION_SET:
        return None

    bb_count = detect_tree_depth(segments)

    # <OPEN>/<OPENbb>/<OTHER>/Call/...
    if bb_count == 1 and len(segments) >= 3 and segments[-1] == "Call":
        other = segments[-2]
        if other not in _POSITION_SET:
            return None
        if player == opener:
            return BranchAction.UNCAPPED_AGG
        if player == other:
            return BranchAction.CAPPED_PASSIVE_CALL

    # <OPEN>/<OPENbb>/<THREE>/<THREEbb>/<OPEN>/Call/...
    if bb_count == 2 and len(segments) >= 5 and segments[-1] == "Call":
        three_bettor = segments[2]
        responder = segments[-2]
        if three_bettor not in _POSITION_SET or responder not in _POSITION_SET:
            return None
        if responder != opener:
            return None
        if player == three_bettor:
            return BranchAction.UNCAPPED_AGG
        if player == opener:
            return BranchAction.CAPPED_PASSIVE_CALL

    # <OPEN>/<OPENbb>/<THREE>/<THREEbb>/<OPEN>/<FOURbb>/<THREE>/Call/
    if bb_count == 3 and len(segments) >= 7 and segments[-1] == "Call":
        tb = segments[-2]
        four_seg = segments[-3]
        if tb not in _POSITION_SET:
            return None
        if not _BB_DIR_RE.match(four_seg):
            return None
        if player == opener:
            return BranchAction.UNCAPPED_AGG
        if player == tb:
            return BranchAction.CAPPED_PASSIVE_CALL

    return None


def classify_file(*, subtree_root: Path, range_file: Path, player: Position) -> BranchAction | None:
    try:
        rel = range_file.resolve().relative_to(subtree_root.resolve())
    except ValueError:
        return None
    return classify_branch_action(range_path_under_tree=rel.parts, player=player)


def parse_range_file(path: Path) -> dict[str, float]:
    if not path.is_file():
        return {}

    text = (path.read_text(encoding="utf-8") or "").strip()
    if not text:
        return {}

    out: dict[str, float] = {}
    for tok in re.split(r"[\s,]+", text):
        tok = tok.strip()
        if not tok:
            continue
        if ":" in tok:
            hand, ws = tok.split(":", 1)
            hand = hand.strip()
            try:
                ww = float(ws.strip())
            except ValueError as e:
                raise ValueError(f"bad weight token {tok!r} in {path}") from e
        else:
            hand, ww = tok, 1.0

        if not hand:
            raise ValueError(f"empty hand token {tok!r} in {path}")
        if not math.isfinite(ww) or ww < 0 or ww > 1:
            raise ValueError(f"weight out of [0,1] for {hand!r}: {ww} in {path}")
        if ww == 0:
            continue
        if hand in out:
            raise ValueError(f"duplicate hand {hand!r} in {path}")
        out[hand] = ww
    return out


def players_with_ranges(call_dir: Path) -> tuple[str, ...]:
    players: list[str] = []
    for fp in sorted(call_dir.glob(f"*{_RANGE_SUFFIX}")):
        p = _player_from_filename(fp.name)
        if p:
            players.append(p)
    return tuple(players)


def collect_sibling_ranges(*, split_node_dir: Path, position: str) -> dict[str, dict[str, float]]:
    """Load labelled marginal ranges across ``Call`` and each ``*.bb/*/Call`` extension."""

    out: dict[str, dict[str, float]] = {}

    shallow = split_node_dir / "Call" / f"{position}{_RANGE_SUFFIX}"
    if shallow.is_file():
        out["call_branch"] = parse_range_file(shallow)

    for xbb in sorted(split_node_dir.iterdir(), key=lambda p: (p.name, str(p))):
        if xbb.name == "Call":
            continue
        if not xbb.is_dir() or not _BB_DIR_RE.match(xbb.name):
            continue
        for inner in sorted(xbb.iterdir(), key=lambda p: p.name):
            if not inner.is_dir():
                continue
            lf = inner / "Call" / f"{position}{_RANGE_SUFFIX}"
            if lf.is_file():
                out[f"fourbet::{xbb.name}"] = parse_range_file(lf)
                break

    return out


def aggregate_hand_frequencies(sibling_ranges: Mapping[str, Mapping[str, float]]) -> dict[str, float]:
    acc: dict[str, float] = {}
    for _label, rng in sibling_ranges.items():
        for hand, freq in rng.items():
            acc[hand] = acc.get(hand, 0.0) + float(freq)
    return acc


def ranges_nearly_equal(a: Mapping[str, float], b: Mapping[str, float], *, epsilon: float = 1e-6) -> bool:
    keys = set(a.keys()) | set(b.keys())
    for k in keys:
        if abs(float(a.get(k, 0.0)) - float(b.get(k, 0.0))) > epsilon:
            return False
    return True


def compare_range_cap_strength(
    shallow_call: Mapping[str, float],
    deeper_call: Mapping[str, float],
    *,
    epsilon: float = 1e-6,
    premium_set: frozenset[str],
) -> list[str]:
    """
    Structural monotonicity: deeper capped lines tighten vs continuation.

    Canonical invariants:
    - Per-hand: Reach_child(h) <= Reach_parent(h) for all h
    - Combo-weighted mass shrinks with depth
    """

    problems: list[str] = []

    sm = combo_weighted_mass(shallow_call)
    dm = combo_weighted_mass(deeper_call)
    if sm > epsilon and dm - sm > epsilon:
        problems.append(f"combo-weighted mass expands deeper ({dm:g}) vs shallow ({sm:g})")

    # Always enforce per-hand monotonicity for all hands present in the deeper node.
    problems.extend(compare_lineage_monotonicity(shallow_call, deeper_call, epsilon=epsilon))

    # Keep legacy premium hints (useful for human-friendly error messages).
    for h in sorted(premium_set):
        sf = float(shallow_call.get(h, 0.0))
        df = float(deeper_call.get(h, 0.0))
        if df > sf + epsilon:
            problems.append(f"premium {h} frequency rises deeper ({df:g} vs {sf:g})")

    if shallow_call == deeper_call:
        problems.append("deeper capped range dict-identical to shallower capped line")
    elif ranges_nearly_equal(shallow_call, deeper_call):
        problems.append("deeper capped range numerically identical to shallower capped line")

    return problems


PREMIUM_STRONG_DEFAULT: frozenset[str] = frozenset({"AA", "KK", "QQ", "AKs", "AKo"})
PREMIUM_WIDE_DEFAULT: frozenset[str] = frozenset({"AA", "KK", "QQ", "JJ", "AKs", "AQs", "AKo"})


def validate_uncapped_aggressive(range_map: Mapping[str, float]) -> list[str]:
    probs: list[str] = []

    tot = sum(float(v) for v in range_map.values())
    if tot < 0.12:
        return probs

    anchored = False
    for h in PREMIUM_STRONG_DEFAULT:
        if float(range_map.get(h, 0.0)) >= 0.38 - 1e-12:
            anchored = True
            break
    if not anchored:
        probs.append(
            "uncapped aggressive export expects at least one core premium AA/KK/QQ/AKs/AKo "
            "with frequency roughly >= 0.38 when present"
        )

    if sum(float(v) for v in range_map.values()) <= 1e-12:
        probs.append("uncapped aggression range is effectively empty")

    return probs


def validate_capped_passive_relative_to_agg_hint(
    capped: Mapping[str, float],
    *,
    sibling_agg: Mapping[str, float],
    epsilon: float = 5e-3,
    premium_floor_for_pure_warning: float = 0.99,
) -> list[str]:
    """
    Mixed-strategy bookkeeping for a player's capped branch vs sibling aggressive masses that sit in
    neighbouring folders (`sibling_agg` is marginal weight on the aggression line).
    """

    probs: list[str] = []

    agg_mass = sum(float(v) for v in sibling_agg.values())
    capped_mass = sum(float(v) for v in capped.values())

    _ = capped_mass + agg_mass  # placeholders for extensions (fold absorbs remainder)

    for h in PREMIUM_STRONG_DEFAULT | PREMIUM_WIDE_DEFAULT:
        cw = float(capped.get(h, 0.0))
        aw = float(sibling_agg.get(h, 0.0))

        if cw > 1.0 + epsilon:
            probs.append(f"{h} capped frequency inconsistent (>1)")
            continue

        if aw <= epsilon and cw >= premium_floor_for_pure_warning:
            pass  # aggression fully shed that premium; capped may keep remainder

        elif aw > epsilon:
            combined = cw + aw
            if combined > 1.0 + epsilon:
                probs.append(f"{h} capped+aggressive sibling mass {combined:g} exceeds 1.0")
            elif cw >= premium_floor_for_pure_warning and aw >= 0.12:
                probs.append(
                    f"premium {h} appears pure-named capped ({cw:g}) while aggressive sibling still "
                    f"ALLOCATES meaningful mass ({aw:g}) — migrate toward aggression/fold mixes"
                )

    return probs


def is_opener_threebet_response_rel_parts(rel_parts: tuple[str, ...]) -> bool:
    """
    Matches export nodes where the opener repeats at the end::

        <OPENER>/<openbb>/<THREEBETTOR>/<threebb>/<OPENER>/

    Excludes the unrelated case where ``Call`` sits next to a sizing folder one step
    after an open (those are different decision points).
    """

    if len(rel_parts) != 5:
        return False
    opener, open_bb, three_b, tb_bb, closer = rel_parts
    if opener != closer or opener not in _POSITION_SET or three_b not in _POSITION_SET:
        return False
    if not (_BB_DIR_RE.match(open_bb) and _BB_DIR_RE.match(tb_bb)):
        return False
    if open_bb == "1.0bb":
        return False
    return True


def iter_opener_threebet_response_nodes(tree_subdir: Path) -> tuple[Path, ...]:
    """
    Same as the historical ``iter_split_nodes``, but restricted to true preflop::
    open → 3bet → (opener response) split points.
    """

    out: list[Path] = []
    if not tree_subdir.is_dir():
        return tuple(out)

    for node in sorted(p for p in tree_subdir.rglob("*") if p.is_dir()):
        rel = node.relative_to(tree_subdir).parts
        if not is_opener_threebet_response_rel_parts(rel):
            continue
        children = [c.name for c in node.iterdir() if c.is_dir()]
        if "Call" not in children:
            continue
        if any(_BB_DIR_RE.match(c) for c in children):
            out.append(node)
    return tuple(out)


def frequency_conservation_violations(tree_subdir: Path, *, epsilon: float = 5e-3) -> list[tuple[str, str, str, float]]:
    viol: list[tuple[str, str, str, float]] = []
    if not tree_subdir.is_dir():
        return viol

    for split_node in iter_opener_threebet_response_nodes(tree_subdir):
        call_dir = split_node / "Call"
        if not call_dir.is_dir():
            continue

        players = players_with_ranges(call_dir)
        if not players:
            continue

        opener_pos = split_node.name
        for pos in players:
            if str(pos) != str(opener_pos):
                continue

            siblings = collect_sibling_ranges(split_node_dir=split_node, position=str(pos))
            if len(siblings) < 2:
                continue

            summed = aggregate_hand_frequencies(siblings)
            for hand, mass in summed.items():
                if mass > 1.0 + epsilon:
                    viol.append((str(split_node), str(pos), str(hand), float(mass)))
    return viol


def violations_nested_capped_threebettor(
    tree_subdir: Path,
    *,
    epsilon: float = 5e-3,
    premium_set: frozenset[str] = PREMIUM_STRONG_DEFAULT,
) -> list[tuple[str, str]]:
    """
    For every opener-response split node::

        <ROOT>/<OPEN>/.../<THREEbb>/<OPEN>/

    compare ``THREE`` defender ``Call`` file vs defender ``Call`` after deepest ``*_bb/*/Call``.
    """

    probs: list[tuple[str, str]] = []

    if not tree_subdir.is_dir():
        return probs

    for split_node in iter_opener_threebet_response_nodes(tree_subdir):
        opener = split_node.name
        if opener not in _POSITION_SET:
            continue

        three_b = split_node.parts[-3]
        if three_b not in _POSITION_SET:
            continue

        shallow_fp = split_node / "Call" / f"{three_b}{_RANGE_SUFFIX}"
        if not shallow_fp.is_file():
            continue

        siblings = collect_sibling_ranges(split_node_dir=split_node, position=str(three_b))
        shallow = siblings.get("call_branch")
        if not shallow:
            continue

        for label, deeper in siblings.items():
            if label == "call_branch":
                continue
            deep_rel = ""
            if label.startswith("fourbet::"):
                xname = label.split("::", 1)[1]
                deep_file = split_node / xname / three_b / "Call" / f"{three_b}{_RANGE_SUFFIX}"
                try:
                    deep_rel = str(deep_file.relative_to(tree_subdir))
                except ValueError:
                    deep_rel = str(deep_file)
            for msg in compare_range_cap_strength(
                shallow, deeper, epsilon=epsilon, premium_set=premium_set
            ):
                probs.append((deep_rel or str(shallow_fp.relative_to(tree_subdir)), msg))

    return probs


def scan_files_for_classifier(subtree_root: Path) -> list[tuple[str, BranchAction]]:
    classified: list[tuple[str, BranchAction]] = []
    if not subtree_root.is_dir():
        return classified

    for fp in sorted(subtree_root.rglob("*" + _RANGE_SUFFIX)):
        p = _player_from_filename(fp.name)
        if not p or p not in _POSITION_SET:
            continue

        ba = classify_file(subtree_root=subtree_root, range_file=fp, player=p)  # type: ignore[arg-type]
        if ba is not None:
            classified.append((str(fp.relative_to(subtree_root)), ba))

    return classified


def validators_for_entire_export(
    tree_subdir: Path,
    *,
    epsilon: float = 5e-3,
    premium_hint: frozenset[str] = PREMIUM_STRONG_DEFAULT | PREMIUM_WIDE_DEFAULT,
) -> dict[str, list]:
    """Aggregate validation findings for exporting tests."""

    _ = premium_hint
    report: dict[str, list] = {}

    fc = frequency_conservation_violations(tree_subdir, epsilon=epsilon)
    if fc:
        report["frequency_overflow"] = [
            {"split_node": split, "position": pos, "hand": hand, "mass": mass} for split, pos, hand, mass in fc
        ]

    nested = violations_nested_capped_threebettor(tree_subdir, epsilon=epsilon)
    if nested:
        report["nested_capped_topology"] = [{"path_or_anchor": a, "detail": b} for a, b in nested]

    uncapped_issues: list[dict[str, str]] = []
    for rel, ba in scan_files_for_classifier(tree_subdir):
        if ba != BranchAction.UNCAPPED_AGG:
            continue
        if "1.0bb" in Path(rel).parts:
            continue
        fp = tree_subdir / Path(rel)
        rng = parse_range_file(fp)
        for msg in validate_uncapped_aggressive(rng):
            uncapped_issues.append({"file": rel, "detail": msg})
    if uncapped_issues:
        report["uncapped_anchor"] = uncapped_issues

    opener_mix_issues: list[dict[str, str]] = []
    for split_node in iter_opener_threebet_response_nodes(tree_subdir):
        opener = split_node.name
        if opener not in _POSITION_SET:
            continue
        opener_sibs = collect_sibling_ranges(split_node_dir=split_node, position=str(opener))
        call_part = opener_sibs.get("call_branch")
        agg_labels = [k for k in opener_sibs if k.startswith("fourbet::")]
        if call_part is None or not agg_labels:
            continue
        agg_part = opener_sibs[agg_labels[0]]
        for detail in validate_capped_passive_relative_to_agg_hint(
            call_part, sibling_agg=agg_part, epsilon=epsilon
        ):
            opener_mix_issues.append({"split_node": split_node.as_posix(), "detail": detail})

    if opener_mix_issues:
        report["opener_capped_vs_fourbet_mix"] = opener_mix_issues

    return report