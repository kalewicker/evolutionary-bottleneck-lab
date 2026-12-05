# B01 one-edit accessibility assay

Use the probe on an authored control or select one living entity from a checkpoint:

```sh
build/release/ebl b01-probe --fixture accessible
build/release/ebl b01-probe --fixture exhausted
build/release/ebl b01-probe --checkpoint runs/parent.state --entity 1
```

The probe outputs JSON with the source tick and entity ID, parent genome, exact candidate inventory, raw arena trials, and summary counts. It initializes each trial from the selected genome in a new world. The source world supplies no working memory, accumulated energy, or RNG state.

## Arena and sentinels

Catalogue `b01-v1` uses a 4 × 4 torus with one founder, default VM energy and operation costs, influx 16 on every cell, and mutation disabled. Arena seeds 51001 and 51002 use the same generator as the main simulation in separate new worlds. The trial stops at a faithful grandchild, extinction, or tick 256, whichever comes first. Both arenas must agree on a positive observation for it to qualify.

- **Viability.** A child of the assayed founder and a child of that child must each carry the assayed genome exactly.
- **Food uptake.** At least one quantum of admitted food disappears from grid inventory by the first birth or the end of the trial. Food removal is through ABSORB. Newborns cannot act until the following tick.
- **Signal emission.** At least one signal quantum is observed on a cell during the same founder-only window. Presence of EMIT in the genome contributes no score on its own.

These are arena capabilities in a supplied environment. The seed repeats are checks on the assay conditions, not replicates of the evolutionary world.

## Inventory and interpretation

Kernel `explicit-words-v1` replaces each instruction in turn with canonical NOP, EMIT of the amount in r4 on channel r1, or a relative jump of zero. Unchanged instructions are excluded. Each distinct one-edit candidate starts from the parent. All candidates use the same arena pair.

Headroom is the number of catalogue entries missing from the parent. The denominator for `J_1` is the number of tested candidates. Its numerator is the count that are viable, retain every capability of the parent, and exhibit at least one new catalogue entry. Viability, viable retention and viable gain are also reported independently. A viable parent already scoring on both sentinels is labelled `catalogue_exhausted`, even if many edits are viable. A viable parent with headroom and zero qualifying gains is labelled `no_retained_gain_observed` for this inventory.

The explicit replacements are an engineered test kernel. E03 eligibility needs a calibrated population sample, a broader preregistered mutation challenge and time windows that can distinguish sustained reproductive stagnation from limited detector coverage. Treatment assignment and native-kernel comparisons belong to the subsequent intervention work.

## Population calibration

```sh
build/release/ebl b01-population --checkpoint runs/parent.state \
  --entities 16 --edits-per-operator 16 --seed 53000256
python3 -B scripts/calibrate_b01.py --binary build/release/ebl --out runs/B01b-001-replay
```

The population command samples living entity IDs without replacement, with equal inclusion probability and separate probe RNG streams for entity and edit draws. Smaller populations contribute every living entity. Extinct checkpoints contribute zero attempts. One JSON record contains the sampled IDs, genomes, parent trials, and all edit attempts and trial observations.

Kernel `stratified-one-edit-v1` makes the requested number of independent attempts for each of substitution, insertion and deletion. Positions are uniform over the original instruction indices or the insertion gaps. Replacement words use the VM's opcode and operand generator, with unchanged substitutions redrawn. Each attempted edit starts from the untouched parent. Length-limited attempts remain in the denominator and carry null outcomes. The equal operator weights define the challenge distribution. The simulation's native birth process uses its own mutation probabilities.

The [B01b calibration](B01b-001-closeout.md) reports the per-attempt retained-gain fraction within sampled viable parents with headroom, along with catalogue coverage and the counts excluded from that conditional fraction.

## E04 endpoint assays

```sh
build/release/ebl b01-endpoint --checkpoint runs/parent.state \
  --entities 16 --draws 64 --seed 58056003 > runs/endpoint.json
python3 -B scripts/b01_endpoint_report.py --checkpoint runs/parent.state \
  --report runs/endpoint.json --entities 16 --draws 64 --seed 58056003
```

The endpoint probe samples living entities without replacement. It uses three independent derived streams for selection, the common challenge and native mutation. The arena and sentinel contract remain `b01-v1`.

The common challenge draws `k=1,2,4` successive edit attempts independently for each starting genome. Each step picks substitution, single-word insertion or deletion with equal probability and uses a uniform location. Relative jumps retain their encoded operands. A structurally invalid step invalidates the draw. Attempts remain in the denominator even if they cancel or exceed a length bound. The common challenge uses the saved genome cap and applies the same operator distribution to every branch.

Each native draw applies the same point, insertion and deletion gates and insertion policy as a birth in the saved world to a full copy of the sampled genome. It then tests that output in the mutation-disabled arena. This probes the mutation operator conditional on a complete copied genome. The parent supplies no ecological mating, incomplete copy buffer, occupancy constraints or division affordability to the probe. A block insertion counts as one attempted edit. An unchanged draw remains observable, and zero-edit draws remain in the overall native denominator.

The independent reporter replays seeded edit draws, checks arena observations and reports raw counts and `J` for each common depth and native bin. Native draws are unconditional. Bins for 1, 2 and 4 edits carry their observed denominators. Empty bins have undefined `J`. Pooled endpoint counts describe the observed samples. Campaign effect estimates use ancestral worlds as units.
