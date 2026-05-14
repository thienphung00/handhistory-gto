#!/usr/bin/env python3
"""
Apply range adjustments 2-6 to all positions (UTG→BTN) vs BB.

Adj 2: Tighten opener opening range to position-appropriate width
Adj 3: Differentiate BB 3-bet suited frequencies (blocker-weighted)
Adj 4: Move AKo into BB 3-bet at low frequency; AQo stays pure call
Adj 5: BB call range (offsuit + suited caps); widened vs earlier Adj-5 pass
Adj 6: Add frequency gradients to opener range bottom
"""

import os

BASE = "/Users/macos/Downloads/AIWorkflow/data/ranges/8max_range_4bet"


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
    with open(path, "w") as f:
        f.write(range_to_str(d))
    print(f"  wrote {path.split('8max_range_4bet/')[1]}")


def read_range(path):
    result = {}
    with open(path) as f:
        for part in f.read().strip().split(","):
            if ":" in part:
                hand, freq = part.split(":")
                result[hand] = float(freq)
    return result


# =============================================================================
# ADJ 2+6: Opener opening ranges (tightened with gradients)
# =============================================================================

opener_open = {
    "UTG": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 0.75, "44": 0.5,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 0.5, "A5s": 0.75,
        "KQs": 1, "KJs": 1, "KTs": 1,
        "QJs": 1, "QTs": 0.75,
        "JTs": 1,
        "T9s": 0.75, "98s": 0.5, "87s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 0.25, "KJo": 0.25,
    },
    "UTG1": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1, "44": 0.75,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 0.75, "A5s": 1, "A4s": 0.25,
        "KQs": 1, "KJs": 1, "KTs": 1, "K9s": 0.25,
        "QJs": 1, "QTs": 0.75,
        "JTs": 1,
        "T9s": 1, "98s": 0.75, "87s": 0.5,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 0.5, "KJo": 0.25,
    },
    "LJ": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1, "44": 1,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 1, "A7s": 0.5, "A6s": 0.5,
        "A5s": 1, "A4s": 0.5,
        "KQs": 1, "KJs": 1, "KTs": 1,
        "K9s": 0.75, "K8s": 0.5, "K7s": 0.25,
        "QJs": 1, "QTs": 1, "Q9s": 0.5,
        "JTs": 1, "J9s": 0.5,
        "T9s": 1, "T8s": 0.5,
        "98s": 1, "87s": 0.75, "76s": 0.5, "65s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 1, "KJo": 0.5,
    },
    "HJ": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1, "44": 1,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 1, "A7s": 1,
        "A6s": 0.75, "A5s": 1, "A4s": 0.75,
        "A3s": 0.5, "A2s": 0.25,
        "KQs": 1, "KJs": 1, "KTs": 1,
        "K9s": 1, "K8s": 0.75, "K7s": 0.5,
        "K6s": 0.5, "K5s": 0.25,
        "QJs": 1, "QTs": 1, "Q9s": 0.75, "Q8s": 0.5,
        "JTs": 1, "J9s": 1, "J8s": 0.5, "J7s": 0.25,
        "T9s": 1, "T8s": 0.75, "T7s": 0.25,
        "98s": 1, "97s": 0.5,
        "87s": 1, "86s": 0.5,
        "76s": 0.75, "75s": 0.25,
        "65s": 0.5, "54s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 1,
        "KJo": 1, "QJo": 0.75, "T9o": 0.25,
    },
    "CO": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1, "44": 1,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 1, "A7s": 1, "A6s": 1,
        "A5s": 1, "A4s": 1, "A3s": 0.75, "A2s": 0.75,
        "KQs": 1, "KJs": 1, "KTs": 1,
        "K9s": 1, "K8s": 1, "K7s": 0.75, "K6s": 0.75,
        "K5s": 0.5, "K4s": 0.25,
        "QJs": 1, "QTs": 1, "Q9s": 1,
        "Q8s": 0.75, "Q7s": 0.5, "Q6s": 0.25,
        "JTs": 1, "J9s": 1, "J8s": 0.75, "J7s": 0.5,
        "T9s": 1, "T8s": 1, "T7s": 0.5,
        "98s": 1, "97s": 0.75,
        "87s": 1, "86s": 0.75,
        "76s": 1, "75s": 0.5,
        "65s": 1, "64s": 0.5,
        "54s": 0.75, "43s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 1,
        "A9o": 0.75, "A8o": 0.5,
        "KJo": 1, "KTo": 1, "K9o": 0.5,
        "QJo": 1, "QTo": 0.5,
        "J9o": 0.5, "T9o": 0.25,
    },
    "BTN": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1, "44": 1,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 1, "A7s": 1, "A6s": 1,
        "A5s": 1, "A4s": 1, "A3s": 1, "A2s": 1,
        "KQs": 1, "KJs": 1, "KTs": 1,
        "K9s": 1, "K8s": 1, "K7s": 1, "K6s": 1,
        "K5s": 1, "K4s": 1, "K3s": 0.75, "K2s": 0.5,
        "QJs": 1, "QTs": 1, "Q9s": 1, "Q8s": 1,
        "Q7s": 1, "Q6s": 0.75, "Q5s": 0.5, "Q4s": 0.25,
        "JTs": 1, "J9s": 1, "J8s": 1,
        "J7s": 0.75, "J6s": 0.5, "J5s": 0.25,
        "T9s": 1, "T8s": 1, "T7s": 0.75,
        "98s": 1, "97s": 1, "96s": 0.5,
        "87s": 1, "86s": 1, "85s": 0.25,
        "76s": 1, "75s": 0.75,
        "65s": 1, "64s": 0.75,
        "54s": 1, "53s": 0.5,
        "43s": 0.5, "32s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 1,
        "A9o": 1, "A8o": 0.75, "A7o": 0.5,
        "A6o": 0.25, "A5o": 0.5, "A4o": 0.25,
        "KJo": 1, "KTo": 1, "K9o": 0.75,
        "K8o": 0.5, "K7o": 0.25,
        "QJo": 1, "QTo": 0.75, "Q9o": 0.5,
        "JTo": 0.5, "J9o": 0.25,
        "T9o": 0.5, "T8o": 0.25,
    },
}


# =============================================================================
# ADJ 3+4: BB 3-bet ranges (blocker-weighted suited + AKo split with call)
# Pair portions preserved from originals.
# =============================================================================

bb_3bet = {
    "UTG": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1, "99": 0.16,
        "AKs": 0.8, "AQs": 0.4, "AJs": 0.15,
        "A5s": 0.7, "A4s": 0.5, "A3s": 0.35, "A2s": 0.25,
        "KQs": 0.3, "KJs": 0.1,
        "AKo": 0.15,
    },
    "UTG1": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1, "99": 1, "88": 0.069,
        "AKs": 0.8, "AQs": 0.45, "AJs": 0.2, "ATs": 0.1,
        "A5s": 0.75, "A4s": 0.55, "A3s": 0.4, "A2s": 0.3,
        "KQs": 0.3, "KJs": 0.15,
        "QJs": 0.05,
        "AKo": 0.15,
    },
    "LJ": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 0.74,
        "AKs": 0.85, "AQs": 0.5, "AJs": 0.25, "ATs": 0.15,
        "A5s": 0.8, "A4s": 0.6, "A3s": 0.45, "A2s": 0.35,
        "KQs": 0.35, "KJs": 0.2, "KTs": 0.05,
        "QJs": 0.1,
        "AKo": 0.15,
    },
    "HJ": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 0.933,
        "AKs": 0.85, "AQs": 0.55, "AJs": 0.3, "ATs": 0.2,
        "A9s": 0.05,
        "A5s": 0.8, "A4s": 0.6, "A3s": 0.5, "A2s": 0.4,
        "KQs": 0.4, "KJs": 0.25, "KTs": 0.1,
        "QJs": 0.15, "QTs": 0.05,
        "JTs": 0.05,
        "AKo": 0.15,
    },
    "CO": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1,
        "44": 1, "33": 1, "22": 0.771,
        "AKs": 0.9, "AQs": 0.6, "AJs": 0.35, "ATs": 0.25,
        "A9s": 0.1, "A8s": 0.05,
        "A7s": 0.1, "A6s": 0.1,
        "A5s": 0.85, "A4s": 0.65, "A3s": 0.55, "A2s": 0.45,
        "KQs": 0.45, "KJs": 0.3, "KTs": 0.15, "K9s": 0.05,
        "QJs": 0.2, "QTs": 0.1,
        "JTs": 0.1, "J9s": 0.05,
        "T9s": 0.05,
        "AKo": 0.15,
    },
    "BTN": {
        "AA": 1, "KK": 1, "QQ": 0.92, "JJ": 0.85, "TT": 0.7,
        "99": 0.55, "88": 0.55, "77": 0.55, "66": 0.55, "55": 0.55,
        "44": 0.42, "33": 0.42, "22": 0.42,
        "AKs": 0.9, "AQs": 0.65, "AJs": 0.4, "ATs": 0.3,
        "A9s": 0.15, "A8s": 0.1,
        "A7s": 0.15, "A6s": 0.15,
        "A5s": 0.85, "A4s": 0.7, "A3s": 0.6, "A2s": 0.5,
        "KQs": 0.5, "KJs": 0.35, "KTs": 0.2, "K9s": 0.1,
        "QJs": 0.25, "QTs": 0.15, "Q9s": 0.05,
        "JTs": 0.15, "J9s": 0.1,
        "T9s": 0.1, "98s": 0.05,
        "87s": 0.05,
        "AKo": 0.15,
    },
}


# =============================================================================
# ADJ 4+5: BB call ranges
# Pairs: preserved from originals (adj 7 excluded)
# Suited: total_defense - 3bet_freq (position-specific defense rates)
# Offsuit: marginal hands widened; AKo call 0.85 + 3-bet 0.15
# =============================================================================

# Total defense rates for suited hands (call + 3bet ≤ this)
suited_defense = {
    "UTG": {
        "AKs": 1.0, "AQs": 1.0, "AJs": 1.0, "ATs": 1.0,
        "A9s": 0.91, "A8s": 0.69,
        "A7s": 0.35, "A6s": 0.24,
        "A5s": 1.0, "A4s": 0.91, "A3s": 0.69, "A2s": 0.57,
        "KQs": 1.0, "KJs": 0.91, "KTs": 0.69,
        "K9s": 0.35, "K8s": 0.18,
        "QJs": 0.8, "QTs": 0.57, "Q9s": 0.24,
        "JTs": 0.69, "J9s": 0.24,
        "T9s": 0.46, "T8s": 0.18,
        "98s": 0.35, "87s": 0.18,
    },
    "UTG1": {
        "AKs": 1.0, "AQs": 1.0, "AJs": 1.0, "ATs": 1.0,
        "A9s": 0.97, "A8s": 0.74,
        "A7s": 0.41, "A6s": 0.29,
        "A5s": 1.0, "A4s": 0.97, "A3s": 0.74, "A2s": 0.63,
        "KQs": 1.0, "KJs": 0.97, "KTs": 0.74,
        "K9s": 0.41, "K8s": 0.24,
        "QJs": 0.86, "QTs": 0.63, "Q9s": 0.29,
        "JTs": 0.74, "J9s": 0.29,
        "T9s": 0.52, "T8s": 0.24,
        "98s": 0.41, "87s": 0.24,
    },
    "LJ": {
        "AKs": 1.0, "AQs": 1.0, "AJs": 1.0, "ATs": 1.0,
        "A9s": 1.0, "A8s": 0.8,
        "A7s": 0.52, "A6s": 0.35,
        "A5s": 1.0, "A4s": 1.0, "A3s": 0.8, "A2s": 0.69,
        "KQs": 1.0, "KJs": 1.0, "KTs": 0.8,
        "K9s": 0.46, "K8s": 0.29, "K7s": 0.12,
        "QJs": 0.91, "QTs": 0.69, "Q9s": 0.35, "Q8s": 0.12,
        "JTs": 0.8, "J9s": 0.41, "J8s": 0.12,
        "T9s": 0.57, "T8s": 0.29,
        "98s": 0.46, "87s": 0.29, "76s": 0.12,
    },
    "HJ": {
        "AKs": 1.0, "AQs": 1.0, "AJs": 1.0, "ATs": 1.0,
        "A9s": 1.0, "A8s": 0.91,
        "A7s": 0.63, "A6s": 0.46,
        "A5s": 1.0, "A4s": 1.0, "A3s": 0.86, "A2s": 0.74,
        "KQs": 1.0, "KJs": 1.0, "KTs": 0.91,
        "K9s": 0.57, "K8s": 0.35, "K7s": 0.18,
        "QJs": 0.97, "QTs": 0.74, "Q9s": 0.41, "Q8s": 0.18,
        "JTs": 0.86, "J9s": 0.46, "J8s": 0.18,
        "T9s": 0.63, "T8s": 0.35,
        "98s": 0.46, "97s": 0.12,
        "87s": 0.35, "76s": 0.18,
    },
    "CO": {
        "AKs": 1.0, "AQs": 1.0, "AJs": 1.0, "ATs": 1.0,
        "A9s": 1.0, "A8s": 1.0,
        "A7s": 0.8, "A6s": 0.63,
        "A5s": 1.0, "A4s": 1.0, "A3s": 0.97, "A2s": 0.86,
        "KQs": 1.0, "KJs": 1.0, "KTs": 1.0,
        "K9s": 0.69, "K8s": 0.46, "K7s": 0.29, "K6s": 0.12,
        "QJs": 1.0, "QTs": 0.86, "Q9s": 0.52,
        "Q8s": 0.29, "Q7s": 0.12,
        "JTs": 0.91, "J9s": 0.57, "J8s": 0.29, "J7s": 0.12,
        "T9s": 0.74, "T8s": 0.46, "T7s": 0.12,
        "98s": 0.57, "97s": 0.24,
        "87s": 0.46, "86s": 0.12,
        "76s": 0.35, "65s": 0.24, "54s": 0.12,
    },
    "BTN": {
        "AKs": 1.0, "AQs": 1.0, "AJs": 1.0, "ATs": 1.0,
        "A9s": 1.0, "A8s": 1.0,
        "A7s": 0.91, "A6s": 0.8,
        "A5s": 1.0, "A4s": 1.0, "A3s": 1.0, "A2s": 0.91,
        "KQs": 1.0, "KJs": 1.0, "KTs": 1.0,
        "K9s": 0.8, "K8s": 0.57, "K7s": 0.41,
        "K6s": 0.24, "K5s": 0.12,
        "QJs": 1.0, "QTs": 0.97, "Q9s": 0.63,
        "Q8s": 0.41, "Q7s": 0.18,
        "JTs": 1.0, "J9s": 0.69, "J8s": 0.41, "J7s": 0.18,
        "T9s": 0.86, "T8s": 0.57, "T7s": 0.24,
        "98s": 0.69, "97s": 0.35, "96s": 0.12,
        "87s": 0.57, "86s": 0.24,
        "76s": 0.46, "75s": 0.12,
        "65s": 0.35, "64s": 0.12,
        "54s": 0.24, "43s": 0.07,
    },
}

# BB call pairs (preserved from originals, adj 7 excluded)
bb_call_pairs = {
    "UTG":  {"99": 0.84, "88": 1, "77": 1, "66": 1, "55": 1, "44": 1, "33": 1, "22": 1},
    "UTG1": {"88": 0.931, "77": 1, "66": 1, "55": 1, "44": 1, "33": 1, "22": 1},
    "LJ":   {"77": 0.26, "66": 1, "55": 1, "44": 1, "33": 1, "22": 1},
    "HJ":   {"55": 0.067, "44": 1, "33": 1, "22": 1},
    "CO":   {"22": 0.229},
    "BTN": {
        "QQ": 0.08, "JJ": 0.15, "TT": 0.3,
        "99": 0.45, "88": 0.45, "77": 0.45, "66": 0.45, "55": 0.45,
        "44": 0.58, "33": 0.58, "22": 0.58,
    },
}

# BB call offsuit (widened vs prior pass; AKo 0.85 + 3-bet 0.15)
bb_call_offsuit = {
    "UTG": {
        "AKo": 0.85, "AQo": 1, "AJo": 0.85, "ATo": 0.57,
        "KQo": 0.57, "KJo": 0.3,
        "A9o": 0.3,
    },
    "UTG1": {
        "AKo": 0.85, "AQo": 1, "AJo": 0.9, "ATo": 0.68,
        "KQo": 0.68, "KJo": 0.35, "KTo": 0.13,
        "A9o": 0.41, "A8o": 0.18,
        "QJo": 0.18,
    },
    "LJ": {
        "AKo": 0.85, "AQo": 1, "AJo": 1, "ATo": 0.85,
        "KQo": 0.85, "KJo": 0.57, "KTo": 0.24,
        "A9o": 0.57, "A8o": 0.3,
        "QJo": 0.41, "QTo": 0.13,
        "JTo": 0.13,
    },
    "HJ": {
        "AKo": 0.85, "AQo": 1, "AJo": 1, "ATo": 1,
        "KQo": 1, "KJo": 0.85, "KTo": 0.46,
        "A9o": 0.79, "A8o": 0.46,
        "A7o": 0.24, "A6o": 0.13,
        "QJo": 0.57, "QTo": 0.3,
        "JTo": 0.24, "K9o": 0.18,
    },
    "CO": {
        "AKo": 0.85, "AQo": 1, "AJo": 1, "ATo": 1,
        "KQo": 1, "KJo": 1, "KTo": 0.85,
        "A9o": 1, "A8o": 0.79, "A7o": 0.46,
        "A6o": 0.3, "A5o": 0.35,
        "K9o": 0.46, "K8o": 0.18,
        "QJo": 0.85, "QTo": 0.57, "Q9o": 0.24,
        "JTo": 0.46, "J9o": 0.24,
        "T9o": 0.24,
    },
    "BTN": {
        "AKo": 0.85, "AQo": 1, "AJo": 1, "ATo": 1,
        "KQo": 1, "KJo": 1, "KTo": 1,
        "A9o": 1, "A8o": 1, "A7o": 0.85,
        "A6o": 0.57, "A5o": 0.85, "A4o": 0.35,
        "K9o": 0.79, "K8o": 0.41, "K7o": 0.18,
        "QJo": 1, "QTo": 0.85, "Q9o": 0.46,
        "Q8o": 0.18,
        "JTo": 0.68, "J9o": 0.41,
        "T9o": 0.57, "T8o": 0.18,
    },
}


# =============================================================================
# Opener call-vs-3bet ranges (subset of open, IP vs BB)
# For CO/BTN: exclude pairs that go to existing 4-bet node
# =============================================================================

opener_call_3bet = {
    "UTG": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 0.75, "44": 0.5,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 0.75, "A8s": 0.5, "A5s": 0.75,
        "KQs": 1, "KJs": 1, "KTs": 0.5,
        "QJs": 0.75, "QTs": 0.5,
        "JTs": 0.75,
        "T9s": 0.5,
        "AKo": 1, "AQo": 1,
    },
    "UTG1": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1, "44": 0.75,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 0.5, "A5s": 0.75,
        "KQs": 1, "KJs": 1, "KTs": 0.75,
        "QJs": 1, "QTs": 0.5,
        "JTs": 0.75,
        "T9s": 0.5,
        "AKo": 1, "AQo": 1, "AJo": 0.5,
    },
    "LJ": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1, "44": 1,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 0.75, "A7s": 0.5,
        "A5s": 1, "A4s": 0.25,
        "KQs": 1, "KJs": 1, "KTs": 0.75, "K9s": 0.25,
        "QJs": 1, "QTs": 0.75,
        "JTs": 1, "J9s": 0.25,
        "T9s": 0.75, "98s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 0.75, "ATo": 0.5,
    },
    "HJ": {
        "AA": 1, "KK": 1, "QQ": 1, "JJ": 1, "TT": 1,
        "99": 1, "88": 1, "77": 1, "66": 1, "55": 1, "44": 1,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 1, "A7s": 0.75,
        "A6s": 0.5, "A5s": 1, "A4s": 0.5,
        "KQs": 1, "KJs": 1, "KTs": 1,
        "K9s": 0.75, "K8s": 0.25,
        "QJs": 1, "QTs": 0.75, "Q9s": 0.25,
        "JTs": 1, "J9s": 0.5,
        "T9s": 0.75, "T8s": 0.25,
        "98s": 0.5, "87s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 0.75,
        "KJo": 0.5,
    },
    # CO: exclude AA-TT (4-bet), 99 split with 4-bet
    "CO": {
        "99": 0.986, "88": 1, "77": 1, "66": 1, "55": 1, "44": 1,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 1, "A7s": 1,
        "A6s": 0.75, "A5s": 1, "A4s": 1,
        "A3s": 0.5, "A2s": 0.5,
        "KQs": 1, "KJs": 1, "KTs": 1,
        "K9s": 1, "K8s": 0.75, "K7s": 0.5, "K6s": 0.25,
        "QJs": 1, "QTs": 1, "Q9s": 0.75, "Q8s": 0.25,
        "JTs": 1, "J9s": 0.75, "J8s": 0.25,
        "T9s": 1, "T8s": 0.75, "T7s": 0.25,
        "98s": 0.75, "97s": 0.25,
        "87s": 0.75, "86s": 0.25,
        "76s": 0.5, "65s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 1,
        "A9o": 0.5,
        "KJo": 1, "KTo": 0.75, "K9o": 0.25,
        "QJo": 0.75, "QTo": 0.25,
    },
    # BTN: exclude AA-JJ (4-bet), TT split
    "BTN": {
        "TT": 0.247, "99": 0.986,
        "88": 1, "77": 1, "66": 1, "55": 1, "44": 1,
        "AKs": 1, "AQs": 1, "AJs": 1, "ATs": 1,
        "A9s": 1, "A8s": 1, "A7s": 1, "A6s": 1,
        "A5s": 1, "A4s": 1, "A3s": 0.75, "A2s": 0.75,
        "KQs": 1, "KJs": 1, "KTs": 1,
        "K9s": 1, "K8s": 1, "K7s": 0.75,
        "K6s": 0.5, "K5s": 0.25,
        "QJs": 1, "QTs": 1, "Q9s": 0.75,
        "Q8s": 0.5, "Q7s": 0.25,
        "JTs": 1, "J9s": 1, "J8s": 0.5, "J7s": 0.25,
        "T9s": 1, "T8s": 0.75, "T7s": 0.25,
        "98s": 1, "97s": 0.5,
        "87s": 1, "86s": 0.5,
        "76s": 0.75, "75s": 0.25,
        "65s": 0.5, "64s": 0.25,
        "54s": 0.25,
        "AKo": 1, "AQo": 1, "AJo": 1, "ATo": 1,
        "A9o": 0.75, "A8o": 0.5,
        "KJo": 1, "KTo": 1, "K9o": 0.5,
        "QJo": 1, "QTo": 0.5,
        "JTo": 0.25,
    },
}


def build_bb_call(pos):
    """Combine pairs + suited (defense - 3bet) + offsuit into BB call range."""
    result = {}

    # Pairs (unchanged per user request)
    result.update(bb_call_pairs[pos])

    # Suited: call_freq = total_defense - 3bet_freq
    threeb = bb_3bet[pos]
    for hand, total_def in suited_defense[pos].items():
        threeb_f = threeb.get(hand, 0)
        call_f = max(0, round(total_def - threeb_f, 3))
        if call_f > 0.005:
            result[hand] = round(call_f, 2)

    # Offsuit
    result.update(bb_call_offsuit[pos])

    return result


def cap_at_upstream(downstream, upstream):
    """Cap downstream range frequencies at upstream range frequencies."""
    capped = {}
    for hand, freq in downstream.items():
        cap = upstream.get(hand, 0)
        if cap < 0.005:
            continue
        capped[hand] = round(min(freq, cap), 3)
    return capped


def sync_btn_opener_fourbet_response_vs_flat(sizing: str) -> None:
    """
    Opener TT/99 appear in both flat-call vs 3-bet and 4-bet continuation files
    under BTN/.../BB/10.5bb/BTN/. Sibling frequencies must sum to <= 1.
    """
    path = f"{BASE}/BTN/{sizing}/BB/10.5bb/BTN/23.0bb/BB/Call/BTN_range.txt"
    if not os.path.exists(path):
        return
    flat = opener_call_3bet["BTN"]
    d = read_range(path)
    for hand in ("TT", "99"):
        if hand in d and hand in flat:
            d[hand] = round(max(0.0, 1.0 - float(flat[hand])), 3)
    write_range(path, d)
    print(f"\n=== BTN 4-bet response TT/99 (conservation vs flat call) ===\n  wrote {path.split('8max_range_4bet/')[1]}")


def main():
    positions = ["UTG", "UTG1", "LJ", "HJ", "CO", "BTN"]
    sizing = "2.1bb"

    for pos in positions:
        print(f"\n=== {pos} vs BB ===")
        base = f"{BASE}/{pos}/{sizing}/BB"

        # 1. Opener opening range
        write_range(f"{base}/Call/{pos}_range.txt", opener_open[pos])

        # 2. BB call range
        bb_call = build_bb_call(pos)
        write_range(f"{base}/Call/BB_range.txt", bb_call)

        # 3. BB 3-bet range
        write_range(f"{base}/10.5bb/{pos}/Call/BB_range.txt", bb_3bet[pos])

        # 4. Opener call-vs-3bet (cap at opener open for subset safety)
        call3 = opener_call_3bet[pos]
        call3_capped = cap_at_upstream(call3, opener_open[pos])
        write_range(f"{base}/10.5bb/{pos}/Call/{pos}_range.txt", call3_capped)

    # =========================================================================
    # Fix 4-bet node BB ranges for CO and BTN (cap suited at new 3-bet freq)
    # =========================================================================
    for pos in ["CO", "BTN"]:
        fourbet_bb_path = f"{BASE}/{pos}/{sizing}/BB/10.5bb/{pos}/23.0bb/BB/Call/BB_range.txt"
        if os.path.exists(fourbet_bb_path):
            print(f"\n=== {pos} 4-bet node BB range (subset fix) ===")
            old = read_range(fourbet_bb_path)
            new_3bet = bb_3bet[pos]
            fixed = cap_at_upstream(old, new_3bet)
            write_range(fourbet_bb_path, fixed)

    sync_btn_opener_fourbet_response_vs_flat(sizing)

    print("\nDone! All ranges updated.")


if __name__ == "__main__":
    main()
