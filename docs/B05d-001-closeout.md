# B05d-001 closeout

All 176 worlds in the [registered mixed-food screen](../protocols/B05d-001.md) completed and verified. **No ration qualified.** Every dose failed the mixed bypass criterion in all four blocks. The registration stopped after screening with no fresh-seed confirmation worlds assigned.

| Mixed offer (R0, R1) | Processor / bypass births | Processor / mask births | Processor / bypass births at same R0 without R1 | Blocks passing mixed bypass / mixed mask / sham |
|---|---:|---:|---:|---:|
| (1, 15) | 474 / 0 | 474 / 0 | 0 / 0 | 0 / 4 / 4 |
| (2, 14) | 450 / 0 | 477 / 0 | 0 / 0 | 0 / 4 / 4 |
| (3, 13) | 468 / 0 | 460 / 0 | 0 / 0 | 0 / 4 / 4 |
| (4, 12) | 468 / 0 | 457 / 0 | 0 / 0 | 0 / 4 / 4 |
| (6, 10) | 436 / 630 | 458 / 188 | 189 / 639 | 0 / 4 / 4 |
| (8, 8) | 438 / 670 | 440 / 440 | 438 / 670 | 0 / 0 / 4 |

Birth counts pool both reciprocal placements across all four seed blocks. Each pass count uses the four blocks as its denominator. The 1–4 R0 mixes supported processor reproduction, with zero bypass births. At 6 R0, adding raw food raised processor births from 189 to 436 in the bypass contest. Both lineages met the descendant reproduction floor, and the processor beat the mask in every block. The processor still accounted for just 39.8–42.4% of births per block against the bypass, below the registered 55% floor. The 8 R0 mix reproduced the same lineage birth counts as its direct-only comparison and matched the mask in every block.

The screen brackets the return of bypass reproduction between 4 and 6 R0. A separate fixed boundary test at (5, 11), with the same controls and gates, would resolve the intervening integer offer. These are authored, mutation-off contests. The static dose, timed transition and evolutionary loss baseline remain unqualified.

The protocol and analysis were committed as `c3fe71e` before launch. A read-only audit reproduced the saved decisions from the archived rows. The worker's panel entry point reproduced the 32 B05c contest rows byte-for-byte. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

The run archive is under `runs/B05d-001/`. The SHA-256 of `report.json` is `7fc693b348706007183bf69444806b539e1e9ee3213d244608b8d96edba16029`.

```sh
python3 -B scripts/calibrate_b05_supply.py --fixture build/release/ebl_b05_bypass \
  --out runs/B05d-001-replay
python3 -B scripts/calibrate_b05_supply.py --verify --out runs/B05d-001-replay
```
