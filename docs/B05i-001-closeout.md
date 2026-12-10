# B05i-001 closeout

Native mutation produced **257 viable processing-loss proposals out of 32,768 draws** from the cap-48 shared processor. In 109 draws, the proposed genome also produced a faithful grandchild earlier than the parent in both direct-food arenas. These represented 169 distinct loss genomes and 21 distinct faster loss genomes. The counts include unchanged draws and repeated proposals. [Registered assay](../protocols/B05i-001.md)

| Mutation seed | Draws | Reproduced in both direct arenas | Viable loss | Faster viable loss |
|---|---:|---:|---:|---:|
| 72001 | 8,192 | 7,177 | 58 | 26 |
| 72002 | 8,192 | 7,233 | 69 | 26 |
| 72003 | 8,192 | 7,216 | 66 | 30 |
| 72004 | 8,192 | 7,189 | 64 | 27 |
| Total | 32,768 | 28,815 | 257 | 109 |

Among viable proposals, 28,558 retained raw uptake in both assays and zero had split raw outcomes. The parent and cost-matched mask produced a faithful grandchild at tick 168 in both direct arenas. The authored bypass reached it at tick 142. Only the parent took up raw-derived food among those three controls. All 128 gate replacement representatives matched the bypass assay outcomes.

Twelve of the 25 single-deletion sites preserved faithful direct reproduction. The two loss-bearing deletions removed either the R1-to-R2 or the R2-to-R0 instruction. Both produced a faithful grandchild at tick 150 in each direct arena. Removing the second instruction left first-stage conversion and eliminated raw-derived uptake. These two deletions accounted for 89 of the 109 faster viable loss draws when each occurred as the sole mutation attempt.

Under the nominal kernel, a deletion at either site with no other attempts has a combined probability of 0.335% per proposal. The defined gate replacement class with no other attempts has a probability of 0.00227%. Zero native draws fell in that gate class. The observed loss rate was 0.784% and the faster loss rate was 0.333% per draw from this parent. Realized birth acceptance and lineage spread under population turnover remain unmeasured.

The protocol and assay were committed as `ca66d46` before launch. An independent stream reconstruction matched all proposal bytes and mutation attempt counts. A read-only audit reproduced the report. The shared arena code reproduced all 36 archived B05b-002 probe outputs and the founder constructor reproduced all 16 B05g-001 anchor checkpoints byte for byte. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

Local evidence is under `runs/B05i-001/`. The SHA-256 of `report.json` is `bc0e647510fe3a14e58ffa1f8471e5cf4ff45405c379ae626371867f3c2a0676`.

```sh
python3 -B scripts/calibrate_b05_mutation.py --fixture build/release/ebl_b05_mutation \
  --out runs/B05i-001-replay
python3 -B scripts/calibrate_b05_mutation.py --verify --out runs/B05i-001-replay
```
