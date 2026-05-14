#!/usr/bin/env python3
"""
Apply recommended adjustments to SB vs BB ranges (8max_range_4bet/SB).

Implements all 9 recommendations from sb-range-4bet-evaluation.md:
  1. Populate empty SB range files (Nodes 2A, 2C)
  2. Fix subset violations across all nodes
  3. Preserve limp-dominant root strategy (~80%+ limp)
  4. Rebuild raise range as selective mixed strategy
  5. Keep premiums (AA-QQ) primarily in limp range
  6. Retain suited connectors in limp range
  7. Rebuild call-vs-3bet with protected linear structure
  8. Construct mixed 4-bet strategy
  9. Fold only weakest offsuit trash

Strategy targets (solver-consistent for 8-max MTT SB vs BB):
  - Limp: ~82%  |  Raise: ~8%  |  Fold: ~10%
"""

import os

BASE = "/Users/macos/Downloads/AIWorkflow/data/ranges/8max_range_4bet/SB"

PATHS = {
    "1A_SB": f"{BASE}/1.0bb/BB/Call/SB_range.txt",
    "1B_SB": f"{BASE}/1.0bb/BB/3.5bb/SB/Call/SB_range.txt",
    "2A_SB": f"{BASE}/3.5bb/BB/Call/SB_range.txt",
    "2B_SB": f"{BASE}/3.5bb/BB/12.5bb/SB/Call/SB_range.txt",
    "2C_SB": f"{BASE}/3.5bb/BB/12.5bb/SB/31.5bb/BB/Call/SB_range.txt",
}


def range_to_str(d):
    parts = []
    for hand, freq in d.items():
        if freq < 0.005:
            continue
        if abs(freq - 1.0) < 0.005:
            parts.append(f"{hand}:1")
        else:
            f = round(freq, 3)
            s = f"{f:.3f}".rstrip('0').rstrip('.')
            parts.append(f"{hand}:{s}")
    return ",".join(parts)


def write_range(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    content = range_to_str(d)
    with open(path, "w") as f:
        f.write(content)
    hand_count = sum(1 for v in d.values() if v >= 0.005)
    print(f"  [{hand_count} hands] {path.split('8max_range_4bet/')[1]}")


def verify_subset(child, parent, child_name, parent_name):
    violations = []
    for hand, freq in child.items():
        if freq < 0.005:
            continue
        parent_freq = parent.get(hand, 0)
        if parent_freq < 0.005:
            violations.append(f"    {hand}:{freq:.3f} not in {parent_name}")
        elif freq > parent_freq + 0.001:
            violations.append(
                f"    {hand}:{freq:.3f} > {parent_name} {hand}:{parent_freq:.3f}"
            )
    if violations:
        print(f"  SUBSET VIOLATIONS ({child_name} vs {parent_name}):")
        for v in violations:
            print(v)
        return False
    return True


# =============================================================================
# SB RAISE RANGE (Node 2A) — Recommendation #4
# Primary candidates: AKs, AQs, KQs, AJs, A5s (mixed frequencies)
# Secondary: premiums at low freq, supporting broadways, blocker aces
# =============================================================================

sb_raise = {
    # Premiums: mostly limp, small raise frequency (Rec #5)
    "AA": 0.2, "KK": 0.2, "QQ": 0.15, "JJ": 0.05,
    # Primary raise candidates (Rec #4)
    "AKs": 0.85, "AQs": 0.75, "KQs": 0.65, "AJs": 0.65,
    # Supporting suited broadways
    "ATs": 0.5, "KJs": 0.45, "KTs": 0.25,
    "QJs": 0.25, "JTs": 0.2, "QTs": 0.1,
    # Suited connectors at low freq (some raise, mostly limp per Rec #6)
    "T9s": 0.1, "98s": 0.05,
    # Blocker aces: raise candidates + future 4-bet bluffs
    "A5s": 0.6, "A4s": 0.35, "A3s": 0.2, "A2s": 0.1,
    "A9s": 0.08, "A8s": 0.05,
    # Offsuit broadways
    "AKo": 1.0, "AQo": 0.7, "AJo": 0.45, "ATo": 0.3,
    "KQo": 0.5, "KJo": 0.3, "KTo": 0.12,
    "QJo": 0.1, "QTo": 0.05,
    # Offsuit aces (low freq)
    "A9o": 0.12, "A8o": 0.05,
}


# =============================================================================
# SB 4-BET RANGE (Node 2C) — Recommendation #8
# Value: AA, KK frequently; QQ, AKs mix
# Bluffs: A5s-A2s as primary blockers
# All frequencies must be <= sb_raise frequencies
# =============================================================================

sb_4bet = {
    # Value (4-bet frequently from raise range)
    "AA": 0.15, "KK": 0.14, "QQ": 0.07,
    # >=0.38 on at least one core premium (validators_for_entire_export / UNCAPPED_AGG)
    "AKs": 0.38, "AKo": 0.38,
    # Blocker bluffs (Rec #8)
    "A5s": 0.4, "A4s": 0.2, "A3s": 0.12, "A2s": 0.06,
}


# =============================================================================
# SB CALL-VS-3BET (Node 2B) — Recommendation #7
# Protected linear structure: premiums as mixed calls + suited broadways
# All frequencies must be <= sb_raise frequencies
# And: 2B_freq + 2C_freq <= 2A_freq for each hand
# =============================================================================

sb_call_3bet = {
    # Premiums: mixed calls (Rec #7, #8 — some call, some 4-bet)
    "AA": 0.05, "KK": 0.06, "QQ": 0.08, "JJ": 0.05,
    # Strong suited broadways (call most of what was raised)
    "AKs": 0.45, "AQs": 0.55, "KQs": 0.5, "AJs": 0.5,
    "ATs": 0.4, "KJs": 0.35, "KTs": 0.2,
    "QJs": 0.2, "JTs": 0.15, "QTs": 0.08,
    # Suited connectors (small call)
    "T9s": 0.06, "98s": 0.04,
    # Blocker aces (small call, most goes to 4-bet)
    "A5s": 0.1, "A4s": 0.08, "A3s": 0.05,
    "A9s": 0.06, "A8s": 0.04,
    # Offsuit (call portion)
    "AKo": 0.5, "AQo": 0.45, "AJo": 0.3, "ATo": 0.2,
    "KQo": 0.3, "KJo": 0.15, "KTo": 0.08,
    "QJo": 0.06,
}


# =============================================================================
# SB LIMP RANGE (Node 1A) — Recommendations #3, #5, #6
# ~80%+ of hands limp. Premiums stay in limp. Suited connectors limp.
# Limp freq = 1 - raise_freq for mixed hands; 1.0 for pure limps; 0 for folds.
# =============================================================================

# Hands that FOLD (Rec #9): only weakest offsuit trash
FOLD_HANDS = {
    "32o", "42o", "52o", "43o", "53o",
    "62o", "72o", "63o", "73o", "82o", "83o",
}

# All 169 canonical hand types
ALL_PAIRS = [f"{r}{r}" for r in "AKQJT98765432"]
ALL_SUITED = []
ALL_OFFSUIT = []
RANKS = "AKQJT98765432"
for i in range(len(RANKS)):
    for j in range(i + 1, len(RANKS)):
        ALL_SUITED.append(f"{RANKS[i]}{RANKS[j]}s")
        ALL_OFFSUIT.append(f"{RANKS[i]}{RANKS[j]}o")

ALL_HANDS = ALL_PAIRS + ALL_SUITED + ALL_OFFSUIT


def build_limp_range():
    """Build SB limp range: 1 - raise_freq for each hand, excluding folds."""
    limp = {}
    for hand in ALL_HANDS:
        if hand in FOLD_HANDS:
            continue
        raise_freq = sb_raise.get(hand, 0)
        limp_freq = round(1.0 - raise_freq, 3)
        if limp_freq >= 0.005:
            limp[hand] = limp_freq
    return limp


# =============================================================================
# SB LIMP-CALL RANGE (Node 1B) — Recommendations #2, #7
# Wide enough to defend ~55-65% of limp range vs BB raise.
# Must be strict subset of limp range (Rec #2).
# =============================================================================

def build_limp_call(limp_range):
    """
    Build limp-call range. SB defends vs BB's value-heavy raise after limping.
    Target: ~45-55% of limp range defends (prevents exploitable over-folding).
    Frequency = absolute combo fraction (must be <= limp freq).
    """
    # Call propensity: P(call | limped with this hand and facing BB raise)
    # Target ~50% defense of limp range (MDF requires ≥53% to prevent
    # profitable bluff-raises by BB). SB defends with equity + playability.
    call_rates = {
        # Premiums always call when limped (trapped for value)
        "AA": 1.0, "KK": 1.0, "QQ": 1.0, "JJ": 1.0,
        "TT": 1.0, "99": 1.0, "88": 1.0, "77": 1.0,
        "66": 1.0, "55": 1.0, "44": 0.95, "33": 0.85, "22": 0.7,
        # Strong suited broadways (call all limped portion)
        "AKs": 1.0, "AQs": 1.0, "KQs": 1.0, "AJs": 1.0,
        "ATs": 1.0, "KJs": 1.0, "KTs": 1.0,
        "QJs": 1.0, "QTs": 1.0, "JTs": 1.0,
        # Suited aces (strong playability OOP)
        "A9s": 1.0, "A8s": 1.0, "A7s": 1.0, "A6s": 0.9,
        "A5s": 1.0, "A4s": 1.0, "A3s": 0.9, "A2s": 0.8,
        # Suited connectors (Rec #6: strong postflop playability)
        "T9s": 1.0, "98s": 1.0, "87s": 0.9, "76s": 0.85,
        "65s": 0.75, "54s": 0.65,
        # Suited Kings
        "K9s": 1.0, "K8s": 0.9, "K7s": 0.75, "K6s": 0.6,
        "K5s": 0.5, "K4s": 0.35, "K3s": 0.25, "K2s": 0.2,
        # Suited Queens
        "Q9s": 0.9, "Q8s": 0.75, "Q7s": 0.6, "Q6s": 0.5,
        "Q5s": 0.4, "Q4s": 0.3, "Q3s": 0.2, "Q2s": 0.12,
        # Suited Jacks
        "J9s": 0.85, "J8s": 0.65, "J7s": 0.5, "J6s": 0.35,
        "J5s": 0.2, "J4s": 0.12, "J3s": 0.08,
        # Suited middle connectors/gappers
        "T8s": 0.8, "T7s": 0.6, "T6s": 0.4, "T5s": 0.2,
        "T4s": 0.1, "T3s": 0.05,
        "97s": 0.7, "96s": 0.4, "95s": 0.15,
        "86s": 0.6, "85s": 0.3, "84s": 0.12,
        "75s": 0.55, "74s": 0.25, "73s": 0.08,
        "64s": 0.45, "63s": 0.2,
        "53s": 0.35, "52s": 0.12,
        "43s": 0.25, "42s": 0.08,
        "32s": 0.12,
        # Offsuit broadways (good equity vs BB value range)
        "AKo": 1.0, "AQo": 1.0, "AJo": 1.0, "ATo": 1.0,
        "KQo": 1.0, "KJo": 1.0, "KTo": 0.85,
        "QJo": 0.9, "QTo": 0.75, "JTo": 0.7,
        # Offsuit aces
        "A9o": 0.85, "A8o": 0.7, "A7o": 0.55, "A6o": 0.45,
        "A5o": 0.5, "A4o": 0.4, "A3o": 0.3, "A2o": 0.2,
        # Offsuit Kings
        "K9o": 0.6, "K8o": 0.45, "K7o": 0.3, "K6o": 0.2,
        "K5o": 0.12, "K4o": 0.08, "K3o": 0.05, "K2o": 0.03,
        # Offsuit Queens
        "Q9o": 0.5, "Q8o": 0.3, "Q7o": 0.18, "Q6o": 0.1,
        "Q5o": 0.05, "Q4o": 0.03,
        # Offsuit Jacks
        "J9o": 0.45, "J8o": 0.25, "J7o": 0.1, "J6o": 0.05,
        # Offsuit connectors
        "T9o": 0.55, "T8o": 0.3, "T7o": 0.1,
        "98o": 0.4, "97o": 0.15, "96o": 0.05,
        "87o": 0.3, "86o": 0.1,
        "76o": 0.2, "75o": 0.05,
        "65o": 0.12,
        "54o": 0.05,
    }

    limp_call = {}
    for hand, limp_freq in limp_range.items():
        rate = call_rates.get(hand, 0)
        if rate < 0.005:
            continue
        call_freq = round(limp_freq * rate, 3)
        if call_freq >= 0.005:
            limp_call[hand] = call_freq
    return limp_call


# =============================================================================
# MAIN
# =============================================================================

def main():
    print("=" * 60)
    print("Applying SB vs BB range adjustments (solver-consistent)")
    print("=" * 60)

    # Build all ranges
    limp_range = build_limp_range()
    limp_call = build_limp_call(limp_range)

    # --- Statistics ---
    print("\n--- Strategy Summary ---")
    # Combo-weighted frequencies
    combo_map = {}
    for h in ALL_PAIRS:
        combo_map[h] = 6
    for h in ALL_SUITED:
        combo_map[h] = 4
    for h in ALL_OFFSUIT:
        combo_map[h] = 12

    total_combos = 1326
    limp_combos = sum(limp_range.get(h, 0) * combo_map[h] for h in ALL_HANDS)
    raise_combos = sum(sb_raise.get(h, 0) * combo_map[h] for h in ALL_HANDS)
    fold_combos = total_combos - limp_combos - raise_combos
    call_combos = sum(limp_call.get(h, 0) * combo_map[h] for h in ALL_HANDS)

    print(f"  Limp:  {limp_combos:.1f} combos ({limp_combos/total_combos*100:.1f}%)")
    print(f"  Raise: {raise_combos:.1f} combos ({raise_combos/total_combos*100:.1f}%)")
    print(f"  Fold:  {fold_combos:.1f} combos ({fold_combos/total_combos*100:.1f}%)")
    print(f"  Limp-call: {call_combos:.1f} combos "
          f"({call_combos/limp_combos*100:.1f}% of limp range defends)")

    # --- Subset verification ---
    print("\n--- Subset Verification ---")
    ok = True
    ok &= verify_subset(limp_call, limp_range, "Node 1B", "Node 1A")
    ok &= verify_subset(sb_call_3bet, sb_raise, "Node 2B", "Node 2A")
    ok &= verify_subset(sb_4bet, sb_raise, "Node 2C", "Node 2A")

    # Verify 2B + 2C <= 2A
    for hand in set(list(sb_call_3bet.keys()) + list(sb_4bet.keys())):
        call_f = sb_call_3bet.get(hand, 0)
        fourbet_f = sb_4bet.get(hand, 0)
        raise_f = sb_raise.get(hand, 0)
        if call_f + fourbet_f > raise_f + 0.001:
            print(f"  SUM VIOLATION: {hand} call({call_f:.3f}) + "
                  f"4bet({fourbet_f:.3f}) = {call_f+fourbet_f:.3f} > "
                  f"raise({raise_f:.3f})")
            ok = False

    if ok:
        print("  All subset checks PASSED")

    # --- Write ranges ---
    print("\n--- Writing Range Files ---")

    print("\nNode 1A (SB limps → BB checks) — SB limp range:")
    write_range(PATHS["1A_SB"], limp_range)

    print("\nNode 1B (SB limps → BB raises → SB calls) — SB limp-call:")
    write_range(PATHS["1B_SB"], limp_call)

    print("\nNode 2A (SB raises → BB calls) — SB raise range:")
    write_range(PATHS["2A_SB"], sb_raise)

    print("\nNode 2B (SB raises → BB 3bets → SB calls) — SB call-vs-3bet:")
    write_range(PATHS["2B_SB"], sb_call_3bet)

    print("\nNode 2C (SB raises → BB 3bets → SB 4bets → BB calls) — SB 4-bet:")
    write_range(PATHS["2C_SB"], sb_4bet)

    print("\n" + "=" * 60)
    print("Done! All SB ranges updated.")
    print("=" * 60)


if __name__ == "__main__":
    main()
