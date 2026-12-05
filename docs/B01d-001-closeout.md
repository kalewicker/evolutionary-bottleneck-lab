# B01d-001 closeout

The [worker and endpoint readiness fixture](../protocols/B01d-001.md) passed. A different binary digest required a replay witness before its fork registration could be created. A behaviorally equivalent wrapper passed that check. A wrapper that changed the metrics stream was rejected. The new worker reproduced all three incoming-segment payload digests for each of the eight nominated E03-B01-002 ancestors.

On identical fixture genomes and seeds, the common challenge produced identical observations for the ordinary, random-block and duplication policies at depths 1, 2 and 4. Independently replayed native draws matched the registered mutation gates and insertion mechanics. The zero-mutation control had only zero-edit draws, and empty native bins reported undefined fractions.

The eight read-only fork-point observations each sampled 16 entities with 64 draws per common depth and 64 unconditional native draws per entity. Across the 8,192 draws per common depth, the retained-gain counts were 15, 9 and 7 at depths 1, 2 and 4. The unconditional native draw counts were:

| Native attempted edits | Draws |
|---:|---:|
| 0 | 7,253 |
| 1 | 897 |
| 2 | 40 |
| 3 | 1 |
| 4 | 1 |

Seven of eight worlds had zero native depth-four draws at the fixed fork-point budget. Native bin counts should accompany any reported fractions. The common depths have fixed denominators and provide the planned comparison across arms. These fork-point observations address measurement feasibility. E04 treatment trajectories still require a separate campaign registration.

All 12 CTest entries passed in Debug, Release and ASan/UBSan on Apple Silicon. Local evidence is under `runs/B01d-001/`. The SHA-256 of `verification.json` is `7608fd5826e9a771f869c39da325724cfcbdf428b7968f78185afd2aeb98b239`.

```sh
python3 -B scripts/check_b01_endpoints.py --binary build/release/ebl \
  --cohort runs/E03-B01-002 --out runs/B01d-001-replay
```
