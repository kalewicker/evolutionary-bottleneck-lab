# E03-B01-002 closeout

The [single-setting ascertainment panel](../protocols/E03-B01-002.md) verified all 24 fresh worlds and 120 checkpoint windows. **Twelve worlds qualified at half nominal mutation pressure.** The preregistered rule nominated the first eight eligible seeds in registration order:

`56003, 56004, 56006, 56007, 56008, 56010, 56012, 56014`

The remaining eligible seeds were `56018, 56020, 56022, 56023`. All 12 eligible tick-1280 checkpoints have distinct SHA-256 digests and saved commit references. The eight nominated checkpoints form the E04 cohort.

Among the 12 ineligible worlds, 10 had at least one assessment window where at least half of structurally valid edits passed faithful reproduction. Three showed a newly observed sentinel after the reference. Those flags overlap in one world. Across all assessment windows, there were 497 retained gains in 277,776 attempts on viable parents with catalogue headroom. These are descriptive arena results. Ascertainment made no treatment assignments.

The registration was committed as `7ef7fae` before execution. The panel recorded 368,640 valid attempts and 92,896,935 arena ticks. Read-only replay of the entity-selection and edit draws verified the raw probe records and all saved decisions. All ten CTest entries passed in Debug, Release, and ASan/UBSan on Apple Silicon.

The local evidence is under `runs/E03-B01-002/`. The SHA-256 of `decisions.json` is `eea51a708096014e6002a6ee9019d539b394e3b291b77be1d1e2be311b9c5d42`. It includes the nominated cohort, every world's eligibility decision and all eligible checkpoint paths and digests.

```sh
python3 -B scripts/e03_b01.py verify --out runs/E03-B01-002
```
