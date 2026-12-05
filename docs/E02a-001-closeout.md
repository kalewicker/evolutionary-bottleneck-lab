# E02a-001 closeout

The [checkpoint replay panel](../protocols/E02a-001.md) passed all eight cases. At tick 257, a zero-tick restore and resave reproduced each parent checkpoint byte for byte. Running another 10,000 ticks in a new process reproduced each uninterrupted final checkpoint and all 80,000 continuation metrics rows. Each trajectory retained a living population and produced births. Final populations ranged from 12 to 21. The verifier checked CRC-32 using zlib and reconciled cumulative energy and population independently of the simulator.

Corrupt, truncated, incompatible and semantically invalid checkpoints failed before a continuation was published. The concurrent writer fixture published exactly one complete checkpoint. The C++ fixture also covered a live return frame, allocated memory and a partially filled offspring buffer.

Debug, Release and ASan/UBSan each passed five CTest entries on Apple Silicon. Debug and ASan/UBSan also loaded all eight archived Release parents and reproduced the first 32 Release metrics rows per seed. Their checkpoint bytes after those 32 steps matched each other. The panel's [replay command](../README.md#checkpoint-replay) writes to a fresh directory. Local raw evidence is under `runs/E02a-001/`. Its `verification.json` has SHA-256 `a9103ae1b4edbd3cb4908c2d85670ce8985392541d5630b19a9f01dca0eeadd3`.

The remaining M2 integration gate is a commit manifest for checkpoint, event and metric segments, with forced process termination around publication. Per-tick CSV in this panel is a replay observation stream. Campaign-level crash recovery and Linux replay remain to be verified.
