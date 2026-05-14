from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path


RANKS = "23456789TJQKA"
RANK_TO_I = {r: i for i, r in enumerate(RANKS)}


def _parse_weighted_token(token: str) -> tuple[str, float]:
    """
    Supports either:
      - "AKs" (weight=1)
      - "AKs:0.5" (weight=0.5)
    """
    token = token.strip()
    if not token:
        raise ValueError("empty token")
    if ":" not in token:
        return token, 1.0
    hand, w = token.split(":", 1)
    hand = hand.strip()
    w = w.strip()
    if not hand:
        raise ValueError(f"missing hand before weight: {token!r}")
    try:
        ww = float(w)
    except ValueError as e:
        raise ValueError(f"bad weight in token: {token!r}") from e
    return hand, ww


def _norm_hand_class(hand: str) -> str:
    """
    Normalize class strings:
      - pairs: "AA"
      - nonpairs: always high-rank first: "AKs"/"AKo"
    """
    hand = hand.strip()
    if re.fullmatch(rf"[{RANKS}]{{2}}", hand):
        if hand[0] != hand[1]:
            raise ValueError(f"expected pair like 'AA', got {hand!r}")
        return hand

    m = re.fullmatch(rf"([{RANKS}])([{RANKS}])([so])", hand)
    if not m:
        raise ValueError(f"invalid hand class: {hand!r}")
    r1, r2, su = m.group(1), m.group(2), m.group(3)
    if r1 == r2:
        raise ValueError(f"invalid non-pair (same ranks): {hand!r}")

    # normalize ordering
    if RANK_TO_I[r2] > RANK_TO_I[r1]:
        r1, r2 = r2, r1
    return f"{r1}{r2}{su}"


def _expand_plus(expr: str) -> list[str]:
    """
    Expand:
      - "22+" => 22..AA
      - "AJo+" => AJo,AQo,AKo
      - "KTs+" => KTs,KJs,KQs
      - "A5s+" => A5s..AKs
    """
    expr = expr.strip()
    if not expr.endswith("+"):
        raise ValueError(f"not a plus-expression: {expr!r}")
    base = expr[:-1]

    # Pair plus: 22+ form
    if re.fullmatch(rf"[{RANKS}]\1", base):
        start = base[0]
        start_i = RANK_TO_I[start]
        out = []
        for r in RANKS[start_i:]:
            out.append(f"{r}{r}")
        return out

    m = re.fullmatch(rf"([{RANKS}])([{RANKS}])([so])", base)
    if not m:
        raise ValueError(f"invalid plus-expression: {expr!r}")
    hi, lo, su = m.group(1), m.group(2), m.group(3)
    if hi == lo:
        raise ValueError(f"invalid plus-expression ranks: {expr!r}")
    # normalize into (H,L) ordering
    if RANK_TO_I[lo] > RANK_TO_I[hi]:
        hi, lo = lo, hi

    # Keep same "first" rank (hi), increase kicker up to one below hi.
    # Example: KTs+ => KTs,KJs,KQs. (A is above K, not allowed with K as hi.)
    lo_i = RANK_TO_I[lo]
    hi_i = RANK_TO_I[hi]
    out = []
    for r in RANKS[lo_i:hi_i]:
        out.append(f"{hi}{r}{su}")
    return out


def _expand_dash(expr: str) -> list[str]:
    """
    Expand contiguous same-shape ranges like:
      - "A2s-A5s"
      - "KTo-KQo"
      - "77-JJ" (pairs)
    """
    expr = expr.strip()
    if "-" not in expr:
        raise ValueError(f"not a dash-expression: {expr!r}")
    a, b = [x.strip() for x in expr.split("-", 1)]
    if not a or not b:
        raise ValueError(f"bad dash-expression: {expr!r}")

    # pairs
    if re.fullmatch(rf"[{RANKS}]\1", a) and re.fullmatch(rf"[{RANKS}]\1", b):
        ra, rb = a[0], b[0]
        ia, ib = RANK_TO_I[ra], RANK_TO_I[rb]
        if ia > ib:
            ia, ib = ib, ia
        return [f"{r}{r}" for r in RANKS[ia : ib + 1]]

    ma = re.fullmatch(rf"([{RANKS}])([{RANKS}])([so])", a)
    mb = re.fullmatch(rf"([{RANKS}])([{RANKS}])([so])", b)
    if not ma or not mb:
        raise ValueError(f"bad dash-expression: {expr!r}")

    ha, la, sa = ma.group(1), ma.group(2), ma.group(3)
    hb, lb, sb = mb.group(1), mb.group(2), mb.group(3)
    if sa != sb:
        raise ValueError(f"dash suitedness mismatch: {expr!r}")

    # normalize ordering (hi,lo)
    if RANK_TO_I[la] > RANK_TO_I[ha]:
        ha, la = la, ha
    if RANK_TO_I[lb] > RANK_TO_I[hb]:
        hb, lb = lb, hb
    if ha != hb:
        raise ValueError(f"dash high-rank mismatch: {expr!r}")

    ia, ib = RANK_TO_I[la], RANK_TO_I[lb]
    if ia > ib:
        ia, ib = ib, ia
    return [f"{ha}{r}{sa}" for r in RANKS[ia : ib + 1]]


def expand_hand_expr(expr: str) -> list[str]:
    expr = expr.strip()
    if not expr:
        return []
    if expr.endswith("+"):
        return [_norm_hand_class(x) for x in _expand_plus(expr)]
    if "-" in expr:
        return [_norm_hand_class(x) for x in _expand_dash(expr)]
    return [_norm_hand_class(expr)]


@dataclass(frozen=True)
class ParsedRange:
    weights: dict[str, float]

    @property
    def hands(self) -> set[str]:
        return {h for h, w in self.weights.items() if w > 0}


def parse_range_file(text: str) -> ParsedRange:
    """
    Parses a single-line (or multi-line) range expression.

    Tokens are separated by commas and/or whitespace.
    Each token may have an optional weight: "AKs:0.5".
    Supports shorthand tokens: 22+, A2s-A5s, KTs+.
    """
    s = (text or "").strip()
    if not s:
        return ParsedRange(weights={})

    parts = []
    for chunk in s.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts.extend([p for p in chunk.split() if p.strip()])

    out: dict[str, float] = {}
    seen_raw: set[str] = set()

    for raw in parts:
        if raw in seen_raw:
            raise ValueError(f"duplicate raw token: {raw!r}")
        seen_raw.add(raw)

        hand_expr, w = _parse_weighted_token(raw)
        if not math.isfinite(w):
            raise ValueError(f"non-finite weight in token: {raw!r}")
        if w < 0 or w > 1:
            raise ValueError(f"weight out of [0,1] in token: {raw!r}")
        if w == 0:
            continue

        expanded = expand_hand_expr(hand_expr)
        if not expanded:
            raise ValueError(f"empty expansion: {raw!r}")

        # Applying the same weight to each expanded class is consistent with your
        # "hand class" semantics (not combo enumeration).
        for h in expanded:
            if h in out:
                raise ValueError(f"duplicate hand after normalization/expansion: {h!r} (from {raw!r})")
            out[h] = w

    return ParsedRange(weights=out)


def _all_range_files_under(base: Path) -> list[Path]:
    return sorted([p for p in base.rglob("*_range.txt") if p.is_file()])


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8").strip()


def test_all_utg_range_files_parse_and_validate() -> None:
    base = Path(__file__).resolve().parents[1] / "data" / "ranges" / "8max_range" / "UTG"
    assert base.exists(), f"missing directory: {base}"

    files = _all_range_files_under(base)
    assert files, f"no *_range.txt files found under: {base}"

    errors: list[str] = []
    for p in files:
        try:
            parse_range_file(_read_text(p))
        except Exception as e:  # noqa: BLE001 - we want to report all issues
            errors.append(f"{p}: {e}")

    assert not errors, "Range file parse/validation failures:\n" + "\n".join(errors)


def test_utg_open_baseline_is_consistent_across_callers() -> None:
    """
    Define UTG open baseline as ranges at nodes where UTG opened (2.1bb) and an opponent called:

      data/ranges/8max_range/UTG/2.1bb/<POS>/Call/UTG_range.txt

    These should be semantically identical (order/whitespace irrelevant).
    """
    base = Path(__file__).resolve().parents[1] / "data" / "ranges" / "8max_range" / "UTG" / "2.1bb"
    assert base.exists(), f"missing directory: {base}"

    candidates = sorted(base.glob("*/Call/UTG_range.txt"))
    assert candidates, f"no UTG open baseline candidates found under: {base}"

    parsed = [(p, parse_range_file(_read_text(p))) for p in candidates]
    ref_p, ref_r = parsed[0]

    errors: list[str] = []
    for p, r in parsed[1:]:
        if r.hands != ref_r.hands:
            extra = sorted(r.hands - ref_r.hands)
            missing = sorted(ref_r.hands - r.hands)
            errors.append(
                f"{p} differs from {ref_p}\n"
                f"  extra: {extra[:20]}{'...' if len(extra) > 20 else ''}\n"
                f"  missing: {missing[:20]}{'...' if len(missing) > 20 else ''}"
            )
        else:
            # If hand sets match, weights should match too for this baseline definition.
            for h, w in r.weights.items():
                if abs(w - ref_r.weights.get(h, 0.0)) > 1e-9:
                    errors.append(f"{p} weight mismatch for {h}: {w} vs {ref_r.weights[h]} (ref: {ref_p})")
                    break

    assert not errors, "UTG open baseline inconsistency:\n" + "\n".join(errors)


def test_utg_frequency_mass_is_conserved_across_utg_branches() -> None:
    """
    UTG ranges represent a distribution of hand frequencies across action branches.

    At any UTG decision point (a directory named ``UTG`` whose parent is a bet size like ``7.5bb``),
    the upstream UTG range is partitioned across downstream branches (Call and each raise size).

    For each hand h, enforce that probability mass is not created:

      Σ child_branch_weight(h) ≤ parent_weight(h)

    Equality would require representing every child branch (including folds). In this
    dataset, hands that don't appear in any recorded downstream UTG_range.txt are
    implicitly folded, so we only assert the inequality.

    Interpretation details (matches the current folder layout):
    - Upstream parent range is ``.../<POS>/Call/UTG_range.txt`` (two segments before the decision
      point). If that file is absent, fall back to the canonical open baseline (which must be
      identical across callers).
    - Children are:
        - ``<dp>/Call/UTG_range.txt`` (if present)
        - For each raise size directory ``<dp>/<X.bb>/``, sum all immediate opponent-response UTG
          ranges of the form ``<dp>/<X.bb>/<POS>/Call/UTG_range.txt`` (if present).
    """
    repo = Path(__file__).resolve().parents[1]
    utg_root = repo / "data" / "ranges" / "8max_range" / "UTG"
    assert utg_root.exists(), f"missing directory: {utg_root}"

    open_candidates = sorted((utg_root / "2.1bb").glob("*/Call/UTG_range.txt"))
    assert open_candidates, "cannot load open baseline (no */Call/UTG_range.txt under UTG/2.1bb)"
    open_ref_path = open_candidates[0]
    open_ref_r = parse_range_file(_read_text(open_ref_path))

    decision_points: list[Path] = []
    for p in utg_root.rglob("UTG"):
        if p.is_dir() and p.parent and re.fullmatch(r"\d+(?:\.\d+)?bb", p.parent.name):
            decision_points.append(p)
    assert decision_points, f"no UTG decision point directories found under: {utg_root}"

    errors: list[str] = []
    eps = 1e-9
    for dp in sorted(decision_points):
        rel_dp = dp.relative_to(utg_root)
        if len(rel_dp.parts) < 2:
            continue

        parent_file = utg_root.joinpath(*rel_dp.parts[:-2], "Call", "UTG_range.txt")
        if parent_file.is_file():
            parent_r = parse_range_file(_read_text(parent_file))
            parent_label = str(parent_file)
        else:
            parent_r = open_ref_r
            parent_label = f"{parent_file} (missing; using {open_ref_path})"

        # Sum children branch weights (per-hand).
        child_sum: dict[str, float] = {}

        call_file = dp / "Call" / "UTG_range.txt"
        if call_file.is_file():
            call_r = parse_range_file(_read_text(call_file))
            for h, w in call_r.weights.items():
                child_sum[h] = child_sum.get(h, 0.0) + w

        for raise_dir in dp.iterdir():
            if not raise_dir.is_dir() or raise_dir.name == "Call":
                continue
            if not re.fullmatch(r"\d+(?:\.\d+)?bb", raise_dir.name):
                continue
            for leaf in raise_dir.glob("*/Call/UTG_range.txt"):
                if not leaf.is_file():
                    continue
                leaf_r = parse_range_file(_read_text(leaf))
                for h, w in leaf_r.weights.items():
                    child_sum[h] = child_sum.get(h, 0.0) + w

        all_hands = set(parent_r.weights.keys()) | set(child_sum.keys())
        for h in sorted(all_hands):
            pw = parent_r.weights.get(h, 0.0)
            cw = child_sum.get(h, 0.0)
            if cw - pw > eps:
                errors.append(
                    f"{dp} mass creation for {h}: parent={pw} vs children_sum={cw} (parent: {parent_label})"
                )

    assert not errors, "UTG frequency mass creation violations:\n" + "\n".join(errors)

