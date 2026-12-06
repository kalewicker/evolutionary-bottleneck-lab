# B05d-002 closeout

The [registered boundary test](../protocols/B05d-002.md) completed and verified all 32 worlds. **The 5 R0 + 11 R1 offer failed the mixed bypass gate in every block.** Both lineages met the descendant birth floor in all eight mixed bypass worlds, and conversion occurred in each. The processor accounted for 48.2–49.2% of mixed bypass births across the four blocks, below the registered 55% floor.

| Seed | Mixed, processor / bypass | Mixed, processor / mask | Same R0, processor / bypass | Yield sham, processor / bypass |
|---|---:|---:|---:|---:|
| 69001 | 117 / 121 | 111 / 20 | 20 / 124 | 115 / 169 |
| 69002 | 110 / 118 | 113 / 20 | 20 / 121 | 106 / 164 |
| 69003 | 111 / 119 | 118 / 20 | 20 / 125 | 107 / 161 |
| 69004 | 116 / 120 | 112 / 20 | 20 / 123 | 114 / 163 |
| Total | 454 / 478 | 454 / 80 | 80 / 493 | 442 / 657 |

Each seed pools both reciprocal placements. The mixed mask and direct-food sham passed in all four blocks. At the same direct offer without raw food, the processor had 80 births across eight worlds. With raw food it had 454 and the worlds recorded 122,239 final-stage conversion batches. The mix brought the processor close to parity while preserving bypass reproduction, which was absent at 4 R0 in B05d-001. No dose was nominated. These results cover the tested static offers in the authored, mutation-off fixture. A mixed transition for evolving populations remains unqualified.

The protocol and runner were committed as `e7e2179` before launch. The release worker hash matched B05d-001. A read-only audit reproduced every decision, and a separate tally from the archived CSV reproduced the inventory, counts and block outcomes. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

The run archive is under `runs/B05d-002/`. The SHA-256 of `report.json` is `091fb11241583387b0e5fcf9ca16e668b1527e4db3d6d95dd5699bf569673cad`.

```sh
python3 -B scripts/calibrate_b05_supply.py --registration B05d-002 \
  --fixture build/release/ebl_b05_bypass --out runs/B05d-002-replay
python3 -B scripts/calibrate_b05_supply.py --registration B05d-002 \
  --verify --out runs/B05d-002-replay
```
