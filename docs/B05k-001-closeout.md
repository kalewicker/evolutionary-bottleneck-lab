# B05k-001 closeout

**One of four native worlds met the direct-food loss criterion.** All eight worlds started from the 48-unit shared processor and ran through tick 1280. All four mutation-off controls passed. Every sampled control genome retained processing, with 384 observations across the three sampling ticks and four controls. The cap-48 setting missed the panel requirement of four qualifying native worlds. [Registered panel](../protocols/B05k-001.md)

| Layout seed | Retained / viable at tick 256 | Tick 768 | Tick 1280 | Loss from reference | Loss gate |
|---|---:|---:|---:|---:|:---:|
| 74001 | 28 / 29 | 27 / 28 | 28 / 31 | 6.23 pp | Below floor |
| 74002 | 25 / 25 | 30 / 31 | 25 / 28 | 10.71 pp | Below floor |
| 74003 | 28 / 28 | 25 / 28 | 21 / 23 | 8.70 pp | Below floor |
| 74004 | 29 / 29 | 28 / 30 | 22 / 30 | 26.67 pp | Passed |

All eight trajectories met the reference and endpoint reproduction floors. Native worlds recorded 335–348 births by descendants in their final 256 ticks. The table uses the directly viable subset of each 32-genome sample at each tick. The difference between reference and endpoint proportions is in percentage points.

Both exact processing deletions arose in accepted births in the native arm. Six origins carried the stage-one deletion and seven the stage-two deletion. Twelve of the thirteen came directly from canonical processor parents. The two alleles left 14 and 15 exact carriers at tick 1280, respectively, across the four native worlds. No single origin reached the eight-birth late establishment floor. A separate tally of the sampled endpoint genomes found that the eight viable processing-loss samples in the qualifying world were other genotypes. This distinguishes the sampled phenotype decline from the spread of the two exact sequence variants.

The protocol and runner were committed as `901f7e2` before launch. All eight trajectories matched uninterrupted replays byte for byte. The birth records reconstructed the live genome census at 40 segment checkpoints. An independent event tally matched the origins and endpoint carriers. The legacy probe also reproduced all 36 B05b-002 outputs byte for byte. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

Local evidence is under `runs/B05k-001/`. The SHA-256 of `report.json` is `bcb9f2e12b2a4775239d4f898df4787652bbb391fb6660ae4da14888ba78aed3`.

```sh
python3 -B scripts/calibrate_b05_population.py --binary build/release/ebl --out runs/B05k-001-replay
python3 -B scripts/calibrate_b05_population.py --verify --out runs/B05k-001-replay
```
