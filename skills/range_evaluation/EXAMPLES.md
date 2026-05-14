# Range Evaluation Examples

Prompts and expected evaluation patterns for using the `range-evaluation` skill.

---

## 1. Single File Evaluation

**Prompt:**
> Evaluate `data/ranges/8max_range_4bet/BTN/2.1bb/BB/10.5bb/BTN/Call/BTN_range.txt`.

**What to focus on:**
- Node context: BTN opened 2.1bb → BB 3-bet 10.5bb → BTN calls
- BTN is IP — expect a wide, playable call range
- Value density: Should include JJ, TT, AQs, KQs at high frequency
- Speculative hands: Suited connectors and small pairs for set-mining/draw equity
- Missing premiums: AA, KK, QQ, AKs should be absent (those 4-bet)
- Mixed strategies: AQo, KQo, 99 should show mixing if present
- Domination risk: Hands like KJo, QTo should be rare or absent
- Produce the full 10-section report with a score

---

## 2. Folder Audit

**Prompt:**
> Audit the entire `data/ranges/8max_range_4bet/` folder. Identify the largest
> theoretical leaks and score each position.

**What to focus on:**
- List all positions and action nodes in the folder
- For each position, check opening consistency, 3-bet/4-bet polarization, and call construction
- Cross-node subset consistency: e.g., BTN's call-vs-3-bet range must be a subset of BTN's open range
- Look for missing premiums at any node (AA absent from a 4-bet range)
- Look for contradictory hand treatment (hand in child but not parent)
- Identify the 3–5 largest leaks across the entire tree
- Produce per-position scores and an aggregate score

---

## 3. Compare Related Ranges

**Prompt:**
> Compare BTN open, BTN 3-bet-call, and BTN facing-4-bet ranges against UTG1.

**What to focus on:**
- BTN open should be widest (~40–50% of hands)
- BTN's call-vs-3-bet-from-UTG1 should be much tighter (strong EP 3-bet)
- BTN's 4-bet vs UTG1 should be very polarized (AA, KK, AKs + select blocker bluffs)
- Each downstream range must be a logical subset of the upstream range
- Frequency progression: hands should not appear at *higher* frequency downstream than upstream
- Positional logic: BTN is IP in all these nodes — ranges should reflect that advantage

---

## 4. Blocker Review

**Prompt:**
> Review the bluff candidates in `data/ranges/8max_range_4bet/CO/2.1bb/BTN/7.5bb/CO/19.0bb/BTN/Call/BTN_range.txt`
> and explain whether they are blocker-driven.

**What to focus on:**
- Identify all hands that are not clear value (below ~AQs in strength)
- Check if those hands block villain's strong continues (AA, KK, AK)
- A5s–A2s: Should be present as blocker bluffs — block AA, AK
- KQo: Blocks KK, AK, QQ — acceptable node-specific bluff
- Random weak hands (T6o, 83s): Should be absent — no blocker justification
- Report: For each bluff candidate, explain the blocker logic or flag its absence

---

## 5. Suited Broadway Review

**Prompt:**
> Evaluate KQs, QJs, JTs, and ATs across the BTN vs BB 3-bet node.

**What to focus on:**
- KQs: Strong hand — should be present at high frequency in both call and 3-bet ranges
- QJs: Playable hand — expect mixed between call and 3-bet, rarely folded
- JTs: Good playability and draw potential — should appear in call range
- ATs: Strong suited ace — expect high-frequency open, mixed call/3-bet
- Check if suited versions are treated differently from offsuit (they should be)
- Verify frequencies are reasonable (not all 0.0 or all 1.0 for borderline hands)

---

## 6. Mixed Strategy Detection

**Prompt:**
> Identify hands that should likely be mixed but are played pure in
> `data/ranges/8max_range_4bet/HJ/2.1bb/BTN/7.5bb/HJ/Call/HJ_range.txt`.

**What to focus on:**
- Common mixed hands: A5s, KTs, QJs, 99–JJ, AQo, KQo
- If any of these appear at exactly 1.0 or 0.0, flag as potentially unrealistic
- Check for smooth frequency transitions between adjacent-strength hands
- Abrupt jumps (e.g., AJs:1.0 then ATs:0.0) indicate poor manual construction
- Expected output: List of hands with suspicious pure frequencies and suggested mixed ranges

---

## 7. IP vs OOP Comparison

**Prompt:**
> Compare the BTN (IP) and BB (OOP) ranges at node
> `data/ranges/8max_range_4bet/BTN/2.1bb/BB/10.5bb/BTN/Call/`.

**What to focus on:**
- BTN_range.txt is the IP player — expect a wider, more speculative range
- BB_range.txt is the OOP player — expect a tighter, more value-heavy range
- BTN should have more suited connectors, small pairs, suited gappers
- BB should have fewer speculative hands, stronger average hand strength
- If BB is wider than BTN, flag as a leak
- If BTN lacks speculative hands, flag as overly tight for IP

---

## 8. Value/Bluff Balance Check

**Prompt:**
> Check whether the 4-bet range at
> `data/ranges/8max_range_4bet/CO/2.1bb/SB/10.5bb/CO/23.0bb/SB/Call/`
> is properly balanced.

**What to focus on:**
- 4-bet ranges should be polarized: strong value + blocker bluffs
- Value should include: AA, KK, QQ (at high freq), AKs, AKo
- Bluffs should include: A5s–A2s (blocker-driven), possibly KQo
- Middle-strength hands (AQs, JJ, TT) should mostly be in the call range, not 4-bet
- Estimate value:bluff ratio (typically ~60:40 to 70:30 for 4-bet ranges)
- If all hands are value with no bluffs, flag as unbalanced
- If bluffs outnumber value, flag as over-bluffed

---

## 9. Manual Range Correction

**Prompt:**
> Find the biggest theoretical mistakes in `data/ranges/8max_range_4bet/LJ/`
> and suggest concrete fixes.

**What to focus on:**
- Start with the LJ open range and work downstream through each node
- For each mistake found, provide:
  - The hand and its current frequency
  - Why it is wrong (theoretical justification)
  - A suggested corrected frequency
- Prioritize fixes by impact (fixing AA missing from 4-bet > fixing A6s frequency)
- Example fix format:
  ```
  LJ 4-bet vs BTN: A5s currently at 0.0 → suggest 0.5–0.75
  Reason: A5s blocks AA/AK and is the strongest blocker bluff candidate.
  ```

---

## 10. Reusable Prompt Template

Use this template for any range evaluation:

> Evaluate `[range file or folder path]` using the range-evaluation skill.
> Focus on blocker effects, suited broadways, IP vs OOP correctness, mixed
> strategies, and node-to-node consistency. Identify the largest leaks and
> provide concrete corrections with a final score.

---

## Standard Output Sections

Every evaluation should include:

1. Overall Assessment
2. Strategic Strengths
3. Strategic Weaknesses
4. GTO Logic Review
5. Position Analysis
6. Blocker Analysis
7. Mixed Strategy Review
8. Specific Hand-Class Notes
9. Recommended Adjustments
10. Final Score (0–100 with per-dimension breakdown)

---

## Sample Evaluation Fragment

Below is a condensed example of what an evaluation might look like for a BTN
call-vs-3-bet range:

```markdown
# Range Evaluation: BTN/2.1bb/BB/10.5bb/BTN/Call/BTN_range.txt

## 1. Overall Assessment
This BTN call-vs-3-bet range is well-constructed. It correctly removes
premiums (AA, KK, QQ) into the 4-bet range and retains a wide, playable
calling range benefiting from position.

## 2. Strategic Strengths
- Premiums absent (correctly 4-bet)
- Wide suited broadway inclusion (KQs, QJs, JTs all present)
- All pairs 44–99 included for set-mining
- Suited aces present for playability

## 3. Strategic Weaknesses
- QTo at 0.5 may be too aggressive — dominated by QJs, AQo
- K9o at 0.422 is unusual — offsuit hands with marginal playability

## 4. GTO Logic Review
Range is correctly merged/linear rather than polarized. Value region
(JJ, TT, AQs, KQs) transitions smoothly into speculative hands.

## 5. Position Analysis
BTN is IP — range width (~120 combos) is appropriate. Speculative hands
are justified by positional equity realization.

## 6. Blocker Analysis
Not directly applicable for a calling range, but presence of A-x suited
hands provides incidental blocking of villain's premiums.

## 7. Mixed Strategy Review
Most hands at 1.0 (pure include) — acceptable for clear calls. A few hands
at 0.5 (QTo, K9o) reflect borderline inclusion. Would expect A9s, K8s also
mixed rather than pure 1.0.

## 8. Specific Hand-Class Notes
- 64s:0 — correctly excluded (too speculative even IP)
- A6s:0.991 — nearly pure, reasonable for this spot

## 9. Recommended Adjustments
1. Reduce K9o from 0.422 → 0.0 (offsuit, dominated, low playability)
2. Reduce QTo from 0.5 → 0.25 (dominated by stronger queens)
3. Add mixing to A8s–A7s (currently pure 1.0, should be ~0.7–0.8)

## 10. Final Score: 82/100

| Dimension | Score |
|-----------|-------|
| Theoretical soundness | 13/15 |
| Positional correctness | 14/15 |
| Blocker utilization | 11/15 |
| Bluff selection | 8/10 |
| Value construction | 13/15 |
| Frequency realism | 11/15 |
| Internal consistency | 12/15 |
| **Total** | **82/100** |
```
