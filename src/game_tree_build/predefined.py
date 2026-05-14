from __future__ import annotations

import re

from .ranges import Range

# All labels that start a `Label:<compact-range>` block in predefined_ranges.md.
# Longer names first so the alternation does not treat `SB` as a prefix of `SB_call` / `SB_raise`.
_BASE_MARKERS = (
    "SB_call",
    "SB_raise",
    "UTG+1",
    "UTG1",
    "UTG",
    "LJ",
    "HJ",
    "CO",
    "BTN",
    "SB",
    "BB",
)


def _marker_regex_pattern() -> re.Pattern[str]:
    ordered = sorted(_BASE_MARKERS, key=lambda m: (-len(m), m))
    inner = "|".join(re.escape(m) + ":" for m in ordered)
    # After normalizing whitespace, blocks are separated by spaces; allow start-of-string too.
    return re.compile(r"(?:^|\s)(" + inner + r")")


def _merged_sb_compact(sb_call: str, sb_raise: str) -> str:
    combined = Range.parse_compact(sb_call.strip() + "," + sb_raise.strip())
    return combined.to_compact_str()


def parse_predefined_ranges_md(text: str) -> dict[str, str]:
    """
    Parse `predefined_ranges.md`.

    Expected shape: repeated blocks `POS:` then a single comma-separated `Hand:weight` line (no spaces).

    Recognized `POS` labels include opening seats (`UTG` … `BTN`), `SB` / `BB`, and split SB lines
    `SB_call` / `SB_raise`. When both `SB_call` and `SB_raise` are present, they are merged into
    one `SB` compact string (union of hands; duplicate hands get summed weights) for use with
    `parse_opening_ranges` and the SB raise/limp split in the CLI.
    """
    s = (text or "").strip()
    if not s:
        return {}

    # Normalize whitespace so `POS:` boundaries are searchable.
    s = re.sub(r"\s+", " ", s)

    pat = _marker_regex_pattern()
    hits = list(pat.finditer(s))
    if not hits:
        return {}

    out: dict[str, str] = {}
    for i, m in enumerate(hits):
        start = m.start(1)
        end = hits[i + 1].start(1) if i + 1 < len(hits) else len(s)
        chunk = s[start:end].strip()
        pos, rest = chunk.split(":", 1)
        pos = pos.strip()
        rest = rest.strip()
        # Drop accidental prose prefixes (legacy one-line files).
        if pos.endswith("range") or pos.endswith("range;"):
            continue
        if pos == "UTG+1":
            pos = "UTG1"
        out[pos] = rest

    if "SB_call" in out and "SB_raise" in out:
        out["SB"] = _merged_sb_compact(out["SB_call"], out["SB_raise"])
    elif "SB" not in out:
        if "SB_call" in out:
            out["SB"] = Range.parse_compact(out["SB_call"]).to_compact_str()
        elif "SB_raise" in out:
            out["SB"] = Range.parse_compact(out["SB_raise"]).to_compact_str()

    return out
