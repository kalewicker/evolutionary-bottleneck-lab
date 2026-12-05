# B05a-001 closeout

The [paid processing controls](../protocols/B05a-001.md) passed. The processing-enabled founder outproduced its matched mask in all eight raw-food contests, including both founder placements for each of four seed blocks. Its descendants also reproduced in each contest. Direct-food controls exchanged birth counts exactly when founder positions were swapped.

| Resource schedule | Processing-enabled births | Masked births |
|---|---:|---:|
| Raw R1 | 217 | 0 |
| Direct R0 at nominal converted yield | 210 | 210 |
| Direct R0 at offered potential | 210 | 210 |

The raw-food contests recorded 155 enabled births by descendants, 101,524 stage-one batches and 101,412 stage-two batches. The stages produced 202,824 R0 quanta, of which organisms absorbed 201,608. The offer-matched schedules admitted different quantities because of saturation. Separate admission, rejection, stock and absorption records are retained. The independent audit reconciled all channel balances and the combined energy ledger in all 24 contests.

The processing replay produced identical checkpoint, event and metric bytes through the runner and uninterrupted execution. The new worker also reproduced one archived 256-tick ordinary E04 segment and one duplication segment from the first nominated ancestor, covering legacy checkpoint formats 1 and 2. All 15 CTest entries passed in Debug, Release, and ASan/UBSan on Apple Silicon.

This fixture establishes a paid advantage for an authored capability under the raw-food schedule. The next B05 gate is to calibrate loss of discretionary processing under direct food and fix the mixed-food transition and matched sham before assigning population treatments.

Local evidence is under `runs/B05a-001/`. The SHA-256 of `verification.json` is `4bdff60abeb2146d180c38ca3212863a1f9033c3331dcc4e87f76e0dff100a4a`.

```sh
python3 -B scripts/check_b05_processing.py --binary build/release/ebl \
  --fixture build/release/ebl_b05_fixture --out runs/B05a-001-replay
```
