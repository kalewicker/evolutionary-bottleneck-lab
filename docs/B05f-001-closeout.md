# B05f-001 closeout

**Cap 48 passed all four registered blocks** at 5 R0 + 11 R1. The 64-world panel paired caps 32 and 48 on four new layout seeds, using both reciprocal placements. Every founder requested 48 at both caps. Only the world uptake cap differed between the paired arms.

| Layout seed | Cap 32 processor / bypass births | Cap 48 processor / bypass births | Processor share at cap 48 | Change in processor share |
|---|---:|---:|---:|---:|
| 70001 | 109 / 125 | 113 / 79 | 58.9% | +12.27 pp |
| 70002 | 113 / 121 | 116 / 80 | 59.2% | +10.89 pp |
| 70003 | 110 / 116 | 111 / 80 | 58.1% | +9.44 pp |
| 70004 | 118 / 122 | 114 / 79 | 59.1% | +9.90 pp |
| Total | 450 / 484 | 454 / 318 | 58.8% | +10.63 pp |

The total row pools birth counts descriptively. Both lineages cleared the descendant birth floor in every cap-48 mixed bypass world. Against the mask, processors led in every block and produced 465 births to the mask's 80 at cap 48. The 11 R0 nominal-yield sham had the same birth counts in both arms, with bypass leading 666 to 436 overall. Its share change was zero in all four blocks.

In the higher-cap mixed bypass contests, 11,399 of 14,648 processor uptake calls exceeded 32, with 1,375–1,445 such calls per placement. Mean processor uptake rose from 31.99 to 40.90 quanta per call. The birth-share shift chiefly reflects the decline in bypass births. In the 5 R0 direct-only comparison, bypass births also fell, from 494 to 320, while processor births totaled 80 at each cap. The study measures the effect of a shared ceiling in authored, mutation-off contests. How the ceiling changes bypass reproduction and whether the effect persists in a timed transition remain open.

The [protocol and runner](../protocols/B05f-001.md) were committed as `7ea75ae` before launch. At cap 32 the common 48-unit request reproduced all 32 earlier boundary contest rows byte for byte. A read-only audit reconstructed both arms, and a separate CSV tally reproduced the outcome in each block. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

Local evidence is under `runs/B05f-001/`. The SHA-256 of `report.json` is `44988cb78a1b062a7ac6f620e7d90c5a71e3cdb63a217b44ed20d1062d911f82`.

```sh
python3 -B scripts/calibrate_b05_uptake.py --fixture build/release/ebl_b05_bypass \
  --out runs/B05f-001-replay
python3 -B scripts/calibrate_b05_uptake.py --verify --out runs/B05f-001-replay
```
