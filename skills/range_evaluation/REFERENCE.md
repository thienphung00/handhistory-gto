# Range Evaluation Reference

Detailed GTO theory and heuristics for evaluating preflop ranges in ~100bb
8-max tournament No-Limit Hold'em.

---

## Blocker Theory

Blockers reduce the probability that an opponent holds specific strong hands.
This makes certain combos more profitable as bluffs or light continues.

### Why Blockers Matter

- Holding an Ace blocks AA, AK — villain's strongest continues
- Holding a King blocks KK, AK — reduces top of villain's range
- Blocking opponent's value hands increases fold equity for bluffs
- Blocking opponent's bluffs decreases fold equity (bad for bluffing)

### Preferred Blocker Bluffs

| Hand | Blocks | Why It Works |
|------|--------|--------------|
| A5s–A2s | AA, AK | Ace blocker + suited + wheel straight potential |
| A5s | AA, AK, 55 | Best wheel ace — makes the nut straight on 2-3-4 |
| KJs | KK, AK (via K) | King blocker + broadway playability |
| KQo | KK, AK, QQ | Double blocker but low playability — node-specific |
| QJs | QQ, JJ | Blocks medium premiums, good playability |

### Blocker Anti-Patterns

- Using random weak hands (T6o, 83s) as bluffs — no relevant blockers
- Ignoring that A-x suited blocks opponent's A-x bluffs too
- Over-weighting blockers when range is already narrow

### Card Removal Arithmetic

Each specific combo (e.g., AhKh) removes:
- 3 combos of AA (from 6 → 3)
- 3 combos of KK (from 6 → 3)
- 8 combos of AKo (from 12 → 8, if both cards blocked: different calc)
- 3 combos of AKs (from 4 → 3)

Use this to assess whether bluff candidates meaningfully shift villain's
continue range.

---

## Polarized vs Linear Ranges

### Polarized Construction

Contains strong value and blocker-heavy bluffs, with a gap in between.

**When to use:**
- Aggressor facing a call decision (e.g., 4-bet range)
- Late-position vs early-position re-raises
- Large sizing spots

**Structure:**
```
Value:  AA, KK, QQ, AKs, AKo (high frequency)
Gap:    JJ, TT, AQs (often call/mix instead of 4-bet)
Bluffs: A5s, A4s, A3s (low frequency, blocker-driven)
```

### Linear Construction

Contains a continuous range of strong-to-medium hands, no gap.

**When to use:**
- IP caller facing a raise (cold-call range)
- Early position opens
- Spots where postflop play rewards hand strength directly

**Structure:**
```
Strong: AA, KK, QQ, AKs, AKo
Medium: JJ, TT, AQs, AQo, KQs
Lower:  99, AJs, KJs, QJs (trailing off)
```

### Matching Strategy to Node

| Node | Typical Shape |
|------|---------------|
| Open raise (EP) | Linear, tight |
| Open raise (LP) | Wider linear |
| 3-bet (IP) | Mixed: some linear, some polarized |
| 3-bet (OOP, e.g., BB vs BTN) | Polarized: value + bluffs, call the middle |
| 4-bet | Strongly polarized |
| Call vs 3-bet (IP) | Linear / merged |
| Call vs 3-bet (OOP) | Tight linear |

---

## IP vs OOP Incentives

### In Position (IP)

IP players realize equity more efficiently because they act last on every
postflop street.

**IP ranges should be:**
- Wider at every action node
- More willing to call and see flops
- More tolerant of speculative hands (suited connectors, small pairs)
- More aggressive with 3-bets (wider bluff region)
- More mix-heavy at borderlines

### Out of Position (OOP)

OOP players realize equity poorly — they face information disadvantage
postflop.

**OOP ranges should be:**
- Tighter at every action node
- More linear / value-heavy
- Less tolerant of dominated hands
- More selective with speculative hands
- Faster to fold medium-strength hands pre-flop

### Position Comparison Table

| Property | IP | OOP |
|----------|-----|------|
| Range width | Wider | Narrower |
| Aggression | Higher | Lower |
| Speculative hands | More included | Fewer included |
| Dominated hands | Some tolerance | Avoid |
| Mixed strategies | More frequent | Less frequent |
| Call range | Wider | Narrower |

---

## 8-Max Opening Frequencies

Approximate opening range sizes for 100bb 8-max tournaments.

| Position | Approx % of Hands | Key Characteristics |
|----------|--------------------|---------------------|
| UTG | 12–15% | Very tight, premium-heavy |
| UTG1 | 13–16% | Slightly wider than UTG |
| LJ | 16–19% | Adds suited broadways, more pairs |
| HJ | 19–23% | Adds suited connectors, wider broadway |
| CO | 25–30% | Significantly wider, suited gappers appear |
| BTN | 40–50% | Widest open, steals aggressively |
| SB | 35–50% | Wide but OOP — trades width for fold equity |
| BB | N/A (defends) | Defends wide IP vs SB, tight vs EP |

### Key Opening Heuristics

- EP opens: Mostly top pairs (TT+), strong aces (ATs+, AJo+), and premium suited broadways
- MP opens: Add 99–77, more suited broadways and connectors (KTs, QJs, JTs)
- LP opens: Add 66–22, suited aces (A9s–A2s), suited connectors (98s–54s), wider offsuit broadways
- BTN: Nearly all suited hands, most broadway combos, all pairs
- SB: Similar width to BTN but with a raise-or-fold strategy (rarely limp)

---

## 3-Bet Heuristics

### 3-Bet Size and Construction

3-bet ranges vary by position matchup:

| Matchup | 3-Bet Shape | Typical Hands |
|---------|-------------|---------------|
| BTN vs EP open | Tight, value-heavy | QQ+, AKs, AKo, some A5s |
| CO/BTN vs MP open | Wider value + bluffs | JJ+, AQs+, A5s–A3s |
| SB vs LP open | Polarized | AA–QQ, AKs, A5s–A2s (bluffs), suited broadways mixed |
| BB vs BTN/SB open | Polarized + wide | Value top, bluffs with blockers, defend/call the middle |
| BB vs EP open | Tight linear | QQ+, AKs, maybe AKo |

### 3-Bet Frequency Heuristics

- vs EP open: 3-bet ~3–6% (narrow, value-heavy)
- vs MP open: 3-bet ~5–9%
- vs CO open: 3-bet ~7–12%
- vs BTN open: 3-bet ~10–16%
- vs SB open (from BB): 3-bet ~14–20%

---

## 4-Bet Heuristics

4-bet ranges are typically polarized:

### Value Region
- AA, KK always
- QQ usually at high frequency
- AKs usually at high frequency
- AKo at moderate-to-high frequency (node-dependent)
- JJ sometimes mixed

### Bluff Region
- A5s (best blocker bluff — blocks AA/AK, makes nut straight)
- A4s, A3s, A2s at varying frequencies
- Suited broadways (KQs, QJs) occasionally mixed in
- KQo as a blocker bluff in specific nodes

### 4-Bet Sizing Context

Typical 4-bet is ~2.2–2.5x the 3-bet size. At 100bb effective:
- Open 2.1bb → 3-bet ~7.5–10.5bb → 4-bet ~19–23bb
- This sizing commits a significant portion of the stack

### Call vs 4-Bet Range

When facing a 4-bet, the original 3-bettor's continuing range:
- Call: JJ, TT, AQs, KQs, hands with good playability
- 5-bet jam: AA, KK (sometimes QQ, AKs)
- Fold: Bluff portion of the 3-bet range

---

## Mixed Strategy Principles

### Why Mixing Occurs

At equilibrium, hands near EV indifference between actions are played at
mixed frequencies. Pure strategies for these hands deviate from GTO.

### Commonly Mixed Hands

| Hand | Typical Mix Spots |
|------|-------------------|
| A5s | Open vs fold (EP), 3-bet vs call, 4-bet vs fold |
| KTs | Open vs fold (EP), call vs 3-bet |
| QJs | Call vs 3-bet, 3-bet vs call vs fold |
| 99–JJ | Call vs 3-bet, 3-bet vs call |
| AQo | 3-bet vs call vs fold (position-dependent) |
| KQo | 3-bet vs fold, call vs fold |
| 77–88 | Call vs fold in 3-bet pots |

### Frequency Realism Checks

- Frequencies should cluster around natural breakpoints (0.25, 0.33, 0.5, 0.67, 0.75)
- Adjacent-strength hands should have similar frequencies
- No hand should jump from 0.0 to 1.0 without a clear strategic reason
- A "smooth" frequency curve is a sign of well-constructed ranges

### Warning Signs

- All hands at 1.0 or 0.0 (unrealistic purity)
- Random spikes (e.g., J7s at 0.8 but J8s at 0.0)
- Similar hands treated inconsistently (e.g., A4s:1.0 but A5s:0.0)
- No mixing in a range that should contain many indifference points

---

## Common Mistakes in Manual Range Construction

### 1. Ignoring Blockers

Choosing bluffs by "feel" rather than card removal. Using T7o as a 4-bet
bluff when A5s is available and blocks AA/AK.

### 2. Overusing Weak Offsuit Hands

Including hands like K9o, Q8o, J7o in spots where only suited versions
are justified by equity realization.

### 3. Treating All Suited Hands Equally

Not all suited hands are equal. A5s (blocker + wheel draw) is far stronger
than A9s (no blocker advantage, marginal draw) in bluff spots.

### 4. Ignoring Position

Using the same range width IP and OOP. OOP ranges must be tighter because
of reduced equity realization.

### 5. Using Pure Strategies Everywhere

Solver outputs contain extensive mixing. Manually setting every hand to 1.0
or 0.0 misrepresents equilibrium strategies.

### 6. Breaking Subset Logic

A call-vs-3-bet range containing hands absent from the original open range
is impossible in the actual game tree.

### 7. Inconsistent Pair Treatment

Opening 77 at 1.0 but 88 at 0.0, or 3-betting TT but not JJ, without
a clear strategic reason.

### 8. Missing Premiums

Omitting AA or KK from a 4-bet range, or AKs from a 3-bet value range.

### 9. Frequency Cliffs

Jumping from a dense region of 1.0-frequency hands to nothing, with no
transitional mixed frequencies.

### 10. Wrong Range Shape for the Node

Using a linear range where the node calls for polarization (e.g., OOP
3-bet from BB vs BTN should be polarized, not linear).

---

## Detailed Hand-Class Reference

### Pocket Pairs

| Pair | Typical Treatment |
|------|-------------------|
| AA | Always in value region (open, 3-bet, 4-bet, 5-bet) |
| KK | Always in value region |
| QQ | Value in most spots, sometimes mixed at 4-bet |
| JJ | Often mixed: call vs 3-bet, sometimes 3-bet, rarely pure 4-bet |
| TT | Usually call vs 3-bet, open always from MP+ |
| 99 | Open from MP+, call vs 3-bet IP, fold vs 4-bet |
| 88–66 | Open from HJ+, set-mine IP, fold in re-raise wars |
| 55–22 | Open from CO+, set-mine only with deep stacks and position |

### Suited Aces

| Hand | Typical Treatment |
|------|-------------------|
| AKs | Premium value at every node |
| AQs | Strong value, sometimes mixed at 3-bet/call |
| AJs | Value open, mixed 3-bet/call |
| ATs | Value open, mixed 3-bet/call IP |
| A9s–A6s | Speculative open (LP), sometimes call vs 3-bet IP |
| A5s | Premier blocker bluff: 3-bet, 4-bet candidate |
| A4s–A2s | Blocker bluffs at decreasing frequency |

### Suited Broadways

| Hand | Typical Treatment |
|------|-------------------|
| KQs | Strong value open, mixed 3-bet/call, sometimes 4-bet bluff |
| KJs | Value open from MP+, mixed call/3-bet, occasional blocker bluff |
| KTs | Open from HJ+, mixed 3-bet/call IP |
| QJs | Open from MP+, mixed 3-bet/call, good playability |
| QTs | Open from HJ+, call vs 3-bet IP |
| JTs | Open from HJ+, call vs 3-bet IP, good playability |

### Suited Connectors

| Hand | Typical Treatment |
|------|-------------------|
| T9s | Open from HJ+, call vs 3-bet IP |
| 98s | Open from CO+, speculative call IP |
| 87s | Open from CO+, speculative call IP |
| 76s | Open from BTN/SB, marginal call |
| 65s | Open from BTN, rarely in 3-bet pots |

### Offsuit Broadways

| Hand | Typical Treatment |
|------|-------------------|
| AKo | Premium value at every node |
| AQo | Open always, mixed 3-bet/call |
| AJo | Open from MP+, usually call vs 3-bet IP, fold OOP |
| ATo | Open from CO+, marginal call vs 3-bet |
| KQo | Open from MP+, mixed 3-bet bluff / call / fold |
| KJo | Open from CO+, usually fold vs 3-bet |
| QJo | Open from CO+, fold vs 3-bet |

---

## Evaluation Checklist (Detailed)

Use this checklist when evaluating any range:

### Structural Checks
- [ ] All hands use valid notation (e.g., AKs not AKsuited)
- [ ] Frequencies are between 0.0 and 1.0
- [ ] No duplicate hand entries

### Value Checks
- [ ] Premium pairs present at appropriate frequency
- [ ] AKs/AKo present in all value-raising nodes
- [ ] Value region density matches the node's aggression level

### Bluff Checks
- [ ] Bluffs chosen for blocker properties
- [ ] No random weak hands without justification
- [ ] Bluff-to-value ratio is reasonable for the node

### Position Checks
- [ ] IP ranges wider than OOP equivalents
- [ ] EP ranges tighter than LP ranges
- [ ] Blind vs blind ranges reflect correct dynamics

### Frequency Checks
- [ ] Borderline hands use mixed frequencies
- [ ] No abrupt frequency jumps between similar hands
- [ ] Frequency distribution looks smooth

### Consistency Checks
- [ ] Range is a subset of the upstream range (or deviation is justified)
- [ ] No impossible hands (hands not in the parent open range)
- [ ] Cross-node treatment of hands is coherent

---

## Scoring Rubric (Detailed)

| Dimension | Points | What to Assess |
|-----------|--------|----------------|
| Theoretical soundness | /15 | Does the range shape match GTO expectations for this node? |
| Positional correctness | /15 | Is width/aggression appropriate for position and IP/OOP? |
| Blocker utilization | /15 | Are bluffs chosen for card-removal rather than arbitrary weakness? |
| Bluff selection | /10 | Quality of bluff candidates, domination avoidance |
| Value construction | /15 | Premium density, correct value thresholds |
| Frequency realism | /15 | Mixed strategies present, smooth transitions |
| Internal consistency | /15 | Subset logic, no contradictions with parent/child nodes |
| **Total** | **/100** | |

### Scoring Interpretation

| Score | Label | Description |
|-------|-------|-------------|
| 90–100 | Excellent | Solver-quality, minimal deviations |
| 80–89 | Strong | Strategically sound, minor imprecisions |
| 70–79 | Mostly correct | Right general shape, notable leaks |
| 60–69 | Weak | Significant theoretical issues requiring correction |
| <60 | Poor | Fundamental construction errors, needs rebuilding |
