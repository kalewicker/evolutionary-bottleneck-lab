# B05h-001 closeout

**The bypass stayed ahead after 512 ticks at the final mixed ration.** The [registered diagnosis](../protocols/B05h-001.md) continued all 48 staged branches from tick 640 through tick 896. In the added 256-tick window, the processor's share against the bypass rose by 5.75–10.10 percentage points across the four layouts. It reached 40.4–47.4%, below both a majority and the registered 55% floor in every block.

| Layout seed | Added-window processor / bypass births | First-window processor share | Added-window processor share | Added-window mixed minus yield sham |
|---|---:|---:|---:|---:|
| 71001 | 285 / 316 | 37.3% | 47.4% | +5.51 pp |
| 71002 | 255 / 376 | 33.2% | 40.4% | +5.37 pp |
| 71003 | 281 / 352 | 38.6% | 44.4% | +5.32 pp |
| 71004 | 258 / 343 | 36.7% | 42.9% | +6.21 pp |
| Total | 1,079 / 1,387 | 36.4% | 43.8% | +5.59 pp |

The pooled row describes the eight mixed bypass placements. Both lineages cleared the descendant reproduction floor in every placement. The processor still had fewer births per activation than the bypass in all four mixed-food blocks. Pooled over the added window, they produced 6.75 and 7.35 births per 1,000 activations, respectively. The corresponding first-window rates were 7.32 and 8.49. The gap narrowed while both lineages' rates fell.

All remaining controls passed in the added window. The processor produced 1,079 births against the bypass on mixed food versus 449 with the same direct supply and zero raw input. Against the cost-matched mask, the processor led 1,184 to 461 on mixed food. The fixed and nominal-yield controls each had 845 processor and 1,369 bypass births. Matching the static fixture's duration on the final ration left the staged result below the registered floor. The effects of inherited resource stocks, demography and spatial state remain unresolved.

The protocol and runner were committed as `cf9504b` before launch. The worker matched the B05g-001 binary hash. Each continuation and its archived prefix matched an uninterrupted 512-tick resume byte for byte in final state, events and metrics. A read-only audit reproduced the verdicts. A separate calculation from event lifetimes matched births and activations in both windows for all 48 branches. All 17 CTest entries passed in Debug, Release and ASan/UBSan.

Local evidence is under `runs/B05h-001/`. The SHA-256 of `report.json` is `de0d044d8becef2d8766e43c7dc7f42256c2d2b111acdbe246961a55e951df42`.

```sh
python3 -B scripts/diagnose_b05_delay.py --binary build/release/ebl \
  --archive runs/B05g-001 --out runs/B05h-001-replay
python3 -B scripts/diagnose_b05_delay.py --verify \
  --archive runs/B05g-001 --out runs/B05h-001-replay
```
