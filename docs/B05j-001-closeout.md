# B05j-001 closeout

**Both processing deletions established at every tested starting position.** A single carrier started among fifteen processors in each direct-food world. Each deletion produced more late births than its matched neutral lineage in all four layout blocks and met all registered criteria. Thirty-six trajectories supplied 48 scored assignments. The four neutral labels in each layout shared one all-processor trajectory. [Registered assay](../protocols/B05j-001.md)

| Layout seed | Neutral focal / total late births | Deletion focal / total late births | Focal birth-share gain | Deletion focal / total endpoint population |
|---|---:|---:|---:|---:|
| 73001 | 60 / 1,400 | 178 / 1,418 | +8.27 pp | 129 / 1,001 |
| 73002 | 98 / 1,432 | 164 / 1,438 | +4.56 pp | 117 / 996 |
| 73003 | 74 / 1,428 | 207 / 1,408 | +9.52 pp | 155 / 985 |
| 73004 | 112 / 1,408 | 276 / 1,414 | +11.56 pp | 204 / 997 |
| Total | 344 / 5,668 | 825 / 5,678 | +8.46 pp | 605 / 3,979 |

The deletion columns apply to each allele. The two alleles produced byte-identical event and metric streams at every matched position. Each deletion established in 16 of 16 assignments, recording at least 29 late descendant births and 21 live descendants in every assignment. The neutral lineage established in 15 of 16 scored positions. At tick 1280 the deletion represented 11.7–20.5% of the population per layout, up from 6.25% at introduction. The pooled row is descriptive. Each of the four layouts is a block.

These competitions began with a known deletion carrier at tick zero and used mutation-off direct food with uptake cap 48. They measure competitive spread of the introduced loss alleles, including the effects of their reduced copy and division costs. Their de novo incidence and persistence under ongoing mutation remain open.

The protocol and runner were committed as `fc3670f` before launch. All 36 split runs matched uninterrupted checkpoints, metrics and events byte for byte. A read-only audit reproduced the verdicts, and a separate event tally reproduced the late birth and endpoint counts for all 48 assignments. The previous staged transition and continuation reports also passed their read-only audits. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

Local evidence is under `runs/B05j-001/`. The SHA-256 of `report.json` is `321bb5359c61898a569624bd7d243aa43ddd51e665e06e73dec5b6272fc04faa`.

```sh
python3 -B scripts/calibrate_b05_establishment.py --binary build/release/ebl \
  --fixture build/release/ebl_b05_mutation --out runs/B05j-001-replay
python3 -B scripts/calibrate_b05_establishment.py --verify --out runs/B05j-001-replay
```
