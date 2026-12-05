# B01b-001 closeout

All 16 windows of the [population calibration](../protocols/B01b-001.md) verified against committed checkpoints. The assay sampled 256 living entities and completed 12,288 scheduled edit attempts. The four worlds recorded births in every window.

Of the 256 sampled entities, 242 were viable in both arenas and had one available catalogue entry. The 14 others failed the arena viability criterion. No viable sampled parent exhausted the catalogue. Uptake was the only entry expressed by viable sampled parents in each window. The challenge found 20 viable uptake-retaining emission gains in 11,616 attempts on viable parents with headroom, a descriptive fraction of 0.17%.

| World seed | Attempts with viable parent and headroom | Viable edits | Retained gains | Windows with zero gains |
|---:|---:|---:|---:|---:|
| 52001 | 2,832 | 1,376 | 4 | 1 |
| 52002 | 2,928 | 1,452 | 6 | 0 |
| 52003 | 2,928 | 1,456 | 4 | 1 |
| 52004 | 2,928 | 1,427 | 6 | 1 |

Fourteen retained gains came from insertions and six from substitutions. Three windows yielded zero gains despite having headroom. Every world yielded at least one gain over its four windows. Treat the four worlds as the independent units. The per-window samples include repeat genotypes, and the result refers to isolated uptake and emission under the supplied arena. E03 must still specify population-level novelty, persistence and eligibility before selecting ancestors.

The audit independently decoded entity IDs and genomes from checkpoints, replayed the draw schedule, and recomputed every score. It verified the 16 source hashes before and after probing. Across windows the arena work total was 3,086,478 ticks. All nine CTest entries passed in Debug, Release, and ASan/UBSan on Apple Silicon.

Local evidence is under `runs/B01b-001/`. The saved `windows.json` SHA-256 is `0f009adfbf48aaad053094e7ec706cc1fe94f4b61a4eb15f154eb5f0190a633a`. The [replay command](b01-accessibility.md#population-calibration) uses a fresh output directory.
