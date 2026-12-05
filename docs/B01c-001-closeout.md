# B01c-001 closeout

The [treatment readiness fixture](../protocols/B01c-001.md) passed. Across 64 matched pre-birth seeds, random block insertion and duplication agreed on block length, gap, source draw, post-edit mutation RNG state and division cost. All lengths from 2 through 8 occurred. The fixture verified copied content, preservation of instructions outside the insertion, and rejection when the genome cap or available energy blocked a birth. Ordinary insertion still added one instruction.

The unchanged, random-block and duplication branches started from the same tick-128 commit. Each completed 256 ticks over multiple checkpoint segments and matched its direct reference in final state, metrics and event bytes. The sham logged 12 accepted block insertions and the duplication arm logged 11. These counts describe one engineering fixture. Checkpoints persisted treatment and rejected reassignment.

The new worker reproduced all eight nominated ancestors' ordinary tick-1024-to-1280 segments byte for byte, including checkpoints, lifecycle events and metrics. The [cohort](E03-B01-002-closeout.md) remains pinned to its original tick-1280 commits. The next gate is a verified worker transition plus the registered native and common endpoint assays.

All 11 CTest entries passed in Debug, Release, and ASan/UBSan on Apple Silicon. Local verification is under `runs/B01c-001/`. The SHA-256 of `verification.json` is `2b2d9a0ea40748c5224793e2bceac23ba86dfcc3e07583b8ba96579b82c78322`.

```sh
python3 -B scripts/check_b01_treatments.py --binary build/release/ebl \
  --cohort runs/E03-B01-002 --out runs/B01c-001-replay
```
