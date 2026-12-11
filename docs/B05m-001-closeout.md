# B05m-001 closeout

**Three of four native worlds reached 25 percentage points of processing loss at tick 2560.** All eight archived worlds completed the fixed continuation and all four mutation-off controls passed. The panel fell short of the four-world requirement for nominating the longer horizon. [Registered continuation](../protocols/B05m-001.md)

Loss is measured in percentage points relative to the full census at tick 256. Retention is the share of organisms that reproduced in both direct arenas and also acquired raw-derived food in both raw arenas, among those that reproduced in both direct arenas.

| Seed | Retained / viable at 256 → 2560 | Loss at 1280 | 1536 | 1792 | 2048 | 2304 | 2560 | First qualifying census |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 74001 | 81 / 82 → 146 / 221 | 14.84 | 19.24 | 15.29 | 22.52 | 26.46 | 32.72 | 2304 |
| 74002 | 63 / 63 → 161 / 230 | 10.19 | 13.18 | 18.26 | 22.27 | 25.11 | 30.00 | 2304 |
| 74003 | 78 / 78 → 186 / 216 | 14.21 | 15.07 | 13.82 | 14.09 | 14.54 | 13.89 | None |
| 74004 | 77 / 78 → 128 / 229 | 18.07 | 22.59 | 25.15 | 33.91 | 36.79 | 42.82 | 1792 |

The 40 new censuses covered 9,979 living organism observations. All 5,059 observations in the mutation-off controls passed both assays. Native worlds recorded 340–349 descendant births in the final window. Layout 74003 stayed between 13.82 and 15.07 points of loss throughout the extension despite meeting the reproduction and viability floors. The continuation used the same layouts as the [original panel](B05k-001-closeout.md) and its [full census](B05l-001-closeout.md).

At tick 2560, 275 directly viable organisms lacked uptake in both raw arenas, spanning 99 distinct genomes. The stage-one and stage-two deletions accounted for 33 and 18 of those carriers respectively. No directly viable organism had split raw outcomes in the new censuses.

The full birth histories contained six origins of the stage-one deletion and nine of the stage-two deletion. Thirteen arose from the canonical processor. The two origins after tick 1280 were both stage-two deletions. Two earlier origins met the establishment criterion for the extended endpoint.

| Layout seed | Deletion | Origin entity | Origin tick | Exact-copy births in ticks 2305–2560 | Live carriers at 2560 |
|---|---|---:|---:|---:|---:|
| 74002 | Stage one | 289 | 530 | 32 | 27 |
| 74004 | Stage two | 799 | 924 | 8 | 8 |

The protocol and runner were committed as `8b1602a` before launch. The run used the same worker binary as the source panel. All eight segmented trajectories matched uninterrupted replays byte for byte. The read-only verifier reproduced the report, and a separate tally from the census rows and birth records reproduced the threshold decisions and origin records. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

Local evidence is under `runs/B05m-001/`. The SHA-256 of `report.json` is `b94b313678df98b0c928e3521b2ec828d9cdb4f41e2b2819e65154ea38209254`.

```sh
python3 -B scripts/diagnose_b05_loss_horizon.py --binary build/release/ebl \
  --archive runs/B05k-001 --census-archive runs/B05l-001 --out runs/B05m-001-replay
python3 -B scripts/diagnose_b05_loss_horizon.py --verify \
  --archive runs/B05k-001 --census-archive runs/B05l-001 --out runs/B05m-001-replay
```
