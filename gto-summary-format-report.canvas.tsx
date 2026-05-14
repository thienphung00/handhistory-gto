import {
  BarChart,
  Callout,
  Card,
  CardBody,
  CardHeader,
  Code,
  Divider,
  Grid,
  H1,
  H2,
  H3,
  Pill,
  Row,
  Stack,
  Stat,
  Table,
  Text,
} from "cursor/canvas";

const TOURNAMENT = "GG20260508-1130_Bounty_Hunters_2.50_7Max";
const DIRECTORY = `data/handhistory_solved/${TOURNAMENT}/gto_summary/`;

const TOP_LEVEL_KEYS: Array<[string, string, string]> = [
  ["hand_id", "string", "TM-prefixed hand identifier; mirrors filename."],
  ["canonical", "object", "Stable bucket identity (spot, role, stack, texture)."],
  ["solve", "object", "Solver run identity: tree_id, cache_hit, cache_key."],
  ["assumptions", "object", "Solver knobs (iterations, threads, bet sizes)."],
  ["spot", "object", "Concrete board, pot, stacks, seat assignments."],
  ["hero_hand", "string", "Hero hole cards, e.g. Kc9d. 4 chars."],
  ["flop_line", "string | null", "Action history on flop in compact form."],
  ["turn_line", "string | null", "Action history on turn (null if not reached)."],
  ["river_line", "string | null", "Action history on river (null if not reached)."],
  ["recommendation", "object<string, number>", "Action → mix probability, sums ~1."],
  ["recommendation_hero_row_fallback", "string | null", "e.g. 'population_mean' when hero combo missing."],
  ["recommendation_uniform_action_fallback", "boolean", "True when uniform mix substituted."],
];

const CANONICAL_KEYS: Array<[string, string, string]> = [
  ["hand_id", "string", "Duplicate of root key (redundant)."],
  ["spot_type", "enum", "SRP, 3BP, 4BP, LIMP."],
  ["pf-aggressor", "string | null", "Position label of preflop aggressor. Note: dash-cased."],
  ["hero_ip", "boolean", "Hero is in-position on flop."],
  ["players", "int", "Always 2 in this dataset (heads-up postflop)."],
  ["pos_abstract", "string", "Coarse positional bucket (OOP_BLINDS__IP_BTN, …)."],
  ["flop_role", "enum", "OOP_AGGRESSOR / OOP_CALLER / IP_AGGRESSOR / IP_CALLER / UNKNOWN."],
  ["stack_bb_bucket", "string", "Effective stack bucket (0_20bb, 20_35bb, …)."],
  ["board_texture", "enum", "RAINBOW_DRY, TWO_TONE, MONOTONE, BROADWAY_WET, …"],
  ["canonical_spot_id", "string", "Composite human-readable bucket id."],
  ["solve_cache_key", "string", "Composite key used to look up tree solve."],
];

const SOLVE_KEYS: Array<[string, string, string]> = [
  ["tree_id", "string", "heads_up__flop_primary_{33,50,75}pct."],
  ["cache_hit", "boolean", "Always true here — every spot reused a prior solve."],
  ["cache_key", "string (hex64)", "SHA-256 of tree+ranges+board (presumed)."],
];

const ASSUMPTIONS_KEYS: Array<[string, string, string]> = [
  ["node", "enum", "flop_root, flop_traversal, turn_traversal, river_root, river_traversal."],
  ["line_used", "boolean", "True if a real action line walked the tree."],
  ["range_policy", "string", "static_8max_preflop (constant)."],
  ["iterations", "int", "Always 200."],
  ["accuracy", "float", "Always 0.5."],
  ["threads", "int", "Always 8."],
  ["isomorphism", "0|1", "Always 1."],
  ["flop_bet_pct", "int", "Chosen flop bet size (33/50/75)."],
  ["turn_bet_pct", "int", "Always 75."],
  ["river_bet_pct", "int", "Always 75."],
  ["flop_bet_pcts_configured", "int[]", "Always [33, 75]."],
  ["turn_bet_pcts_configured", "int[]", "Always [75]."],
  ["river_bet_pcts_configured", "int[]", "Always [75, 125]."],
];

const SPOT_KEYS: Array<[string, string, string]> = [
  ["board", "string", "5–10 chars: 3, 4, or 5 cards concatenated."],
  ["board_solver", "string", "Same cards, comma-separated for TexasSolver."],
  ["pot_bb", "float", "Pot at solve node, 3.0–69.0bb in this set."],
  ["eff_stack_bb", "float", "Effective stacks; 1.0–100.0 here (note: 1.0 looks like a jam edge case)."],
  ["pos", "string", "Concrete matchup, e.g. BTNvsBB."],
  ["hero_seat", "string", "BB / SB / BTN / CO / HJ / LJ / UTG."],
  ["villain_seat", "string", "Same vocabulary."],
  ["hero_ip", "boolean", "Mirrors canonical.hero_ip."],
  ["ip_seat", "string", ""],
  ["oop_seat", "string", ""],
];

const SAMPLE_JSON = `{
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
  "assumptions": { "node": "river_root", "iterations": 200, "threads": 8, … },
  "spot": { "board": "6hQd3s4d2s", "pot_bb": 15.0, "eff_stack_bb": 20.0, … },
  "hero_hand": "Kc9d",
  "flop_line": null,
  "turn_line": null,
  "river_line": null,
  "recommendation": { "check": 0.333, "bet_33": 0.667 },
  "recommendation_hero_row_fallback": null,
  "recommendation_uniform_action_fallback": false
}`;

export default function GtoSummaryFormatReport() {
  return (
    <Stack gap={24}>
      <Stack gap={8}>
        <H1>GTO Summary Files — Format & Architecture Report</H1>
        <Text tone="secondary">
          Audit of <Code>{DIRECTORY}</Code> (one-tournament sample). 20 per-hand JSON
          summaries produced by the solver adapter from parsed GG hand histories.
        </Text>
      </Stack>

      <Grid columns={5} gap={12}>
        <Stat value="20" label="Hand summaries" />
        <Stat value="33 KB" label="Total on-disk" />
        <Stat value="1.65 KB" label="Avg file size" />
        <Stat value="19 / 20" label="Unique canonical spots" />
        <Stat value="20 / 20" label="Cache hits" tone="success" />
      </Grid>

      <Divider />

      <Stack gap={12}>
        <H2>1. Layout & file naming</H2>
        <Text>
          Each tournament directory contains a <Code>gto_summary/</Code> folder, and
          inside it one JSON per hand, named <Code>{`<hand_id>.json`}</Code>
          {` `}(e.g. <Code>TM5923618704.json</Code>). Filenames mirror
          <Code> hand_id</Code> exactly, so files are content-addressed by the hand
          they describe — no collisions possible within a tournament.
        </Text>
        <Callout tone="warning" title="Layout is inconsistent across the dataset">
          <Text>
            Sibling tournaments under <Code>data/handhistory_solved/</Code> are
            stored as flat <Code>{`<tournament>.summary.json`}</Code> files (a single
            JSON containing one hand, not the whole tournament). Only{` `}
            <Code>{TOURNAMENT}</Code> uses the folder-per-tournament,
            file-per-hand layout. Two output shapes coexist with no schema version,
            forcing every consumer to branch on directory presence.
          </Text>
        </Callout>
      </Stack>

      <Stack gap={12}>
        <H2>2. Top-level schema</H2>
        <Text>
          All 20 files share an identical top-level key set (no shape drift inside
          this directory). Twelve keys, three of them nullable (
          <Code>flop_line</Code>, <Code>turn_line</Code>, <Code>river_line</Code>,
          <Code> recommendation_hero_row_fallback</Code>).
        </Text>
        <Table
          headers={["Key", "Type", "Notes"]}
          rows={TOP_LEVEL_KEYS}
          columnAlign={["left", "left", "left"]}
        />
      </Stack>

      <Grid columns={2} gap={16}>
        <Card>
          <CardHeader>canonical (bucket identity)</CardHeader>
          <CardBody style={{ padding: 0 }}>
            <Table headers={["Key", "Type", "Notes"]} rows={CANONICAL_KEYS} framed={false} />
          </CardBody>
        </Card>
        <Card>
          <CardHeader>solve (run identity)</CardHeader>
          <CardBody style={{ padding: 0 }}>
            <Table headers={["Key", "Type", "Notes"]} rows={SOLVE_KEYS} framed={false} />
          </CardBody>
        </Card>
        <Card>
          <CardHeader>assumptions (solver knobs)</CardHeader>
          <CardBody style={{ padding: 0 }}>
            <Table headers={["Key", "Type", "Notes"]} rows={ASSUMPTIONS_KEYS} framed={false} />
          </CardBody>
        </Card>
        <Card>
          <CardHeader>spot (concrete instance)</CardHeader>
          <CardBody style={{ padding: 0 }}>
            <Table headers={["Key", "Type", "Notes"]} rows={SPOT_KEYS} framed={false} />
          </CardBody>
        </Card>
      </Grid>

      <Card>
        <CardHeader>Representative file: TM5923618704.json (1641 B)</CardHeader>
        <CardBody>
          <pre style={{ margin: 0, fontFamily: "ui-monospace, monospace", fontSize: 12, whiteSpace: "pre-wrap" }}>
            {SAMPLE_JSON}
          </pre>
        </CardBody>
      </Card>

      <Divider />

      <H2>3. Content distributions across the 20 hands</H2>
      <Grid columns={2} gap={16}>
        <Stack gap={8}>
          <H3>Spot type</H3>
          <BarChart
            categories={["SRP", "3BP", "LIMP", "4BP"]}
            series={[{ name: "Hands", data: [11, 5, 3, 1] }]}
            height={180}
          />
        </Stack>
        <Stack gap={8}>
          <H3>Solver node entered</H3>
          <BarChart
            categories={["river_traversal", "river_root", "turn_traversal", "flop_traversal"]}
            series={[{ name: "Hands", data: [10, 6, 3, 1] }]}
            height={180}
            horizontal
          />
        </Stack>
        <Stack gap={8}>
          <H3>Board texture</H3>
          <BarChart
            categories={[
              "BROADWAY_WET",
              "RAINBOW_DRY",
              "TWO_TONE",
              "LOW_CONNECTED",
              "MONOTONE",
              "A_HIGH_DRY",
              "LOW_PAIRED_TWOTONE",
            ]}
            series={[{ name: "Hands", data: [5, 4, 3, 3, 2, 2, 1] }]}
            height={220}
            horizontal
          />
        </Stack>
        <Stack gap={8}>
          <H3>Flop role</H3>
          <BarChart
            categories={["OOP_CALLER", "IP_AGGRESSOR", "OOP_AGGRESSOR", "UNKNOWN", "IP_CALLER"]}
            series={[{ name: "Hands", data: [7, 5, 3, 3, 2] }]}
            height={200}
            horizontal
          />
        </Stack>
        <Stack gap={8}>
          <H3>Effective stack bucket</H3>
          <BarChart
            categories={["0_20bb", "20_35bb", "75_90bb", "90_110bb", "35_45bb", "55_65bb"]}
            series={[{ name: "Hands", data: [9, 5, 2, 2, 1, 1] }]}
            height={200}
          />
        </Stack>
        <Stack gap={8}>
          <H3>Recommendation action keys (occurrence)</H3>
          <BarChart
            categories={[
              "check",
              "bet_33",
              "bet_75",
              "call",
              "fold",
              "raise_100_000000",
              "raise_42_000000",
              "raise_80_000000",
            ]}
            series={[{ name: "Files mentioning", data: [16, 15, 3, 4, 4, 2, 1, 1] }]}
            height={220}
            horizontal
          />
        </Stack>
      </Grid>

      <Divider />

      <H2>4. Architecture findings</H2>
      <Stack gap={12}>
        <Card>
          <CardHeader trailing={<Pill tone="warning" active>P1</Pill>}>
            Two output shapes for the same artifact
          </CardHeader>
          <CardBody>
            <Text>
              The new tournament uses{" "}
              <Code>handhistory_solved/&lt;tournament&gt;/gto_summary/&lt;hand&gt;.json</Code>;
              all older tournaments are flat <Code>&lt;tournament&gt;.summary.json</Code>{" "}
              files containing a single hand. The flat files lack <Code>canonical</Code>,
              <Code> solve</Code>, <Code>turn_line</Code>, <Code>river_line</Code>, and the
              two <Code>recommendation_*_fallback</Code> flags. Any reader has to handle
              both shapes silently. There is no <Code>schema_version</Code> field anywhere.
            </Text>
          </CardBody>
        </Card>

        <Card>
          <CardHeader trailing={<Pill tone="warning" active>P1</Pill>}>
            assumptions.flop_bet_pct is reported but the script ignores its parameter
          </CardHeader>
          <CardBody>
            <Text>
              <Code>src/solver_adapter/script.py</Code> accepts{" "}
              <Code>flop_bet_pct / turn_bet_pct / river_bet_pct</Code> kwargs but the
              first body line is <Code>{`_ = tree_spec, flop_bet_pct, turn_bet_pct, river_bet_pct`}</Code>{" "}
              — the values are discarded and the hardcoded lists{" "}
              <Code>[33, 75]</Code> / <Code>[75]</Code> / <Code>[75, 125]</Code> always win.
              The summary writes those exact arrays to{" "}
              <Code>*_bet_pcts_configured</Code> in every file (100% identical across the
              20 samples), confirming the parameters are dead. Either thread the args
              through to the script or drop them from the public signature.
            </Text>
          </CardBody>
        </Card>

        <Card>
          <CardHeader trailing={<Pill tone="info" active>P2</Pill>}>
            Solver-run constants are duplicated 20× per tournament
          </CardHeader>
          <CardBody>
            <Text>
              <Code>iterations=200</Code>, <Code>accuracy=0.5</Code>,{" "}
              <Code>threads=8</Code>, <Code>isomorphism=1</Code>,{" "}
              <Code>range_policy="static_8max_preflop"</Code>, and the three{" "}
              <Code>*_bet_pcts_configured</Code> arrays are identical in every file.
              That is roughly 250 redundant bytes per hand (~15% of file size). A
              single tournament-level <Code>manifest.json</Code> with the run profile
              would let per-hand files reference it by id and shrink each summary to
              the hand-specific payload.
            </Text>
          </CardBody>
        </Card>

        <Card>
          <CardHeader trailing={<Pill tone="info" active>P2</Pill>}>
            Recommendation action keys use two incompatible naming conventions
          </CardHeader>
          <CardBody>
            <Stack gap={8}>
              <Text>
                Bet keys are <Code>bet_33</Code>, <Code>bet_75</Code> (integer pct).
                Raise keys are <Code>raise_42_000000</Code>,{" "}
                <Code>raise_80_000000</Code>, <Code>raise_100_000000</Code> — the
                solver's float pct serialised with underscores instead of a dot. Mixing
                two formats forces every downstream consumer to write a custom parser
                for the action label.
              </Text>
              <Callout tone="neutral">
                <Text>
                  Suggested: emit a stable <Code>{`{ action, sizing_pct }`}</Code> pair
                  per entry, or normalise to integer pct (<Code>raise_42</Code>,{" "}
                  <Code>raise_80</Code>, <Code>raise_100</Code>).
                </Text>
              </Callout>
            </Stack>
          </CardBody>
        </Card>

        <Card>
          <CardHeader trailing={<Pill tone="info" active>P2</Pill>}>
            canonical_spot_id collides while cache_key does not
          </CardHeader>
          <CardBody>
            <Text>
              Two of 20 files share the same <Code>canonical_spot_id</Code>{" "}
              (<Code>SBvsBB__LIMP__UNKNOWN__0_20bb__TWO_TONE</Code>) but have distinct{" "}
              <Code>cache_key</Code> hex digests. That is fine semantically — different
              boards / lines hash differently — but it means{" "}
              <Code>canonical_spot_id</Code> is <Text as="span" italic>not</Text> the
              identity of a solve, only of a bucket. Document this explicitly, and
              consider renaming to <Code>spot_bucket_id</Code> to avoid future misuse
              as a cache key.
            </Text>
          </CardBody>
        </Card>

        <Card>
          <CardHeader trailing={<Pill tone="warning" active>P1</Pill>}>
            Fallback rate is high enough to need a tournament-level health metric
          </CardHeader>
          <CardBody>
            <Stack gap={8}>
              <Row gap={16}>
                <Stat
                  value="5 / 20"
                  label="hero_row_fallback = population_mean"
                  tone="warning"
                />
                <Stat
                  value="2 / 20"
                  label="uniform_action_fallback = true"
                  tone="warning"
                />
                <Stat
                  value="3 / 20"
                  label="flop_role = UNKNOWN"
                  tone="warning"
                />
              </Row>
              <Text>
                25% of hands fell back to a population mean for the hero combo and 10%
                returned a uniform action mix. These flags are buried in per-hand
                files; the consumer has to walk all 20 to know the tournament's data
                quality. Surface aggregate fallback counts in the proposed
                tournament manifest so dashboards can flag low-confidence runs.
              </Text>
            </Stack>
          </CardBody>
        </Card>

        <Card>
          <CardHeader trailing={<Pill tone="info" active>P3</Pill>}>
            Naming inconsistencies and minor redundancies
          </CardHeader>
          <CardBody>
            <Stack gap={8}>
              <Text>
                — <Code>canonical.pf-aggressor</Code> uses kebab-case while every other
                key in the file is snake_case. Rename to <Code>pf_aggressor</Code>.
              </Text>
              <Text>
                — <Code>canonical.hand_id</Code> duplicates the root <Code>hand_id</Code>.
              </Text>
              <Text>
                — <Code>canonical.hero_ip</Code> duplicates <Code>spot.hero_ip</Code>.
              </Text>
              <Text>
                — <Code>spot.board</Code> and <Code>spot.board_solver</Code> are
                trivially derivable from each other; pick one canonical form and let
                the consumer reformat.
              </Text>
              <Text>
                — <Code>canonical.players</Code> is constant <Code>2</Code>; either
                extend the schema to multiway or drop it.
              </Text>
            </Stack>
          </CardBody>
        </Card>

        <Card>
          <CardHeader trailing={<Pill tone="info" active>P3</Pill>}>
            Edge data values worth confirming
          </CardHeader>
          <CardBody>
            <Stack gap={8}>
              <Text>
                — <Code>eff_stack_bb = 1.0</Code> appears in one hand. Either a real
                shove-or-fold edge case or a parser artifact; add a sanity guard so
                the solver does not silently model a 1bb tree.
              </Text>
              <Text>
                — <Code>flop_role = UNKNOWN</Code> is paired with{" "}
                <Code>spot_type = LIMP</Code> three times. UNKNOWN is currently doubling
                as &quot;limp pot, no preflop aggressor&quot; — give it a real value
                (e.g. <Code>NO_PFR</Code>) so consumers can distinguish it from an
                actual classifier failure.
              </Text>
            </Stack>
          </CardBody>
        </Card>
      </Stack>

      <Divider />

      <H2>5. Recommended target schema</H2>
      <Stack gap={8}>
        <Text>
          Move the run profile up one level and split per-hand files into a thin core
          plus the recommendation. Concretely:
        </Text>
        <Grid columns={2} gap={16}>
          <Card>
            <CardHeader>tournament/manifest.json (new)</CardHeader>
            <CardBody>
              <pre style={{ margin: 0, fontFamily: "ui-monospace, monospace", fontSize: 12 }}>
{`{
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
  "hands": ["TM5923617492", ...],
  "data_quality": {
    "total": 20,
    "uniform_action_fallback": 2,
    "hero_row_population_mean": 5,
    "flop_role_unknown": 3
  }
}`}
              </pre>
            </CardBody>
          </Card>
          <Card>
            <CardHeader>gto_summary/&lt;hand_id&gt;.json (slimmed)</CardHeader>
            <CardBody>
              <pre style={{ margin: 0, fontFamily: "ui-monospace, monospace", fontSize: 12 }}>
{`{
  "schema_version": 2,
  "hand_id": "TM5923618704",
  "spot_bucket_id": "SBvsBB__3BP__OOP_AGGRESSOR__0_20bb__RAINBOW_DRY",
  "spot": {
    "board": ["6h","Qd","3s","4d","2s"],
    "pot_bb": 15.0, "eff_stack_bb": 20.0,
    "pos": "SBvsBB", "hero_seat": "BB", "hero_ip": false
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
    { "action": "bet",   "sizing_pct": 33, "freq": 0.667 }
  ],
  "fallbacks": { "hero_row": null, "uniform_action": false }
}`}
              </pre>
            </CardBody>
          </Card>
        </Grid>
      </Stack>

      <H2>6. Summary of action items</H2>
      <Table
        headers={["Priority", "Item", "Effort"]}
        rows={[
          ["P1", "Migrate legacy flat .summary.json files into the directory layout; add schema_version", "M"],
          ["P1", "Either honor or remove the *_bet_pct kwargs of build_solver_script (currently dead)", "S"],
          ["P1", "Surface fallback counts in a tournament-level manifest", "S"],
          ["P2", "Move run-constant assumptions into the manifest; trim per-hand file size", "S"],
          ["P2", "Normalize recommendation action keys (drop _000000, unify naming)", "S"],
          ["P2", "Rename canonical_spot_id → spot_bucket_id; document cache_key as the true solve identity", "S"],
          ["P3", "Snake-case pf_aggressor, drop redundant duplicates (hand_id, hero_ip, board_solver)", "S"],
          ["P3", "Replace flop_role = UNKNOWN with semantic NO_PFR for limp pots", "S"],
          ["P3", "Sanity-guard eff_stack_bb < ~3 to avoid degenerate trees", "S"],
        ]}
        rowTone={[
          "warning",
          "warning",
          "warning",
          "info",
          "info",
          "info",
          undefined,
          undefined,
          undefined,
        ]}
        columnAlign={["center", "left", "center"]}
      />

      <Text tone="tertiary" size="small">
        Source files inspected: 20 JSON summaries (all <Code>cache_hit=true</Code>),
        plus <Code>src/solver_adapter/script.py</Code> for run-profile context.
      </Text>
    </Stack>
  );
}
