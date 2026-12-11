# B05l-001 closeout

**None of the four native populations reached 25 percentage points of processing loss in the full census.** The audit assayed 4,595 living organism observations across all 24 archived checkpoints. Every census reproduced its original 32-organism sample row for row. All living organisms in the mutation-off controls passed both the direct reproduction and raw uptake assays. [Registered census](../protocols/B05l-001.md)

| Layout seed | Census retained / viable at 256 | At 768 | At 1280 | Census decline | Archived sample decline | Fresh sample pass probability |
|---|---:|---:|---:|---:|---:|---:|
| 74001 | 81 / 82 | 210 / 223 | 183 / 218 | 14.84 pp | 6.23 pp | 7.23% |
| 74002 | 63 / 63 | 203 / 216 | 185 / 206 | 10.19 pp | 10.71 pp | 0.74% |
| 74003 | 78 / 78 | 202 / 219 | 169 / 197 | 14.21 pp | 8.70 pp | 5.57% |
| 74004 | 77 / 78 | 204 / 215 | 175 / 217 | 18.07 pp | 26.67 pp | 17.16% |

The registered B05k sample passed in layout 74004. Its census decline was 8.59 points smaller. The probability column uses the exact distribution of independent uniform samples from each layout's saved reference and endpoint populations. Sampling is without replacement within each checkpoint. The calculation includes the directly viable count floor, the reference retention floor and the minimum decline.

At tick 1280 the native populations held 126 directly viable organisms that lacked uptake in both raw arenas. They represented 40 distinct genomes. The two exact deletion genotypes accounted for 29 carriers. Across the full census there were zero directly viable organisms with split raw outcomes.

The protocol and runner were committed as `62d00a5` before probing. The B05k archive passed its read-only audit and the source checkpoints matched their digests after probing. A second calculation independently reproduced every census count and exact sampling probability from the outputs. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

Local evidence is under `runs/B05l-001/`. The SHA-256 of `report.json` is `32c4a40d7385a54a2a1f349ef104324873cb57d6f35ae36ef6c09e44b5fd3681`.

```sh
python3 -B scripts/diagnose_b05_census.py --binary build/release/ebl \
  --archive runs/B05k-001 --out runs/B05l-001-replay
python3 -B scripts/diagnose_b05_census.py --verify \
  --archive runs/B05k-001 --out runs/B05l-001-replay
```
