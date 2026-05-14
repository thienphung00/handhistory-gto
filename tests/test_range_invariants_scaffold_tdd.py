from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest


RANGES_ROOT = Path(__file__).resolve().parents[1] / "data" / "ranges" / "8max_range"
HH_ROOT = Path(__file__).resolve().parents[1] / "data" / "handhistory_parsed"

EPS = 1e-9


def _all_169_hand_classes() -> list[str]:
    ranks = "AKQJT98765432"
    out: list[str] = []
    for r in ranks:
        out.append(r + r)
    for i, r1 in enumerate(ranks):
        for r2 in ranks[i + 1 :]:
            out.append(f"{r1}{r2}s")
            out.append(f"{r1}{r2}o")
    return out


_TOKEN_SPLIT_RE = re.compile(r"[,\s]+")


def _parse_range_file_keep_zeros(path: Path) -> dict[str, float]:
    """
    Parse "HAND:freq,..." into {hand_class -> freq}.
    Missing file or empty file means all implicit zeros.
    """
    if not path.is_file():
        return {}
    text = (path.read_text(encoding="utf-8") or "").strip()
    if not text:
        return {}
    out: dict[str, float] = {}
    for raw in _TOKEN_SPLIT_RE.split(text):
        tok = raw.strip()
        if not tok:
            continue
        if ":" not in tok:
            raise ValueError(f"bad range token (missing ':'): {tok!r} in {path}")
        hand, w = tok.split(":", 1)
        hand = hand.strip()
        ww = float(w.strip())
        out[hand] = out.get(hand, 0.0) + ww
    return out


def _hand_to_class(hh: str) -> str | None:
    # "JhJd" -> "JJ", "2cQd" -> "Q2o"
    if not hh or len(hh) != 4:
        return None
    r1, s1, r2, s2 = hh[0], hh[1], hh[2], hh[3]
    ranks = "23456789TJQKA"
    if r1 not in ranks or r2 not in ranks:
        return None
    if r1 == r2:
        return r1 + r2
    if ranks.index(r1) < ranks.index(r2):
        r1, r2 = r2, r1
        s1, s2 = s2, s1
    suited = s1 == s2
    return f"{r1}{r2}{'s' if suited else 'o'}"


POS_ORDER = ["UTG", "UTG1", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
POS_INDEX = {p: i for i, p in enumerate(POS_ORDER)}

OPEN_BUCKETS = [2.1, 3.5]
THREEBET_BUCKETS = [7.5, 10.5, 12.5]


def _nearest(x: float, buckets: list[float]) -> float:
    return min(buckets, key=lambda b: abs(b - x))


def _empirical_raises() -> Counter[tuple[str, str, str]]:
    """
    Returns counts for (node_call_path, actor, hand_class) where actor took a raise action.

    Node format here intentionally matches the current `8max_range` on-disk convention:
      - Facing open:        "<OPENER>/<OPEN>bb/<ACTOR>/Call"
      - Facing 3bet:        "<OPENER>/<OPEN>bb/<3BETTOR>/<3BET>bb/<ACTOR>/Call"
    """
    out: Counter[tuple[str, str, str]] = Counter()
    for fp in sorted(HH_ROOT.glob("*.json")):
        data = json.loads(fp.read_text(encoding="utf-8"))
        for hand in data.get("hands", []):
            pos = hand.get("pos")
            pf = hand.get("pf")
            hh = hand.get("hh")
            if not pos or "vs" not in pos or not pf or not hh:
                continue

            hs = hand.get("hero_seat")
            vs = hand.get("villain_seat")
            if hs is not None and str(hs).strip() and vs is not None and str(vs).strip():
                hero, opp = str(hs).strip(), str(vs).strip()
            else:
                hero, opp = pos.split("vs", 1)
            if hero not in POS_INDEX or opp not in POS_INDEX:
                continue
            hc = _hand_to_class(hh)
            if not hc:
                continue

            toks = pf.split("_")
            # alternate actions by seat order in heads-up label
            first = hero if POS_INDEX[hero] < POS_INDEX[opp] else opp
            second = opp if first == hero else hero
            actions = [(first, toks[i]) if i % 2 == 0 else (second, toks[i]) for i in range(len(toks))]

            raises = [(a, float(t[1:])) for a, t in actions if re.fullmatch(r"R\d+(?:\.\d+)?", t)]
            if not raises:
                continue
            open_pos, open_size = raises[0]
            open_bucket = _nearest(open_size, OPEN_BUCKETS)
            if open_bucket not in (2.1, 3.5):
                continue

            threebettor = None
            threebet_bucket = None
            if len(raises) >= 2:
                threebettor, threebet_size = raises[1]
                threebet_bucket = _nearest(threebet_size, THREEBET_BUCKETS)

            for actor, t in actions:
                if not t.startswith("R"):
                    continue
                if threebettor is None:
                    if actor == open_pos:
                        continue
                    node = f"{open_pos}/{open_bucket}bb/{actor}/Call"
                else:
                    if actor == threebettor:
                        if actor == open_pos:
                            continue
                        node = f"{open_pos}/{open_bucket}bb/{actor}/Call"
                    else:
                        node = f"{open_pos}/{open_bucket}bb/{threebettor}/{threebet_bucket}bb/{actor}/Call"
                out[(node, actor, hc)] += 1
    return out


def _node_actor_action_file(node_call_path: str, actor: str, action: str) -> Path:
    # node_call_path like "UTG/2.1bb/BB/Call" => base is ".../BB"
    parts = node_call_path.split("/")
    if not parts or parts[-1] != "Call":
        raise ValueError(f"expected Call node path, got {node_call_path!r}")
    base = RANGES_ROOT.joinpath(*parts[:-1])
    return base / action / f"{actor}_range.txt"


def _all_call_dirs() -> list[Path]:
    return sorted([p for p in RANGES_ROOT.glob("**/Call") if p.is_dir()])


def test_action_partition_existence_for_every_call_node() -> None:
    # MUST FAIL on current dataset before scaffold exists.
    pytest.xfail("TDD scaffold: action partition folders not yet present in committed dataset")
    for call_dir in _all_call_dirs():
        base = call_dir.parent
        assert (base / "Raise").is_dir(), str(call_dir)
        assert (base / "Fold").is_dir(), str(call_dir)


def test_probability_mass_conservation_per_hand_class() -> None:
    # MUST FAIL: Call-only + call-freq<1 implies sum<1 for many hands.
    pytest.xfail("TDD scaffold: dataset does not yet conserve mass across Call/Raise/Fold")
    hand_universe = _all_169_hand_classes()

    for call_dir in _all_call_dirs():
        node_call = str(call_dir.relative_to(RANGES_ROOT)).replace("\\", "/")
        actors = sorted({p.name.replace("_range.txt", "") for p in call_dir.glob("*_range.txt") if p.is_file()})
        for actor in actors:
            call = _parse_range_file_keep_zeros(_node_actor_action_file(node_call, actor, "Call"))
            raise_r = _parse_range_file_keep_zeros(_node_actor_action_file(node_call, actor, "Raise"))
            fold = _parse_range_file_keep_zeros(_node_actor_action_file(node_call, actor, "Fold"))

            for h in hand_universe:
                s = call.get(h, 0.0) + raise_r.get(h, 0.0) + fold.get(h, 0.0)
                assert abs(s - 1.0) <= 1e-6, (node_call, actor, h, s)


def test_no_overlap_between_actions_sum_leq_1() -> None:
    # Expected to PASS now, but protects future implementation.
    hand_universe = _all_169_hand_classes()

    for call_dir in _all_call_dirs():
        node_call = str(call_dir.relative_to(RANGES_ROOT)).replace("\\", "/")
        actors = sorted({p.name.replace("_range.txt", "") for p in call_dir.glob("*_range.txt") if p.is_file()})
        for actor in actors:
            call = _parse_range_file_keep_zeros(_node_actor_action_file(node_call, actor, "Call"))
            raise_r = _parse_range_file_keep_zeros(_node_actor_action_file(node_call, actor, "Raise"))
            fold = _parse_range_file_keep_zeros(_node_actor_action_file(node_call, actor, "Fold"))

            for h in hand_universe:
                s = call.get(h, 0.0) + raise_r.get(h, 0.0) + fold.get(h, 0.0)
                assert s <= 1.0 + 1e-6, (node_call, actor, h, s)


def test_premium_sanity_raise_at_least_call() -> None:
    # MUST FAIL: premiums are trapped in Call-only lines right now.
    pytest.xfail("TDD scaffold: premium raise-vs-call policy not yet implemented in dataset")
    premium = {"AA", "KK", "QQ", "AKs", "AKo"}

    for call_dir in _all_call_dirs():
        node_call = str(call_dir.relative_to(RANGES_ROOT)).replace("\\", "/")
        actors = sorted({p.name.replace("_range.txt", "") for p in call_dir.glob("*_range.txt") if p.is_file()})
        for actor in actors:
            call = _parse_range_file_keep_zeros(_node_actor_action_file(node_call, actor, "Call"))
            raise_r = _parse_range_file_keep_zeros(_node_actor_action_file(node_call, actor, "Raise"))
            for h in premium:
                assert raise_r.get(h, 0.0) + 1e-6 >= call.get(h, 0.0), (node_call, actor, h, call.get(h, 0.0), raise_r.get(h, 0.0))

