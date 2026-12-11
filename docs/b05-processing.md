# B05 processing and material balance

Enable the processing VM with `processing_enabled = 1` in the world configuration. `influx` supplies R0 and `influx_r1` supplies R1 on the same source mask. R2 is produced by conversion. Each stock has its own copy of the cell resource capacity. SENSE channels 5 and 6 read R1 and R2. ABSORB accepts R0. With processing disabled, both new channels and PROCESS report failure and the original opcode distribution applies.

PROCESS uses operand `c` as the recipe ID and register `r[a]` as the maximum requested batch count. It executes the largest feasible whole-batch count up to 16 in the current cell and writes success to the status register if at least one batch converts. Stock and output capacity limit the count. Each instruction pays the ordinary one-energy base charge. Each converted batch dissipates one material quantum.

| Recipe ID | Input per batch | Output per batch |
|---:|---|---|
| 1 | 4 R1 | 3 R2 |
| 2 | 3 R2 | 2 R0 |

The VM counts each material quantum as one unit of potential energy until conversion, absorption or dissipation. The ledger charges the conversion losses in addition to instruction energy. Batching allows repeated conversion and absorption to pay for copying without changing that conservation rule. Separate admission, rejection, batch and absorption counters support channel-by-channel reconciliation.

Founder program 3 inserts two PROCESS instructions before each uptake attempt. Founder program 4 replaces those words with NOP, preserving instruction count and relative branch offsets. It provides a matched ablation in the [B05a competition](B05a-001-closeout.md). Mutation-enabled processing worlds include PROCESS in the instruction sampler. The authored fixtures use mutation off.

Founder program 5 uses a shared uptake routine for copying and division. Program 6 changes one immediate in that routine to skip the two PROCESS instructions. Program 7 replaces the two PROCESS words with NOPs and keeps the original branch behavior. All three have equal genome length. The [B05c competition](B05c-001-closeout.md) measured the execution cost and reproductive consequences of the bypass on direct, mixed and raw-only food.

Checkpoint format 3 persists the materials, counters, recipe feature and raw influx. The production CLI can save and resume processing worlds. Checkpoint format 4 adds the optional genome charge and prospective supply schedule.

## Loss calibration and transition

A positive `genome_maintenance_stride` charges one energy unit per begun block of that many genome instructions at activation. It is added to the existing basal cost. Zero preserves ordinary maintenance.

```sh
build/release/ebl b05-probe --checkpoint runs/parent.state --entities 32 --seed 64000256
build/release/ebl resume --checkpoint runs/parent.state --ticks 512 \
  --food-schedule mixed --out runs/mixed.state
```

The probe measures processing capacity in raw-only arenas and faithful reproduction in separate direct-food arenas. Both tests use the saved maintenance stride. Retention is conditional on passing the direct-food assay. The schedule flag assigns a single transition to a processing-enabled checkpoint with a fixed offer of 16 R0 and 0 R1. The mixed schedule offers (12, 4) for 256 steps and then (8, 8). The yield sham offers (14, 0) and then (12, 0). These are offered quantities per source per tick. Actual admission depends on saturation.

[B05b](B05b-001-closeout.md) verified the schedule and left all direct-food calibration settings ineligible. The E06 campaign runner still needs to record schedule assignment in the branch registration.

The [B05d static calibration](B05d-001-closeout.md) held the total offered supply at 16 while varying R0 and R1. At 1–4 R0 the bypass produced no births. At 6 and 8 R0 the bypass out-reproduced the processor. The screen nominated no mixed-food dose for confirmation.

The [B05d boundary test](B05d-002-closeout.md) held the offer at 5 R0 + 11 R1. It supported reproduction by both lineages and a processor advantage over the cost-matched mask. The bypass retained a small birth advantage over the processor in every block.

The [local feeding trace](B05e-001-closeout.md) records capped requests, input stock, output room and realized amounts at each valid action in processing worlds. It is an optional host-side observation and is absent from checkpoints. At the boundary dose, stage-two conversion was usually constrained by room in the R0 stock, and processor uptake almost always reached its 32-quantum ceiling.

The [uptake ceiling test](B05f-001-closeout.md) used a 48-quantum request for all three authored programs and tested caps 32 and 48. The higher cap passed the static competition gates at 5 R0 + 11 R1. The paired direct-only controls show that higher uptake also reduced bypass births at low direct supply without raw food.

The [staged transition](B05g-001-closeout.md) adds three prospective schedules available through `resume --food-schedule`. Each phase uses the same 256-tick window as the earlier fixture.

| Schedule | First phase (R0, R1) | Second phase (R0, R1) |
|---|---:|---:|
| `mixed-5-11` | (12, 4) | (5, 11) |
| `yield-sham-5-11` | (14, 0) | (11, 0) |
| `direct-match-5-11` | (12, 0) | (5, 0) |

Schedule assignment and the activation tick persist in the checkpoint. Existing `mixed` and `yield-sham` checkpoints replay with their original doses. All 48 staged branches replayed exactly, and the cap-48 mixed arm fell short of the late processor share threshold in every block.

The [continuation diagnosis](B05h-001-closeout.md) held the final offers through tick 896, matching the static fixture's 512-tick exposure. Processor birth share improved across all four layout blocks and fell below 50% in each. The bypass also produced more births per activation in each mixed block.

The [native mutation assay](B05i-001-closeout.md) runs the shared pathway arenas at cap 48 and maintenance stride 32. Deleting either PROCESS instruction preserved direct-food reproduction and removed raw-derived uptake in both arenas. The ordinary kernel produced faster viable loss proposals in each of four fixed draw streams.

The [rare-founder competition](B05j-001-closeout.md) introduced each deletion at one of sixteen founder positions on direct food. Both lineages exceeded the matched neutral birth share in every layout and reached 11.7–20.5% of the endpoint population.

The [native direct-food panel](B05k-001-closeout.md) traced both exact deletions from accepted births in populations founded by processors. Use `--events PATH --birth-genomes` to record each accepted birth genome as hexadecimal instruction bytes. An explicit `b05-probe --uptake-cap 48` selects cap 48 in all assay arenas and records the choice in the report. One of four native worlds met the loss criterion.

The full retention census used `b05-probe --entities 256` on the saved 16 × 16 populations. This covered every living organism and replayed the original sample with the same sampling seed. The census decline stayed below 25 points in every layout. [Census results](B05l-001-closeout.md)

The fixed continuation resumed those eight worlds on direct food and ran full censuses every 256 ticks through tick 2560. Three native layouts lost 30.0–42.8 points relative to tick 256. The fourth lost 13.9 points. Two exact deletion origins met the late establishment criterion at the extended endpoint. [Continuation results](B05m-001-closeout.md)

A nonzero `lifespan_ticks` expires an organism before activation once its completed-tick age reaches the lifespan. Expired organisms release occupancy and dissipate their residual energy. Their death record has `cause: lifespan`. The setting persists in checkpoint format 5. The [fixed-lifespan calibration](B05b-002-closeout.md) restored turnover while keeping the original isolated assay and processing loss thresholds.
