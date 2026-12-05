# E02b-001 closeout

All nine [registered SIGKILL cases](../protocols/E02b-001.md) recovered to the same tick-384 checkpoint as the uninterrupted C++ run. The recovered runs matched all 384 metrics rows and all 164 ordered lifecycle records byte for byte. Independent lifecycle reconstruction gave 91 births, 73 deaths, and 22 living organisms. Event logging also reproduced the same checkpoint and metrics as execution with logging disabled.

At the interrupted tick-192 segment, failures before manifest publication resumed from tick 128. Failure after publication resumed from tick 192. Recovery also passed before publication of the initial checkpoint and after publication of the final checkpoint. Each unpublished attempt stayed available for inspection. Repeated resume after completion returned the same report. A concurrent writer, a different binary and a corrupted committed event segment were rejected.

Debug, Release and ASan/UBSan each passed six CTest entries on Apple Silicon. The full matrix ran with the Release binary. Local evidence is under `runs/E02b-001/`. The SHA-256 of its verification summary is `bf4e41c82bd749edef30cc2bcb363d8749e7c136258b7402b1e92348bf1b9fd4`. Reproduce it in a fresh directory:

```sh
python3 -B scripts/check_segment_recovery.py --full --binary build/release/ebl \
  --out runs/E02b-001-replay
```
