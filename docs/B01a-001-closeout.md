# B01a-001 closeout

The [finite accessibility controls](../protocols/B01a-001.md) passed. The verifier independently reconstructed each edit inventory and all summary counts from raw trial observations.

| Control | Headroom | Tested | Viable | Viable and retained | Viable, retained and gained |
|---|---:|---:|---:|---:|---:|
| Accessible | 1 | 62 | 27 | 27 | 5 |
| Catalogue exhausted | 0 | 62 | 27 | 24 | 0 |

The matched NOP-to-EMIT replacement preserved uptake and faithful reproduction and added emission in both arenas. The reverse replacement removed emission and preserved uptake and reproduction. The self-jump failed viability, and an EMIT instruction executed with a zero amount gained no sentinel. The exhausted control retained headroom zero despite 27 viable edits.

The probe also evaluated an entity loaded from the tick-8 replication checkpoint. Its 64-tick continuations before and after probing matched in final state bytes and all metrics rows. The absent-entity test failed as specified.

All eight CTest entries passed in Debug, Release, and ASan/UBSan on Apple Silicon. The local evidence is under `runs/B01a-001/`. The verification summary SHA-256 is `d68ba2e55915ec87eca9f96cb021d6ef7ef623c6d042e4de946626d55fb44dac`. To reproduce it in a fresh directory:

```sh
python3 -B scripts/check_b01_accessibility.py --binary build/release/ebl \
  --out runs/B01a-001-replay
```
