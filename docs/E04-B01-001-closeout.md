# E04-B01-001 closeout

All 24 branches and 72 probes in the [matched insertion pilot](../protocols/E04-B01-001.md) verified. Every branch reached tick 2304 with a living population. Block duplication had 14 retained gains from viable parents across 8,192 scheduled endpoint slots, compared with 10 for the length-matched sham and 11 for ordinary mutation.

The preregistered paired duplication-minus-sham estimate was **+0.0488 percentage points**. The descriptive 95% paired bootstrap interval was **0 to +0.0854 percentage points**. Five ancestral blocks favored duplication, one favored the sham, and two tied. The small difference and interval reaching zero leave the benefit uncertain. The observed endpoint difference is also far below the provisional 2-percentage-point effect discussed for E05 planning in the implementation plan.

## Assay results

Each cell below counts qualifying common depth-one gains over 1,024 scheduled endpoint slots. The score requires an arena-viable parent and a viable candidate that retained the parent's functions and gained another.

| Ancestral seed | Ordinary | Random block | Duplication |
|---:|---:|---:|---:|
| 56003 | 2 | 2 | 3 |
| 56004 | 0 | 0 | 1 |
| 56006 | 1 | 1 | 1 |
| 56007 | 1 | 2 | 1 |
| 56008 | 2 | 2 | 3 |
| 56010 | 1 | 0 | 1 |
| 56012 | 0 | 0 | 1 |
| 56014 | 4 | 3 | 3 |
| Total | 11 | 10 | 14 |

The shared common assay gave 15 qualifying successes per arm at the fork. The midpoint counts were 19 for ordinary, 22 for sham, and 21 for duplication. At the endpoint the descriptive duplication-minus-ordinary mean was +0.0366 percentage points, with a bootstrap interval from −0.0122 to +0.0854. Sham-minus-ordinary was −0.0122, with an interval from −0.0488 to +0.0244.

The endpoint catalogue contained uptake among viable sampled parents in all arms. No viable sampled endpoint parent expressed emission in the assay. The absolute gain counts therefore describe accessibility in the two-function arena. Over all sampled parents, the common depth-two gain counts were 8, 5, and 9 for ordinary, sham, and duplication. The depth-four counts were 7, 9, and 11. The unconditional native draws yielded 2, 1, and 3 gains and no depth-four draws at the endpoint. Those native bins have no estimable depth-four fraction at this budget.

## Realized treatments and verification

Random insertion attempted 776 blocks and accepted 770 births with them. Duplication attempted 787 and accepted 779. Unaffordable edits accounted for the 6 and 8 rejections, respectively. The accepted insertions retained 3,858 sham words and 3,964 duplicated words after deletion, with division dissipation of 12,546 and 12,731 energy quanta for those births. The median of the eight endpoint genome-length medians was 26 instructions in each arm. The reported contrasts use eight ancestral blocks as the independent units.

The registration was committed as `619b4d5` before execution. The panel completed 24,576 branch ticks and 294,912 candidate draws under the registered budget. An independent count recomputed the primary successes directly from raw arena trials. Read-only verification checked ancestral pins, worker-transition receipts, committed payloads and the saved analysis. All 13 CTest entries passed in Debug, Release and ASan/UBSan on Apple Silicon.

Local evidence is under `runs/E04-B01-001/`. The SHA-256 of `report.json` is `6b709591161576f9199fb7134ca1bdb7999bdc0ec6cbf3f41b09846bb69405e1`.

```sh
python3 -B scripts/e04_b01.py verify --out runs/E04-B01-001
```
