# B05 processing and material balance

Enable the processing VM with `processing_enabled = 1` in the world configuration. `influx` supplies R0 and `influx_r1` supplies R1 on the same source mask. R2 is produced by conversion. Each stock has its own copy of the cell resource capacity. SENSE channels 5 and 6 read R1 and R2. ABSORB accepts R0. With processing disabled, both new channels and PROCESS report failure and the original opcode distribution applies.

PROCESS uses operand `c` as the recipe ID and register `r[a]` as the maximum requested batch count. It executes the largest feasible whole-batch count up to 16 in the current cell and writes success to the status register if at least one batch converts. Stock and output capacity limit the count. Each instruction pays the ordinary one-energy base charge. Each converted batch dissipates one material quantum.

| Recipe ID | Input per batch | Output per batch |
|---:|---|---|
| 1 | 4 R1 | 3 R2 |
| 2 | 3 R2 | 2 R0 |

The VM counts each material quantum as one unit of potential energy until conversion, absorption or dissipation. The ledger charges the conversion losses in addition to instruction energy. Batching allows repeated conversion and absorption to pay for copying without changing that conservation rule. Separate admission, rejection, batch and absorption counters support channel-by-channel reconciliation.

Founder program 3 inserts two PROCESS instructions before each uptake attempt. Founder program 4 replaces those words with NOP, preserving instruction count and relative branch offsets. It provides a matched ablation in the [B05a competition](B05a-001-closeout.md). Mutation-enabled processing worlds include PROCESS in the instruction sampler. The authored fixtures use mutation off.

Checkpoint format 3 persists the materials, counters, recipe feature and raw influx. The production CLI can save and resume processing worlds. Genome maintenance cost, the prospective mixed-food schedule, and population-level simplification eligibility still need separate calibration.
