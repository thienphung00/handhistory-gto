# Range Evaluation: 8max_range_4bet/SB

## 1. Overall Assessment

The SB folder contains serious structural defects that undermine the entire range set. Two of the five terminal nodes have **empty SB range files** (the raise→BB-call and the 4-bet→BB-call nodes), making it impossible to evaluate SB's postflop strategy at those critical decision points. The remaining SB ranges show subset violations, misplaced premiums (AA/KK/QQ flatting a 3-bet at 1.0), and zero blocker-driven bluff selection. BB's ranges are markedly better — showing appropriate mixing and reasonable width — but cannot compensate for the SB-side data failures.

**Decision Tree:**

| Node | Action Sequence | SB Hands | BB Hands | Status |
|------|----------------|----------|----------|--------|
| 1A | SB limps 1.0bb → BB checks | 24 (all 1.0) | ~155 (all 1.0) | Issues |
| 1B | SB limps 1.0bb → BB raises 3.5bb → SB calls | 5 | 18 (all 1.0) | Critical |
| 2A | SB raises 3.5bb → BB calls | **EMPTY** | ~74 (mixed) | Missing |
| 2B | SB raises 3.5bb → BB 3bets 12.5bb → SB calls | 13 (pairs only) | ~60 (mixed) | Critical |
| 2C | SB raises 3.5bb → BB 3bets 12.5bb → SB 4bets 31.5bb → BB calls | **EMPTY** | 25 (mixed) | Missing |

## 2. Strategic Strengths

- **Correct tree topology.** SB vs BB with both a limp (1.0bb) and raise (3.5bb) line, plus a 3-bet/4-bet continuation — matches modern solver output for blind vs blind play.
- **BB raise range vs limp is solid.** Node 1B's BB range (all 13 pairs + AKs, AQs, KQs, AJs, AKo) is a tight, value-heavy raising range vs SB limp. Correctly constructed.
- **BB 4-bet call has good mixing.** Node 2C's BB range uses 0.58 frequency on AA/KK/QQ/AKs (trapping some for 5-bet), 1.0 on JJ/TT/99, and 0.5 on suited hands — realistic solver-style construction.
- **BB 3-bet range uses 0.5 mixing.** Suited hands in the BB 3-bet range (Node 2B) are at 0.5, showing appropriate indifference-point mixing with a smooth trail-off (T3s:0.15).

## 3. Strategic Weaknesses

- **Two empty SB range files (Nodes 2A, 2C).** SB has no defined range at the raise→BB-call node or the 4-bet→BB-call node. These are the two most important nodes for SB's aggressive strategy.
- **Subset violation in limp tree.** AKs, AQs, KQs, AJs appear in the limp-call range (Node 1B) but are absent from the limp-check range (Node 1A). If SB limps these hands, they must be present at every downstream node including when BB checks.
- **SB call-vs-3bet is exclusively pairs.** Node 2B shows AA through 33 at 1.0 with zero non-pair hands. No AKs, AQs, suited broadways, or connectors. Theoretically impossible — flat-call ranges need postflop playability, not just set-mining pairs.
- **AA/KK/QQ flatting a 3-bet at 1.0.** These premiums appear at full frequency in the flat-call (Node 2B) with no 4-bet alternative visible (the 4-bet SB file is empty). AA and KK should almost always 4-bet from SB facing a 3-bet.
- **Limp-call range is extremely narrow.** Only 5 hands (~22 combos) call BB's raise after limping. With ~29 unique limped hands, SB folds ~82% to a raise — exploitably high fold frequency.

## 4. GTO Logic Review

SB's range construction violates core GTO principles at multiple nodes. The limp strategy is too passive — strong hands (AKs, AQs) should be in the raise range, not the limp range. The call-vs-3bet range is improperly shaped: GTO expects a **linear/merged** call range (pairs + suited broadways + high playability hands), not a pure pair-only range. The 4-bet range is entirely absent, removing SB's ability to re-polarize against BB's 3-bet — this means SB has no bluffing equity in the re-raise war.

BB's ranges show better GTO awareness: the 3-bet range is appropriately wide with mixed frequencies, and the 4-bet call range demonstrates correct value/bluff separation. BB's check-behind range at Node 1A includes every hand down to 32o at frequency 1.0 — technically correct for the checking range composition (BB checks weak/medium, raises premiums), but the sheer breadth (~155 hands all at 1.0) implies zero mixing between check and raise for non-premium hands.

## 5. Position Analysis

SB is OOP throughout the entire tree. OOP ranges should be tighter, more value-heavy, and less tolerant of speculative hands.

The SB limp range (24 hands at Node 1A) is appropriately medium-width for a limp strategy, but the composition is questionable — it includes suited connectors (T9s, 98s, 87s, 76s) which have reduced equity realization OOP. The SB raise range cannot be evaluated because the post-call file is empty.

The call-vs-3bet being pairs-only is inconsistent with OOP flatting theory — OOP should flat with strong linear hands (AQs, KQs, JJ, TT) that dominate or play well on most boards, not rely exclusively on set-mining. Small pairs (44–22) calling a 3-bet OOP is especially dubious — they lack playability without position and only hit a set ~12% of the time.

## 6. Blocker Analysis

No blocker-driven bluffs exist in any SB node. A5s–A2s appear in the SB limp range but are never used as 4-bet bluffs (the 4-bet file is empty). The SB ranges show zero awareness of card-removal effects for bluff selection.

| Blocker Hand | Expected Use | Actual Use | Assessment |
|-------------|-------------|-----------|-----------|
| A5s | 4-bet bluff at 0.5–0.75 | In limp range only | Misplaced |
| A4s–A2s | 4-bet bluff at 0.25–0.5 | In limp range only | Misplaced |
| KQo | Occasional 4-bet bluff | In limp-check range | Misplaced |
| AA/KK/QQ | 4-bet value at ~1.0 | Flatting 3-bet at 1.0 | Wrong node |

In GTO play, SB's 4-bet range should include A5s (blocks AA/AK, makes nut straight on 2-3-4) and A4s–A2s at declining frequencies as the primary blocker bluffs. KQo can serve as a double-blocker bluff in specific SB vs BB nodes. None of these patterns are present.

## 7. Mixed Strategy Review

**SB ranges — poor mixing:**
- Node 1A: All 24 hands at exactly 1.0 — no mixing. Hands like ATs, KJs, A9s should show mixed limp/raise frequencies (e.g., ATs 0.5 limp / 0.5 raise).
- Node 1B: 22 at 0.941 is the only mixed hand. AKs/AQs/KQs/AJs all pure 1.0.
- Node 2B: All pairs at 1.0 except 22:0.059. No frequency gradation — AA and 55 treated identically despite massively different EV.

**BB ranges — good mixing:**
- Node 2A (call vs raise): Offsuit broadways at 1.0, suited hands at 0.5, T3s at 0.15 — smooth frequency gradient.
- Node 2B (3-bet): Pairs at 1.0, suited hands at 0.5, trailing off with T3s:0.15. Realistic.
- Node 2C (call vs 4-bet): AA/KK/QQ/AKs at 0.58, JJ/TT/99 at 1.0, 77:0.166, suited at 0.5 — well-constructed mixing showing multiple indifference tiers.

## 8. Specific Hand-Class Notes

**Pocket Pairs:**

| Pair | Node 1A (limp-check) | Node 1B (limp-call) | Node 2B (call-3bet) | Expected |
|------|:---:|:---:|:---:|----------|
| AA | — | — | 1.0 | 4-bet value |
| KK | — | — | 1.0 | 4-bet value |
| QQ | — | — | 1.0 | 4-bet or mix |
| JJ | — | — | 1.0 | Call or mix 4-bet |
| TT | — | — | 1.0 | Call at ~1.0 |
| 99–55 | — | — | 1.0 | Call or fold |
| 44–33 | — | — | 1.0 | Fold vs 3-bet OOP |
| 22 | — | 0.941 | 0.059 | Fold vs 3-bet OOP |

AA/KK/QQ flatting a 3-bet at 1.0 is the single largest theoretical error in the folder. Small pairs (44–22) calling a 3-bet OOP is also questionable.

**Suited Aces:** A5s through A2s appear only in the SB limp-check range (Node 1A) at 1.0. These are premier blocker-bluff candidates that should appear in the 4-bet range. ATs is also in the limp range — a hand strong enough to raise from SB.

**Suited Broadways & Connectors:** KQs and AJs appear only in the limp-call node (1B) — strong enough to raise. KJs, KTs, QTs, JTs in the limp-check range are reasonable for a limp strategy but show zero mixing with the raise line. T9s, 98s, 87s, 76s in the limp range are speculative OOP — 87s and 76s are marginal limps from SB.

## 9. Recommended Adjustments

1. **[P0] Populate empty SB range files (Nodes 2A, 2C).** Node 2A (SB raises → BB calls) should contain SB's complete opening range. Node 2C (SB 4-bets → BB calls) should contain a polarized 4-bet range with value hands (AA, KK, QQ, AKs, AKo) plus blocker-based bluffs (A5s–A2s).
2. **[P0] Fix subset violations across all nodes.** Every downstream range must be a strict subset of its parent range. If a hand appears in a limp-call node, it must also exist in the original limp range.
3. **[P0] Preserve a limp-dominant root strategy.** Maintain approximately 80%+ of hands in the limp range, including many premiums and medium-strength hands, rather than shifting strong hands wholesale into the raise range.
4. **[P1] Rebuild the root raise range as a selective mixed strategy.** Use AKs, AQs, KQs, AJs, and A5s as primary raise candidates, with realistic mixed frequencies rather than pure actions.
5. **[P1] Keep premium pairs (AA–QQ) primarily in the limp range.** Allow some raising frequency, but do not remove these hands from the limp strategy.
6. **[P1] Retain suited connectors and playable suited hands (T9s–76s, 98s, 87s) in the limp range.** These hands provide board coverage and strong postflop playability in blind-vs-blind pots.
7. **[P1] Rebuild the call-vs-3bet range using a protected linear structure.** Include premiums as mixed calls, medium pairs, and strong suited broadways rather than a pairs-only range.
8. **[P1] Construct a mixed 4-bet strategy.** AA and KK should frequently 4-bet but still retain some calls; QQ and AKs should mix; A5s–A2s should serve as primary blocker bluffs.
9. **[P2] Fold only the weakest offsuit trash (e.g., 92o–32o) at the root.** Avoid over-folding medium-strength and suited hands that are solver-approved limps.

## 10. Final Score: 32/100

| Dimension | Score |
|-----------|-------|
| Theoretical soundness | 5/15 |
| Positional correctness | 7/15 |
| Blocker utilization | 3/15 |
| Bluff selection | 2/10 |
| Value construction | 5/15 |
| Frequency realism | 6/15 |
| Internal consistency | 4/15 |
| **Total** | **32/100** |

**Rating: Poorly Constructed (<60).** Fundamental structural errors including missing range files, subset violations, and misplaced premiums require a near-complete rebuild of the SB ranges. BB ranges are serviceable (estimated ~65–70 standalone) and can be largely retained.
