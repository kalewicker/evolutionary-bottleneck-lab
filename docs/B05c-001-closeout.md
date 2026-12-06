# B05c-001 closeout

The [registered bypass fixture](../protocols/B05c-001.md) passed all six isolation checks and 32 contests. The processor, bypass and mask each have 25 words and the same genome maintenance charge. One immediate edit activates a branch that skips both PROCESS instructions in the shared uptake routine. The mask replaces the two PROCESS words with NOPs and executes the same number of instructions as the processor. Mutation was disabled.

On direct food, the processor and mask each executed 336 instructions to the first faithful birth. The bypass executed 284. At one instruction per tick, it dissipated 104 fewer energy units while absorbing the same 832 R0. On raw-only food, the processor completed 416 final-stage conversion batches and reproduced at tick 336. The bypass and mask absorbed zero R0 and produced zero faithful births.

| Food per source per tick | Opponent | Processor births | Opponent births | Blocks favoring processor / opponent / tied |
|---|---|---:|---:|---:|
| 16 R0 | Bypass | 452 | 686 | 0 / 4 / 0 |
| 8 R0 + 8 R1 | Bypass | 452 | 686 | 0 / 4 / 0 |
| 16 R1 | Bypass | 474 | 0 | 4 / 0 / 0 |
| 16 R0 | Mask | 449 | 449 | 0 / 0 / 4 |

Births are assigned to founder lineages. Each block pools the two reciprocal placements for one seed. Processors had descendant births in both placements in every raw-only block. The direct mask exchanged birth counts exactly under reciprocal placement.

The mixed offer matched the proposed late-phase dose. It produced 59,860 final-stage conversion batches across eight runs and exactly the same lineage birth counts per block as direct-only food. The next supply calibration needs to identify a mixed offer under which processing improves relative reproduction. The fixture establishes a cost and a food-dependent reproductive tradeoff for an authored bypass. Mutation accessibility and processing loss in evolving populations remain untested for this bypass.

The protocol and audit were committed as `e0f1fa7` before the archived run. All 17 CTest entries passed in Debug, Release and ASan/UBSan. Local evidence is under `runs/B05c-001/`. The SHA-256 of `verification.json` is `634eee9f955086b642c1c8540e9fa1b202130ef853931c7e795606d9b5db76c0`.

```sh
python3 -B scripts/check_b05_bypass.py --fixture build/release/ebl_b05_bypass \
  --out runs/B05c-001-replay
```
