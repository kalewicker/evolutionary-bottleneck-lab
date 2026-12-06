# B05b-002 closeout

All 12 worlds and 36 observations in the [fixed-lifespan calibration](../protocols/B05b-002.md) verified. All worlds met the reference and endpoint reproduction floor. In the final 256 ticks, each recorded 333–358 births by descendants despite endpoint occupancy of 253–256 organisms on a 256-cell grid. The audit reconciled 15,228 lifespan deaths with the exact recorded birth and expiry ticks across the full trajectories.

**No world met the processing loss criterion.** The largest decline was 22.4 percentage points, below the registered 25-point floor. At the endpoint, 323 of 356 directly viable sampled genomes retained processing capacity in both raw-food arenas.

| Genome maintenance stride | Reference retention | Endpoint retention | Worlds meeting the loss gate |
|---:|---:|---:|---:|
| 0 | 114 / 117 | 110 / 119 | 0/4 |
| 32 | 115 / 116 | 107 / 119 | 0/4 |
| 16 | 114 / 116 | 106 / 118 | 0/4 |

Counts in each row pool the four layout blocks descriptively. The worlds share layout seeds across settings. The lapse in births seen in B05b-001 is resolved under scheduled expiry. The current dispensable path and maintenance settings still leave the calibration below the required loss. A prospective direct-food cost fixture could establish whether a replication-preserving bypass carries a measurable advantage before further ancestor calibration.

The registration was committed as `059f78e` before launch. A read-only audit checked all checkpoint and assay digests, reconstructed expiry events and confirmed each loss decision. The worker reproduced archived processing segments for zero and nonzero maintenance without a lifespan. All 16 CTest entries passed in Debug, Release and ASan/UBSan on Apple Silicon.

Local evidence is under `runs/B05b-002/`. The SHA-256 of `report.json` is `47c295e7f49fdc9cc91b7445092cf83b725c8025e09214f99ee88186c9ea546c`.

```sh
python3 -B scripts/calibrate_b05.py --registration B05b-002 \
  --binary build/release/ebl --out runs/B05b-002-replay
```
