# B05g-001 closeout

**The staged cap-48 transition missed the registered gate.** The [matched panel](../protocols/B05g-001.md) completed all 48 assigned branches from 16 common run-in checkpoints. Both lineages cleared the late reproduction floor in all mixed bypass placements. The processor's share of late births rose by 2.11–5.43 percentage points over the nominal-yield sham in every layout block and reached 33.2–38.6%, below the registered 55% threshold.

| Layout seed | Late mixed processor / bypass births | Late yield-sham processor / bypass births | Mixed processor share | Mixed minus sham |
|---|---:|---:|---:|---:|
| 71001 | 131 / 220 | 131 / 245 | 37.3% | +2.48 pp |
| 71002 | 121 / 244 | 122 / 271 | 33.2% | +2.11 pp |
| 71003 | 131 / 208 | 126 / 244 | 38.6% | +4.59 pp |
| 71004 | 117 / 202 | 110 / 242 | 36.7% | +5.43 pp |
| Total | 500 / 874 | 489 / 1,002 | 36.4% | +3.59 pp |

The total row pools births across layout blocks for description. During the first post-fork phase, all four bypass schedules produced identical birth counts in every placement, totaling 160 processor and 277 bypass births. At tick 384 each schedule had 128 processors and 245 bypass organisms across the eight placements. The late mixed offer recorded 214,926 final-stage conversion batches in those placements. Adding raw food at the same direct offer raised late processor births from 421 to 500 and passed that comparison in all four blocks. The processor beat the cost-matched mask in all four mixed blocks, 510 to 434 births overall. The fixed and nominal-yield controls had identical birth counts throughout both phases. The same-direct processor–mask control passed reciprocal parity.

A descriptive tally after the run reconstructed lineage activations from the late-phase census and lifecycle events. The tally matched the recorded aggregate at every tick. On mixed food the processor produced 7.32 births per 1,000 activations and the bypass produced 8.49. The registered birth-share result therefore coincided with a lower pooled birth rate per activation for the processor during this phase. The static and staged fixtures have different exposure histories, so these observed rates leave the contribution of prior resource and population state unresolved.

The protocol and implementation were committed as `80751e9` before launch. Each uninterrupted replay matched the segmented run's final checkpoint, event stream and metrics byte for byte. A read-only audit reproduced all decisions, and a separate event tally reproduced births and the primary decision in all four layouts. All 17 CTest entries passed in Debug, Release and ASan/UBSan. The current worker also matched the archived B05b-001 phase resumes in all three legacy schedules.

Local evidence is under `runs/B05g-001/`. The SHA-256 of `report.json` is `dd885de2dcfe50a45e35fa97d67e8067e55ad9f42a0cb7de222c601cf14f2ccc`.

```sh
python3 -B scripts/calibrate_b05_transition.py --binary build/release/ebl \
  --fixture build/release/ebl_b05_bypass --out runs/B05g-001-replay
python3 -B scripts/calibrate_b05_transition.py --verify --out runs/B05g-001-replay
```
