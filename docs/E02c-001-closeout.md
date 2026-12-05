# E02c-001 closeout

The [shared ancestry fixture](../protocols/E02c-001.md) passed. Both sibling forks began at the same verified tick-128 commit and ran to tick 384 with different segment lengths. Each reproduced the byte-identical final checkpoint, 256 metrics rows, and 149 ordered lifecycle events of the uninterrupted reference. A nested fork at tick 192 reproduced the final checkpoint, 192 metrics rows, and 122 events.

The killed sibling exposed tick 128, zero local commits, and one unpublished attempt before resume. Recovery reached the reference result and preserved the unpublished attempt. Snapshot comparisons found byte-identical ancestor and sibling files before and after the other branches ran.

The verifier rejected a request to fork at an unpublished tick. A relocated copy of the directory hierarchy verified successfully. Corrupting a later ancestral segment left pinned-prefix verification successful. Corrupting a pinned segment caused the nested branch to reject resume without writing local data.

All seven CTest entries passed in Debug, Release, and ASan/UBSan on Apple Silicon. Local evidence is under `runs/E02c-001/`. The verification summary SHA-256 is `f1a5bb8144194a45b97fe8794b61841a182e25e56e7605d0f0326bcf30081184`. To reproduce it in a fresh directory:

```sh
python3 -B scripts/check_branch_ancestry.py --binary build/release/ebl \
  --out runs/E02c-001-replay
```
