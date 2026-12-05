# E01-002 closeout

The foraging founder passed the off-source newborn fixture. The first unmutated child was born off a source, reached food before copying, and produced an unmutated child of its own. All actions used the same paid VM instructions as the original founder.

All 36 cases in the [registered panel](../protocols/E01-002.md) passed the sustained-reproduction criterion. Energy accounting balanced at every tick. The final live population ranged from 325 to 394 across cases. Each case recorded 929–1,398 births in its final 256 ticks.

| Influx per source per tick | Mutation off | Nominal | Stress |
|---:|---:|---:|---:|
| 8 | 4/4 sustained | 4/4 sustained | 4/4 sustained |
| 16 | 4/4 sustained | 4/4 sustained | 4/4 sustained |
| 32 | 4/4 sustained | 4/4 sustained | 4/4 sustained |

The frozen rule selected **8 quanta per source per tick** as the lowest qualifying influx. This establishes finite-horizon viability for the tested founder, map and seeds. Destructive-variation eligibility remains an E03 measurement after the checkpoint and replay gate.

An independent output check matched all 36 cases to their effective configurations and raw records, verified the registration, binary and source hashes, reconciled the terminal ledgers, and recomputed the candidate selection. One archived original-founder case also reproduced its saved CSV byte for byte. Release and ASan/UBSan passed all four CTest entries on Apple Silicon, including the new newborn regression in the core test executable. The panel executed 40,955,411 VM instructions over 36,864 world ticks. Median wall time per case was 40 ms on this machine.

The JSON registration SHA-256 was `cf3281ef7ccb4002a82d6c97459f91124ddac57d20a044b9cd62d025b4a59eaf`. The local evidence directory `runs/E01-002/` contains the manifest, per-case configuration and output, and consolidated results. The [replay command](../README.md#e01-calibration) uses a fresh results directory.
