---
name: range-evaluation
description: >-
  Evaluate poker preflop range files (.txt) for GTO correctness, positional
  logic, blocker usage, mixed strategies, and node-to-node consistency. Use
  when reviewing, auditing, or critiquing range folders such as
  8max_range_4bet, 8max_range_3bet, or 8max_range_open, or when the user
  asks to evaluate, score, or fix a preflop range.
disable-model-invocation: true
---

# Range Evaluation

Evaluate preflop ranges stored as `.txt` files in `data/ranges/` folders.
Assess strategic coherence, GTO awareness, positional correctness, blocker
utilization, mixed-frequency realism, and consistency across decision nodes.

Context: ~100bb tournament No-Limit Hold'em, 8-max.

## Range File Format

Each `.txt` file contains a single line of comma-separated `Hand:Frequency` pairs:

```
AA:1,KK:1,QQ:0.75,AKs:1,AKo:0.5,A5s:0.3,...
```

- Hand notation: `AA`, `AKs` (suited), `AKo` (offsuit), `99` (pair)
- Frequency: `0.0`–`1.0` (proportion of combos used)
- Absence means frequency `0`

## Folder Path Convention

Paths encode the action sequence:

```
data/ranges/{range_set}/{Position}/{sizing}/{Position}/{sizing}/.../{Action}/{Player}_range.txt
```

Example: `8max_range_4bet/BTN/2.1bb/BB/10.5bb/BTN/Call/BTN_range.txt`
reads as: BTN opens 2.1bb → BB 3-bets 10.5bb → BTN calls → BTN's range.

Positions: UTG, UTG1, LJ, HJ, CO, BTN, SB, BB.

## When to Use This Skill

- Evaluating a single range file for theoretical soundness
- Comparing related ranges across a decision tree (open → 3-bet → 4-bet)
- Auditing an entire range folder for consistency and leaks
- Checking IP vs OOP correctness
- Reviewing mixed-frequency strategies
- Identifying blocker-driven bluff selection issues

## Evaluation Workflow

### 1. Parse the Range

Read the `.txt` file(s). Classify each hand into:

| Class | Examples |
|-------|----------|
| Premium value | AA, KK, QQ, AKs, AKo |
| Strong value | JJ, TT, AQs, AQo |
| Marginal value | 99–77, AJs, KQs |
| Speculative | Small pairs, suited connectors |
| Blocker bluffs | A5s–A2s, KQo in some nodes |
| Dominated / weak | Random offsuit, gapped hands |

### 2. Determine the Node Context

From the folder path, establish:

- **Opener position** (EP/MP/LP/Blind)
- **Action type** (open, call, 3-bet, 4-bet, call-vs-raise)
- **IP or OOP** status of the player
- **Stack depth** implied by bet sizings

### 3. Apply Five Evaluation Lenses

1. **Position** — Is the range width appropriate for the seat?
2. **Action type** — Does the range match the aggression level?
3. **Hand classes** — Are value, bluff, and speculative hands balanced?
4. **Frequency structure** — Are borderline hands mixed rather than pure?
5. **Node consistency** — Is this range a logical subset of upstream ranges?

### 4. Check Specific Properties

- **Value density**: Premiums present at high frequency where expected
- **Blocker bluffs**: Bluffs chosen for card-removal reasons, not arbitrary weakness
- **Domination risk**: Hands prone to domination (KJo, QTo) not overused
- **Suitedness advantage**: Suited hands preferred over offsuit near indifference
- **Pair progression**: Pairs treated logically across action nodes
- **Frequency smoothness**: No abrupt cliffs between similar-strength hands
- **Subset consistency**: Downstream ranges compatible with upstream decisions

### 5. Generate the Report

Use the output format below.

## Output Format

```markdown
# Range Evaluation: {file or folder name}

## 1. Overall Assessment
{1–3 sentence summary of range quality and primary finding}

## 2. Strategic Strengths
- {Strength 1}
- {Strength 2}

## 3. Strategic Weaknesses
- {Weakness 1}
- {Weakness 2}

## 4. GTO Logic Review
{Analysis of value/bluff balance, polarization, linearity}

## 5. Position Analysis
{IP vs OOP correctness, positional width assessment}

## 6. Blocker Analysis
{Card-removal logic, bluff candidate selection}

## 7. Mixed Strategy Review
{Frequency realism for borderline hands}

## 8. Specific Hand-Class Notes
{Notable observations on pairs, suited Broadways, wheel aces, etc.}

## 9. Recommended Adjustments
1. {Concrete fix with hand and frequency}
2. {Concrete fix}

## 10. Final Score: {0–100}

| Dimension | Score |
|-----------|-------|
| Theoretical soundness | /15 |
| Positional correctness | /15 |
| Blocker utilization | /15 |
| Bluff selection | /10 |
| Value construction | /15 |
| Frequency realism | /15 |
| Internal consistency | /15 |
| **Total** | **/{100}** |
```

## Scoring Interpretation

| Range | Meaning |
|-------|---------|
| 90–100 | Solver-quality, excellent |
| 80–89 | Strong, strategically sound |
| 70–79 | Mostly correct, notable leaks |
| 60–69 | Significant theoretical issues |
| <60 | Poorly constructed |

## Key Evaluation Principles

- Prefer blocker-driven bluff combos over arbitrary weak hands
- Distinguish suited from offsuit — suitedness grants equity realization
- Consider positional equity realization (IP realizes more, OOP less)
- Expect mixed frequencies near EV indifference points
- Penalize arbitrary hand selection without strategic justification
- Reward coherent, subset-consistent range design
- IP ranges should be wider and more aggressive; OOP tighter and more linear
- 4-bet ranges should be polarized (value + blocker bluffs); flat-call ranges merged

## Folder Audit Mode

When auditing an entire folder (e.g., `8max_range_4bet/`):

1. List all positions and action nodes present
2. Evaluate each node's range individually
3. Check cross-node consistency (e.g., BTN open → BB 3-bet → BTN call must be a subset of BTN open)
4. Identify the largest leaks across the tree
5. Produce a summary report with per-node scores and an aggregate score

## Additional Resources

- For detailed GTO theory, blocker logic, and positional heuristics, see [REFERENCE.md](REFERENCE.md)
- For example prompts and sample evaluations, see [EXAMPLES.md](EXAMPLES.md)
