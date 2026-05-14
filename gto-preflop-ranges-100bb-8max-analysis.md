# GTO Preflop Ranges (100bb, 8-max)

## General note

At 100bb deep the optimal (GTO) ranges are fairly wide for early opens and extremely wide in the blinds. For example, solver-based charts show UTG opening ~17% of hands, UTG+1 ~19%, … Button ~50%, and Small Blind ~80%.

Importantly, at deep stacks 3-betting and calling become significant parts of the strategy — a 100bb stack “widens with more 3-bet/call possibilities” compared to a 15bb stack.

Below we compare the user’s ranges to GTO benchmarks and suggest adjustments.

---

## SB/BB (Blind) 3-Bet Raising Ranges

### BB 3-bet vs opens

The user’s BB 3-bet frequencies generally match GTO benchmarks quite well. For instance, against an UTG open the BB 3-bet is 3.54%, which aligns with solver charts (Fold ~90.2%, Call ~6.3%, 3-bet ~3.5%). vs UTG+1 it’s 4.10% (solver ~4.1%), vs LJ 5.04%, HJ 6.21%, BTN 6.24%.

One small gap: against a CO open the user has 7.85% (solver chart ~8.4%), suggesting the BB could add a few combos (e.g. 76s/T9s bluffs) when CO opens ultra-wide. Overall BB ranges are quite reasonable.

### SB 3-bet vs opens

The user’s SB ranges are noticeably tighter than GTO suggests. Solver charts (with antes) show SB 3-bet vs UTG around ~7–8%, vs UTG+1 ~7.9%, MP (LJ) ~6.7%, vs HJ ~4.4%, CO ~4.7%, BTN ~6.6%.

The user’s SB vs UTG is only 4.98%; vs UTG+1 4.52%; vs LJ 4.48%; vs BTN 3.93%. In other words, SB is 40–50% narrower than GTO in several spots. The SB’s ranges should be widened, especially as opener position gets earlier.

**Specific suggestions**

- Add some balanced bluffs/mixers to SB 3-bets. For example, include some suited connectors and one-gappers (e.g. 76s, 65s, 54s) and weak suited Aces (A5s–A2s) as mixed-frequency bluffs when 3-betting UTG/UTG+1. Incorporate hands like KTs or KQs at low weight. (Current SB 3-bets appear almost entirely value-heavy.)
- For SB vs BTN/CO/LJ, similarly add a few Ax/Kx suited bluffs and mid connectors.
- Conversely, the SB may fold slightly more to a limp: our analysis noted the user’s SB limp defense is very wide (9.70% limp raise% + 4-bet mix); if the BB calls SB limps 65% of the time, SB’s limp could be tighter.

### SB vs SB limp

The user had BB 3-bet vs SB limp at 7.99% (3.5bb limp), but solver indicates only ~4–5%. In deep games, limp-reraise should be very value-heavy. Trim the SB limping range: fold marginal Ax/Kx, continue with 6-9s or suited connectors instead of raising.

### Aggregate (blind 3-bets)

In summary, BB 3-bets are close to optimal (widen only slightly vs CO opens); SB 3-bets are too tight. Widen SB 3-bets notably vs UTG/UTG+1 and BTN opens, adding mixed-frequency bluffs.

---

## IP 3-Bet, OOP Calls, and OOP 4-Bets

### IP 3-bets (later player vs earlier RFI)

The user’s IP 3-bet frequencies (~4.5–5.3%) are in line with typical GTO. These ranges are mostly value-heavy (AA/KK/QQ/AK/AKs, with a few low-frequency bluffs). For example, a common GTO range might be: AA, KK, QQ, AKs/AKo, AQs as solids plus occasional bluffs (ATs, KQs, 99/88, etc).

If anything, the user might slightly tighten some IP 3-bets (e.g. remove AJo, KQo in UTG vs CO) to avoid over-bluffing. But overall these ~4–5% ranges look reasonable; only minor tweaks (hand-frequency weights) are needed, not large shifts in range size.

### OOP defense via call

The user’s OOP call frequencies rise from UTG (8.21%) up to CO (10.43%), mirroring GTO’s pattern: defend more as opener’s range widens. For instance, theory shows that when UTG opens, UTG OOP defending is around 27–33% of UTG’s range (21–34% of combos). In 8-max these translate to roughly 8–9% of all combos calling vs UTG. By CO opener, a BB/SB defender might call ~10–11% combos.

**Adjustment:** The calls seem in the right ballpark. If anything, the SB (out-of-pos from blinds) could mix in a few more calls vs very late opens: e.g. include some suited connectors or weaker aces by calling vs a wide BTN/CO open. But no drastic changes needed in call%.

### OOP 4-bets

4-bets from the original raiser should remain small and polarized. As a guide, when UTG is opened and IP 3-bets, a GTO UTG would 4-bet around ~12% of its range against a BTN 3-bet. That corresponds to only ~3–4% of all combos (since UTG’s open range is only ~10%).

The user’s OOP 4-bet of 3.24% (vs UTG open) to 5.82% (vs CO) is consistent with this pattern: UTG 4-bets very rarely, CO/Wide-range 4-bets a bit more.

The exact hands: UTG should only 4-bet the absolute top (AA/KK, sometimes QQ/AKs mixed); by CO open include some small PP (77–99) and suited A-x bluffs.

**Recommendation:** The user’s 4-bet ranges are plausibly close to GTO. Ensure that the UTG/UTG1 4-bets are pure or near-pure (AA/KK for UTG, maybe mix QQ/AK very rarely), and that CO/BTN 4-bets include a few bluffs like 66–88 or A5s/A4s. No large size change is needed.

---

## Specific Hand Adjustments

| Area | Action |
|------|--------|
| **Add to SB 3-bets** | Include more suited connectors and weak Aces. For example, mix in hands like A5s–A2s, KJs, QTs, 76s–65s in SB vs UTG/UTG1 opens. Versus BTN/CO opens, consider adding bluffs like KTs, QJs, 87s. These add balance and exploit BTN/CO’s wide ranges. |
| **Remove or flatten from SB 3-bets** | Pull back on purely linear hands. If SB is 3-betting some marginal offsuit like KQo or JTs 100% (value weight), consider folding them more or flatting instead, since they have good playability versus 4-bets. |
| **BB vs SB limp** | The user’s BB 3-bet vs SB limp (SB limp 1bb, then 3.5bb raise) is high (7.99% combos) while solver suggests ~4%. The BB should call more and 3-bet less. Keep AA/KK/AKs as 3-bet, but let through hands like AQs, JJ/TT as calls or flats. |
| **IP vs RFI** | For IP 3-bet ranges, ensure they are polarized. If current files include hands like ATs, KTs frequently 3-bet, consider lowering their frequency (mix or fold some). Conversely, you might add a few offsuit broadways as light 3-bets if missing. The bulk of IP 3-bets should remain QQ+/AK. |
| **OOP vs RFI calls** | If any “suspect” hand is currently flatting too much, verify it’s justifiable. E.g. SB might be flattening AJo vs LJ open – that’s fine. But folding equity hands (like low suited connectors) is okay. |

---

## Summary of Recommendations

1. **Widen SB 3-bet ranges:** Across UTG→BTN opens, add a few bluff combos to approach ~6–8% vs UTG and BTN (instead of ~4–5%). This mainly means mixing in suited connectors and A-x bluffs in addition to the pure value.
2. **Slightly widen BB 3-bet vs CO:** Go from 7.9%→~8.5% by adding a couple small connectors or suited Ax.
3. **Tighten vs SB limp:** Reduce BB 3-bets vs SB limp from ~8% down to ~4–5% (fold some medium hands, call more with hands like middle pairs or AQs).
4. **Align IP 3-bets:** Keep IP 3-bets around 4–5%. If any marginal hand (KQo, AJo) is 3-bet with high frequency, consider reducing it. Emphasize high cards and add occasional off-suit broadways as needed.
5. **Balance OOP calls/4-bets:** These are broadly on target. Continue to defend more as opener moves late. UTG/UTG+1 should stick to calling ~30% and 4-betting ~12–13% of their own opener range. CO/BTN openers should defend (~call) ~32–34% and 4-bet ~12–14% of range. The user’s 8–10% of combos call and ~3–6% 4-bet across spots is consistent with these figures.

### Concrete range updates

When updating the files, explicitly add combos like A2s–A5s, KTs, QTs, 98s (mixed weights) to SB 3-bets vs early opens; remove or lower KQo/AJo 3-bet weights if they are currently 100%. For BB vs CO, add 75s/64s as bluffs if missing. For SB limp, change some 3-bets to calls (e.g. fold KQs instead of 3-bet). For OOP calls, ensure mixed strategies (some medium pocket pairs 4-bet small, others call).

### Verification

If possible, run the adjusted ranges through a solver or verification tool to confirm frequencies. The goal is that BB vs UTG ~3.5%, BB vs CO ~8.5%, SB vs UTG ~6–7%, SB vs BTN ~6–7% for 3-bets, with appropriate combos. UTG call/4bet vs 3bets should be ~30%/12%, etc.

### Sources

These recommendations use modern GTO solver results as benchmarks. For example, preflop GTO charts (RangeConverter) show BB vs UTG 3-bet ~3.5% and SB vs UTG ~7.2%. Solver-guides also give UTG defense: e.g. UTG vs BTN 3-bet ≈33.6% call +12.4% 4-bet. These support the above strategy adjustments.

---

## Open questions / limitations

The exact optimal frequencies depend on precise stack and ante rules (cash vs tournament, pot odds, exact bet sizes). The user’s files may assume slightly different sizings (e.g. 2.1bb opens). Our guidance assumes standard 100bb play. After adjustments, test ranges in the actual solver/environment to fine-tune frequencies.
