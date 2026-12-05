# B05b-001 closeout

All 12 direct-food worlds and 36 checkpoint probes in the [registered calibration](../protocols/B05b-001.md) verified. Every grid was full by tick 768 and remained full at tick 1280. No world recorded a birth in the final 256 ticks, so every world failed the sustained reproduction gate. The largest measured decline in the fraction retaining processing was 13.1 percentage points, below the registered 25-point floor.

| Genome maintenance stride | Worlds meeting the loss gate | Endpoint genomes retaining processing / directly viable genomes |
|---:|---:|---:|
| 0 | 0/4 | 111 / 114 |
| 32 | 0/4 | 107 / 115 |
| 16 | 0/4 | 109 / 111 |

The endpoint totals are descriptive folds across the four layout blocks per setting. At the endpoint, 327 of 340 sampled, directly viable genomes still converted raw material and absorbed the resulting food in both isolated arenas. Full occupancy removed reproductive opportunities on this substrate. A B05 baseline needs sustained replacement before a loss of processing can be interpreted as evolutionary simplification.

The separate schedule fixture passed. After a common tick-128 checkpoint, the mixed arm offered 12 R0 and 4 R1 per source for 256 ticks, then 8 R0 and 8 R1. The nominal-yield sham offered 14 R0 and then 12 R0. All three fixtures survived both phases. The mixed branch performed 10,488 second-stage batches. Segmented and uninterrupted checkpoints, metrics, and ordered events matched byte for byte. The transition was exercised on a separate authored fixture.

The registration was committed as `9f08265` before execution. A read-only audit reconciled all 36 sampled checkpoints, observations, and birth counts with the saved report. All 16 CTest entries passed in Debug, Release, and ASan/UBSan on Apple Silicon.

Local evidence is under `runs/B05b-001/`. The SHA-256 of `report.json` is `87ca00e080bea8f8517042582080c32e91d56dfb18eadf2c6105ab171567e09b`.

```sh
python3 -B scripts/calibrate_b05.py --binary build/release/ebl --out runs/B05b-001-replay
```
