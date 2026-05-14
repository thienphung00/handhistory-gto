# GTO Summary Files — Format & Architecture Report

Audit of `data/handhistory_solved/GG20260508-1130_Bounty_Hunters_2.50_7Max/gto_summary/` (one-tournament sample). 20 per-hand JSON summaries produced by the solver adapter from parsed GG hand histories.

| Metric | Value |
| --- | --- |
| Hand summaries | 20 |
| Total on-disk | 33 KB |
| Avg file size | 1.65 KB |
| Unique canonical spots | 19 / 20 |
| Cache hits | 20 / 20 |

---

## 1. Layout & file naming

Each tournament directory contains a `gto_summary/` folder, and inside it one JSON per hand, named `<hand_id>.json` (e.g. `TM5923618704.json`). Filenames mirror `hand_id` exactly, so files are content-addressed by the hand they describe — no collisions possible within a tournament.

> **Warning — Layout is inconsistent across the dataset**
>
> Sibling tournaments under `data/handhistory_solved/` are stored as flat `<tournament>.summary.json` files (a single JSON containing one hand, not the whole tournament). Only `GG20260508-1130_Bounty_Hunters_2.50_7Max` uses the folder-per-tournament, file-per-hand layout. Two output shapes coexist with no schema version, forcing every consumer to branch on directory presence.

---

## 2. Top-level schema

All 20 files share an identical top-level key set (no shape drift inside this directory). Twelve keys, three of them nullable (`flop_line`, `turn_line`, `river_line`, `recommendation_hero_row_fallback`).

| Key | Type | Notes |
| --- | --- | --- |
| `hand_id` | string | TM-prefixed hand identifier; mirrors filename. |
| `canonical` | object | Stable bucket identity (spot, role, stack, texture). |
| `solve` | object | Solver run identity: tree_id, cache_hit, cache_key. |
| `assumptions` | object | Solver knobs (iterations, threads, bet sizes). |
| `spot` | object | Concrete board, pot, stacks, seat assignments. |
| `hero_hand` | string | Hero hole cards, e.g. `Kc9d`. 4 chars. |
| `flop_line` | string \| null | Action history on flop in compact form. |
| `turn_line` | string \| null | Action history on turn (null if not reached). |
| `river_line` | string \| null | Action history on river (null if not reached). |
| `recommendation` | object<string, number> | Action → mix probability, sums ~1. |
| `recommendation_hero_row_fallback` | string \| null | e.g. `population_mean` when hero combo missing. |
| `recommendation_uniform_action_fallback` | boolean | True when uniform mix substituted. |

### `canonical` (bucket identity)

| Key | Type | Notes |
| --- | --- | --- |
| `hand_id` | string | Duplicate of root key (redundant). |
| `spot_type` | enum | SRP, 3BP, 4BP, LIMP. |
| `pf-aggressor` | string \| null | Position label of preflop aggressor. Note: dash-cased. |
| `hero_ip` | boolean | Hero is in-position on flop. |
| `players` | int | Always 2 in this dataset (heads-up postflop). |
| `pos_abstract` | string | Coarse positional bucket (`OOP_BLINDS__IP_BTN`, …). |
| `flop_role` | enum | OOP_AGGRESSOR / OOP_CALLER / IP_AGGRESSOR / IP_CALLER / UNKNOWN. |
| `stack_bb_bucket` | string | Effective stack bucket (`0_20bb`, `20_35bb`, …). |
| `board_texture` | enum | RAINBOW_DRY, TWO_TONE, MONOTONE, BROADWAY_WET, … |
| `canonical_spot_id` | string | Composite human-readable bucket id. |
| `solve_cache_key` | string | Composite key used to look up tree solve. |

### `solve` (run identity)

| Key | Type | Notes |
| --- | --- | --- |
| `tree_id` | string | `heads_up__flop_primary_{33,50,75}pct`. |
| `cache_hit` | boolean | Always true here — every spot reused a prior solve. |
| `cache_key` | string (hex64) | SHA-256 of tree+ranges+board (presumed). |

### `assumptions` (solver knobs)

| Key | Type | Notes |
| --- | --- | --- |
| `node` | enum | `flop_root`, `flop_traversal`, `turn_traversal`, `river_root`, `river_traversal`. |
| `line_used` | boolean | True if a real action line walked the tree. |
| `range_policy` | string | `static_8max_preflop` (constant). |
| `iterations` | int | Always 200. |
| `accuracy` | float | Always 0.5. |
| `threads` | int | Always 8. |
| `isomorphism` | 0\|1 | Always 1. |
| `flop_bet_pct` | int | Chosen flop bet size (33/50/75). |
| `turn_bet_pct` | int | Always 75. |
| `river_bet_pct` | int | Always 75. |
| `flop_bet_pcts_configured` | int[] | Always `[33, 75]`. |
| `turn_bet_pcts_configured` | int[] | Always `[75]`. |
| `river_bet_pcts_configured` | int[] | Always `[75, 125]`. |

### `spot` (concrete instance)

| Key | Type | Notes |
| --- | --- | --- |
| `board` | string | 5–10 chars: 3, 4, or 5 cards concatenated. |
| `board_solver` | string | Same cards, comma-separated for TexasSolver. |
| `pot_bb` | float | Pot at solve node, 3.0–69.0bb in this set. |
| `eff_stack_bb` | float | Effective stacks; 1.0–100.0 here (note: 1.0 looks like a jam edge case). |
| `pos` | string | Concrete matchup, e.g. `BTNvsBB`. |
| `hero_seat` | string | BB / SB / BTN / CO / HJ / LJ / UTG. |
| `villain_seat` | string | Same vocabulary. |
| `hero_ip` | boolean | Mirrors `canonical.hero_ip`. |
| `ip_seat` | string | |
| `oop_seat` | string | |

### Representative file: `TM5923618704.json` (1641 B)

```json
{
  "hand_id": "TM5923618704",
  "canonical": {
    "spot_type": "3BP",
    "pf-aggressor": "BB",
    "hero_ip": false,
    "players": 2,
    "pos_abstract": "OOP_BLINDS__IP_BLINDS",
    "flop_role": "OOP_AGGRESSOR",
    "stack_bb_bucket": "0_20bb",
    "board_texture": "RAINBOW_DRY",
    "canonical_spot_id": "SBvsBB__3BP__OOP_AGGRESSOR__0_20bb__RAINBOW_DRY",
    "solve_cache_key": "OOP_BLINDS__IP_BLINDS__3BP__OOP_AGGRESSOR__0_20bb__RAINBOW_DRY"
  },
  "solve": {
    "tree_id": "heads_up__flop_primary_33pct",
    "cache_hit": true,
    "cache_key": "07dd4a00…949adb41"
  },
  "assumptions": { "node": "river_root", "iterations": 200, "threads": 8, "...": "..." },
  "spot": { "board": "6hQd3s4d2s", "pot_bb": 15.0, "eff_stack_bb": 20.0, "...": "..." },
  "hero_hand": "Kc9d",
  "flop_line": null,
  "turn_line": null,
  "river_line": null,
  "recommendation": { "check": 0.333, "bet_33": 0.667 },
  "recommendation_hero_row_fallback": null,
  "recommendation_uniform_action_fallback": false
}
```

---

## 3. Content distributions across the 20 hands

### Spot type

| Spot type | Hands |
| --- | ---: |
| SRP | 11 |
| 3BP | 5 |
| LIMP | 3 |
| 4BP | 1 |

### Solver node entered

| Node | Hands |
| --- | ---: |
| `river_traversal` | 10 |
| `river_root` | 6 |
| `turn_traversal` | 3 |
| `flop_traversal` | 1 |

### Board texture

| Texture | Hands |
| --- | ---: |
| BROADWAY_WET | 5 |
| RAINBOW_DRY | 4 |
| TWO_TONE | 3 |
| LOW_CONNECTED | 3 |
| MONOTONE | 2 |
| A_HIGH_DRY | 2 |
| LOW_PAIRED_TWOTONE | 1 |

### Flop role

| Role | Hands |
| --- | ---: |
| OOP_CALLER | 7 |
| IP_AGGRESSOR | 5 |
| OOP_AGGRESSOR | 3 |
| UNKNOWN | 3 |
| IP_CALLER | 2 |

### Effective stack bucket

| Bucket | Hands |
| --- | ---: |
| `0_20bb` | 9 |
| `20_35bb` | 5 |
| `75_90bb` | 2 |
| `90_110bb` | 2 |
| `35_45bb` | 1 |
| `55_65bb` | 1 |

### Recommendation action keys (occurrence)

| Action key | Files mentioning |
| --- | ---: |
| `check` | 16 |
| `bet_33` | 15 |
| `bet_75` | 3 |
| `call` | 4 |
| `fold` | 4 |
| `raise_100_000000` | 2 |
| `raise_42_000000` | 1 |
| `raise_80_000000` | 1 |

---

## 4. Architecture findings

### P1 — Two output shapes for the same artifact

The new tournament uses `handhistory_solved/<tournament>/gto_summary/<hand>.json`; all older tournaments are flat `<tournament>.summary.json` files containing a single hand. The flat files lack `canonical`, `solve`, `turn_line`, `river_line`, and the two `recommendation_*_fallback` flags. Any reader has to handle both shapes silently. There is no `schema_version` field anywhere.

### P1 — `assumptions.flop_bet_pct` is reported but the script ignores its parameter

`src/solver_adapter/script.py` accepts `flop_bet_pct / turn_bet_pct / river_bet_pct` kwargs but the first body line is `_ = tree_spec, flop_bet_pct, turn_bet_pct, river_bet_pct` — the values are discarded and the hardcoded lists `[33, 75]` / `[75]` / `[75, 125]` always win. The summary writes those exact arrays to `*_bet_pcts_configured` in every file (100% identical across the 20 samples), confirming the parameters are dead. Either thread the args through to the script or drop them from the public signature.

### P2 — Solver-run constants are duplicated 20× per tournament

`iterations=200`, `accuracy=0.5`, `threads=8`, `isomorphism=1`, `range_policy="static_8max_preflop"`, and the three `*_bet_pcts_configured` arrays are identical in every file. That is roughly 250 redundant bytes per hand (~15% of file size). A single tournament-level `manifest.json` with the run profile would let per-hand files reference it by id and shrink each summary to the hand-specific payload.

### P2 — Recommendation action keys use two incompatible naming conventions

Bet keys are `bet_33`, `bet_75` (integer pct). Raise keys are `raise_42_000000`, `raise_80_000000`, `raise_100_000000` — the solver's float pct serialised with underscores instead of a dot. Mixing two formats forces every downstream consumer to write a custom parser for the action label.

> Suggested: emit a stable `{ action, sizing_pct }` pair per entry, or normalise to integer pct (`raise_42`, `raise_80`, `raise_100`).

### P2 — `canonical_spot_id` collides while `cache_key` does not

Two of 20 files share the same `canonical_spot_id` (`SBvsBB__LIMP__UNKNOWN__0_20bb__TWO_TONE`) but have distinct `cache_key` hex digests. That is fine semantically — different boards / lines hash differently — but it means `canonical_spot_id` is *not* the identity of a solve, only of a bucket. Document this explicitly, and consider renaming to `spot_bucket_id` to avoid future misuse as a cache key.

### P1 — Fallback rate is high enough to need a tournament-level health metric

| Metric | Value |
| --- | --- |
| `hero_row_fallback = population_mean` | 5 / 20 |
| `uniform_action_fallback = true` | 2 / 20 |
| `flop_role = UNKNOWN` | 3 / 20 |

25% of hands fell back to a population mean for the hero combo and 10% returned a uniform action mix. These flags are buried in per-hand files; the consumer has to walk all 20 to know the tournament's data quality. Surface aggregate fallback counts in the proposed tournament manifest so dashboards can flag low-confidence runs.

### P3 — Naming inconsistencies and minor redundancies

- `canonical.pf-aggressor` uses kebab-case while every other key in the file is snake_case. Rename to `pf_aggressor`.
- `canonical.hand_id` duplicates the root `hand_id`.
- `canonical.hero_ip` duplicates `spot.hero_ip`.
- `spot.board` and `spot.board_solver` are trivially derivable from each other; pick one canonical form and let the consumer reformat.
- `canonical.players` is constant `2`; either extend the schema to multiway or drop it.

### P3 — Edge data values worth confirming

- `eff_stack_bb = 1.0` appears in one hand. Either a real shove-or-fold edge case or a parser artifact; add a sanity guard so the solver does not silently model a 1bb tree.
- `flop_role = UNKNOWN` is paired with `spot_type = LIMP` three times. UNKNOWN is currently doubling as "limp pot, no preflop aggressor" — give it a real value (e.g. `NO_PFR`) so consumers can distinguish it from an actual classifier failure.

---

## 5. Recommended target schema

Move the run profile up one level and split per-hand files into a thin core plus the recommendation. Concretely:

### `tournament/manifest.json` (new)

```json
{
  "schema_version": 2,
  "tournament_id": "GG2026...",
  "run_profile": {
    "tree_id": "heads_up__flop_primary_33pct",
    "range_policy": "static_8max_preflop",
    "iterations": 200,
    "accuracy": 0.5,
    "threads": 8,
    "isomorphism": 1,
    "flop_bet_pcts": [33, 75],
    "turn_bet_pcts": [75],
    "river_bet_pcts": [75, 125]
  },
  "hands": ["TM5923617492", "..."],
  "data_quality": {
    "total": 20,
    "uniform_action_fallback": 2,
    "hero_row_population_mean": 5,
    "flop_role_unknown": 3
  }
}
```

### `gto_summary/<hand_id>.json` (slimmed)

```json
{
  "schema_version": 2,
  "hand_id": "TM5923618704",
  "spot_bucket_id": "SBvsBB__3BP__OOP_AGGRESSOR__0_20bb__RAINBOW_DRY",
  "spot": {
    "board": ["6h", "Qd", "3s", "4d", "2s"],
    "pot_bb": 15.0,
    "eff_stack_bb": 20.0,
    "pos": "SBvsBB",
    "hero_seat": "BB",
    "hero_ip": false
  },
  "solve": {
    "node": "river_root",
    "line_used": false,
    "flop_bet_pct": 33,
    "turn_bet_pct": 75,
    "river_bet_pct": 75,
    "cache_key": "07dd4a00...949adb41"
  },
  "hero_hand": "Kc9d",
  "lines": { "flop": null, "turn": null, "river": null },
  "recommendation": [
    { "action": "check", "freq": 0.333 },
    { "action": "bet", "sizing_pct": 33, "freq": 0.667 }
  ],
  "fallbacks": { "hero_row": null, "uniform_action": false }
}
```

---

## 6. Summary of action items

| Priority | Item | Effort |
| :---: | --- | :---: |
| P1 | Migrate legacy flat `.summary.json` files into the directory layout; add `schema_version` | M |
| P1 | Either honor or remove the `*_bet_pct` kwargs of `build_solver_script` (currently dead) | S |
| P1 | Surface fallback counts in a tournament-level manifest | S |
| P2 | Move run-constant assumptions into the manifest; trim per-hand file size | S |
| P2 | Normalize recommendation action keys (drop `_000000`, unify naming) | S |
| P2 | Rename `canonical_spot_id` → `spot_bucket_id`; document `cache_key` as the true solve identity | S |
| P3 | Snake-case `pf_aggressor`, drop redundant duplicates (`hand_id`, `hero_ip`, `board_solver`) | S |
| P3 | Replace `flop_role = UNKNOWN` with semantic `NO_PFR` for limp pots | S |
| P3 | Sanity-guard `eff_stack_bb < ~3` to avoid degenerate trees | S |

---

*Source files inspected: 20 JSON summaries (all `cache_hit=true`), plus `src/solver_adapter/script.py` for run-profile context.*
