# E03-B01-001 closeout

The [ordinary baseline panel](../protocols/E03-B01-001.md) verified all 24 worlds and all 120 checkpoint windows. All worlds met the sustained reproduction floor. Eight tick-1280 checkpoints qualified individually. The registered gate required eight from one mutation setting, so the panel produced no ready E04 cohort.

| Mutation setting | Eligible worlds | Eligible seeds | Retained gains / headroom attempts in assessment windows |
|---|---:|---|---:|
| Half | 4/8 | 54003, 54004, 54006, 54007 | 174 / 93,408 |
| Nominal | 3/8 | 54010, 54015, 54016 | 134 / 90,000 |
| Double | 1/8 | 54024 | 119 / 80,640 |

Low observed retained-gain fractions alone would have cleared the frequency cutoff in every assessment window. Thirteen worlds had at least one assessment window where at least half of structurally valid edits passed faithful reproduction. Seven double-rate worlds fell below the viable-parent sampling floor in at least one window. Three worlds showed a newly observed sentinel after the reference, and one double-rate world exhausted the catalogue at the reference. These flags can overlap. The measurements apply to uptake and emission in the registered arenas. The eight independent worlds per setting support descriptive counts. Windows and edits are repeated observations.

The registration was committed as `768a723` before execution. The panel used all 368,640 scheduled edit attempts and 94,292,437 arena ticks. A read-only verification pass decoded each sampled checkpoint, replayed the entity and edit draws, recomputed classifications and compared the result with the saved decisions. The gate also passed synthetic boundary checks, and all ten CTest entries passed in Debug, Release, and ASan/UBSan on Apple Silicon.

Local raw evidence and candidate checkpoint hashes are under `runs/E03-B01-001/`. The SHA-256 of `decisions.json` was `76431bb980c436d33022d09891f0ad32c66481815acb8d6f2e9e3177e412fecb`. Inspection uses the saved registration and records:

```sh
python3 -B scripts/e03_b01.py verify --out runs/E03-B01-001
```
