# E01-001 closeout

All 36 cases completed and passed the energy, influx and population ledger checks. The viability gate selected no candidate for E03. Across the panel, 11 cases went extinct, 21 survived without establishing a second generation of births, and four met the sustained criterion. All four sustained cases had mutation enabled.

| Influx per source per tick | Mutation | Sustained | Extinct | Non-established |
|---:|---|---:|---:|---:|
| 8 | Off | 0/4 | 4 | 0 |
| 8 | Nominal | 0/4 | 3 | 1 |
| 8 | Stress | 0/4 | 4 | 0 |
| 16 | Off | 0/4 | 0 | 4 |
| 16 | Nominal | 1/4 | 0 | 3 |
| 16 | Stress | 1/4 | 0 | 3 |
| 32 | Off | 0/4 | 0 | 4 |
| 32 | Nominal | 1/4 | 0 | 3 |
| 32 | Stress | 1/4 | 0 | 3 |

## Why recurring births did not qualify

At influx 16 and 32, each mutation-off world continued to produce 16–40 births in the final 256 ticks. Those births came from founders. The multigeneration requirement distinguished repeated offspring production from replacement of the parent generation.

A read-only observer replayed all eight mutation-off cases at those two influxes and reproduced the registered birth, death, population, instruction and stored-energy totals. Of the 900 newborns across the eight replays, zero were born on a source, seen on a source, or observed away from their birth cell at a tick boundary. The spacing puts a non-source cell at each cardinal neighbor of a source. The authored founder attempts movement only after completing the copy loop and attempting division. On this map, raising influx from 16 to 32 increased the supply at existing sources without changing the mutation-off birth, death or instruction totals.

An off-source newborn fixture should require the authored program to find food before copying and then produce a viable child. Use a separately registered calibration to evaluate a revised founder while retaining the current energy rules and recording occupancy effects.

## Verification and evidence

The registration fixed the factors, horizon, outcome categories and selection rule. Its JSON SHA-256 was `9ed20cb82c93ff54e251715929a97363f57ba644952b591b83ea4e3f587ddaff`. The campaign recorded 36,864 world ticks and 736,413 VM instructions under Apple Clang 17 on arm64. Median case wall time was 4.7 ms. These timings describe the sparse, mostly low-population calibration.

A separate check reconciled every assigned case with its raw output and effective config, verified the binary and source hashes, and recomputed terminal ledger identities and the candidate gate. Release and ASan/UBSan each passed all four existing tests. The local evidence directory `runs/E01-001/` contains the manifest, all 36 result rows, and the placement observer's source and observations. The [replay command](../README.md#e01-calibration) uses a fresh results directory.
