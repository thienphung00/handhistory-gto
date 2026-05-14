# 8max_range_4bet

Preflop GTO range tree for 8-max poker, capped at the 4-bet layer. Each leaf folder contains weighted hand-class ranges for both players remaining in the pot.

| Metric | Value |
|---|---|
| Total range files | 156 |
| Positions | 8 |
| Max tree depth (bets) | 4 |
| Open-raise positions | 7 |

---

## Game Tree Structure

The directory tree encodes the preflop betting sequence as a path. Each folder level alternates between a position and a bet size, tracing the action from open-raise through 3-bet and 4-bet responses.

### Directory Path Schema

```
8max_range_4bet/
  <OPENER>/                     # Position that open-raises (UTG..SB)
    <OPEN_SIZE>bb/              # Open-raise size in big blinds
      <RESPONDER>/              # Position responding (behind opener)
        Call/                   # Flat-call leaf (2 range files)
          <OPENER>_range.txt
          <RESPONDER>_range.txt
        <3BET_SIZE>bb/          # 3-bet sizing
          <OPENER>/             # Opener faces the 3-bet
            Call/               # Opener calls 3-bet (2 range files)
            <4BET_SIZE>bb/      # Opener 4-bets
              <3BETTOR>/        # 3-bettor faces the 4-bet
                Call/           # 3-bettor calls 4-bet (2 range files)
```

## Sizing Model

All sizes are derived from the `PreflopSizing` dataclass in **sizing.py**, using multiplier-based formulas rounded to the nearest half-BB.

| Parameter | Value | Description |
|---|---|---|
| Open (IP) | 2.1 bb | Standard open-raise for UTG through BTN |
| Open (SB) | 3.5 bb | SB open-raise (larger, out of position) |
| 3-bet IP | 3.5x open | In-position 3-bet multiplier |
| 3-bet OOP | 5.0x open | Out-of-position 3-bet multiplier |
| 4-bet IP | 2.2x 3-bet | In-position 4-bet multiplier |
| 4-bet OOP | 2.5x 3-bet | Out-of-position 4-bet multiplier |

### Resulting Bet Sizes

| Line | Open | 3-bet | 4-bet |
|---|---|---|---|
| EP/MP/LP open vs IP 3-bet | 2.1 bb | 7.5 bb | 19.0 bb |
| EP/MP/LP open vs OOP 3-bet (SB/BB) | 2.1 bb | 10.5 bb | 23.0 bb |
| SB open vs BB 3-bet | 3.5 bb | 12.5 bb | 31.5 bb |
| SB limp vs BB iso-raise | 1.0 bb | 3.5 bb | -- |

---

## Positions and Matchups

8 positions in preflop action order. Each opener generates lines against every position behind them. EP/MP openers do not 4-bet vs blind 3-bets (call or fold only).

| Position | Group | Open size | 4-bet vs blinds? |
|---|---|---|---|
| UTG | EP | 2.1 bb | No |
| UTG1 | EP | 2.1 bb | No |
| LJ | MP | 2.1 bb | No |
| HJ | MP | 2.1 bb | No |
| CO | LP | 2.1 bb | Yes |
| BTN | LP | 2.1 bb | Yes |
| SB | Blind | 3.5 bb (raise) / 1.0 bb (limp) | Yes |
| BB | Blind | -- (acts last) | -- |

---

## Example Paths and File Contents

### BTN opens, BB flat-calls [2 levels deep]

```
BTN/2.1bb/BB/Call/BTN_range.txt
```
BTN open range: 91 hand classes at weight 1.0 (full opening range)

```
BTN/2.1bb/BB/Call/BB_range.txt
```
BB call range: 81 classes at 0.5-1.0 weights (calling range vs BTN open)

### BTN opens, BB 3-bets, BTN calls [4 levels deep]

```
BTN/2.1bb/BB/10.5bb/BTN/Call/BTN_range.txt
  -> 99:0.986, 88:1, 77:1, ... AQs:1, AKo:1 ...  (45 hand classes)

BTN/2.1bb/BB/10.5bb/BTN/Call/BB_range.txt
  -> BB's 3-bet range that BTN is calling against
```

### BTN opens, BB 3-bets, BTN 4-bets, BB calls [6 levels deep, max]

```
BTN/2.1bb/BB/10.5bb/BTN/23.0bb/BB/Call/BTN_range.txt
  -> AA:1, KK:1, QQ:1, JJ:1, TT:1, 99:0.014  (6 hand classes)

BTN/2.1bb/BB/10.5bb/BTN/23.0bb/BB/Call/BB_range.txt
  -> AA:0.58, KK:0.58, QQ:0.58, JJ:1, TT:1, ... (27 hand classes)
```

### SB limp, BB iso-raise, SB calls [SB special]

```
SB/1.0bb/BB/3.5bb/SB/Call/SB_range.txt
  -> 22:0.941, AKs:1, AQs:1, KQs:1, AJs:1  (5 hand classes)
```

### SB opens, BB 3-bets, SB 4-bets, BB calls [SB deepest]

```
SB/3.5bb/BB/12.5bb/SB/31.5bb/BB/Call/BB_range.txt
  -> AA:0.58, KK:0.58, QQ:0.58, JJ:1, TT:1, ... (25 hand classes)
```

---

## Range File Format

Each `.txt` file is a single line of comma-separated hand-class entries in **HAND:WEIGHT** format. Weights range from 0 to 1, where 1.0 means the hand is always in the range and fractional values represent mixed strategies.

```
AA:1,KK:1,QQ:0.58,JJ:0.45,AKs:0.8,AQs:0.35,A5s:0.35,A4s:0.35
```

---

## Code Modules

All generation code lives in **src/game_tree_build/**. The tree is built programmatically from opening ranges, sizing parameters, and response policies, then exported to the folder structure.

| Module | Role |
|---|---|
| `__main__.py` | CLI entry point. Orchestrates full 8-max export: iterates all opener x defender pairs, builds trees, calls exporters. |
| `builder.py` | PreflopGameTreeBuilder class. Constructs Node tree: open -> 3-bet -> call/4-bet. Also handles SB limp -> BB iso special case. |
| `exporter.py` | Writes the folder structure. `export_open_vs_threebet_tree()` creates the 3-bet/4-bet directories; `export_open_vs_call_leaf()` creates flat-call leaves. |
| `defaults.py` | Default configs: PreflopSizing (2.1bb/3.5bb), VsThreeBetPolicy per position, forced 4-bet/fold hands, hand-split frequencies. |
| `sizing.py` | PreflopSizing dataclass. Multiplier-based bet size computation with round-to-half-BB. |
| `ranges.py` | Range class (weights dict). Parsing, serialization, strength ordering, and `split_by_fractions` for dividing ranges into call/fold/raise buckets. |
| `threebet_policy_v2.py` | ThreeBetPolicy: gap-driven 3-bet/call combo derivation for defenders vs openers. |
| `predefined.py` | Parses predefined opening ranges from markdown format files. |
| `gameplay_exporter.py` | Alternate generator: builds empirical range tree from actual hand history files instead of theoretical defaults. |
| `range_consistency.py` | Validation utilities ensuring range conservation across tree nodes. |
| `range_tree_validation.py` | Structural validation of the exported directory tree. |

---

## Generation Pipeline

1. **Load opening ranges** from JSON or markdown (predefined_ranges.md)
2. **Configure policies**: sizing, vs-3bet response fractions (call/fold/4bet), forced hands, hand splits
3. **Build tree nodes** via PreflopGameTreeBuilder for each opener x defender pair
4. **Derive defender ranges** using ThreeBetPolicy (gap-driven) or BB defense database
5. **Split opener range** into call/fold/4-bet buckets using hand-strength ordering with forced overrides
6. **Export to disk**: write pos_range.txt files at each Call leaf in the directory tree

CLI: `python -m game_tree_build --opening-ranges-md predefined_ranges.md --export-ranges-dir data/ranges/8max_range_4bet`
