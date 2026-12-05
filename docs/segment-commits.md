# Recoverable run segments

Use Python 3.10 or later on a local filesystem with advisory file locking and hard links. Start pins the configuration text, tick horizon, segment length and exact worker binary digest in the run registration. Each invocation holds a writer lock for that run directory.

```sh
python3 scripts/run_segments.py start --binary build/release/ebl \
  --config configs/fixtures/replication.toml --ticks 512 --segment-ticks 64 \
  --out runs/replication-segmented
python3 scripts/run_segments.py verify --out runs/replication-segmented
python3 scripts/run_segments.py resume --binary build/release/ebl \
  --out runs/replication-segmented
```

The runner saves a tick-zero checkpoint first. Subsequent segments cover `(start_tick, end_tick]`. Each attempt writes its own checkpoint, metrics CSV, and lifecycle JSONL in a new directory under `segments/`. Event records include a schema version, completed tick, zero-based sequence within that tick, event type, entity ID, parent ID, founder ID and cell. Births and deaths are recorded in execution order. The runner reconciles their per-tick counts with the metrics and checks the final metric row against the restored checkpoint.

Each manifest contains the registration digest, preceding manifest digest, range, segment name, payload SHA-256 digests, and terminal metrics. The runner publishes it with one exclusive hard link into `commits/` after all three payloads are available and verified. The manifest is the commit point. Abandoned attempt files are retained locally and ignored by resume and scientific output checks. `verify` reports the visible terminal metrics and number of uncommitted attempts. Recovery rejects a damaged committed payload. Resuming a completed registration returns its report without advancing the world.

This protocol covers process termination on the tested local filesystem. Host power-loss durability requires file and directory sync checks.

## Fork from a published tick

```sh
python3 scripts/run_segments.py fork --binary build/release/ebl \
  --ancestor runs/replication-segmented --at-tick 128 \
  --ticks 512 --segment-ticks 64 --out runs/replication-fork
python3 scripts/run_segments.py resume --binary build/release/ebl \
  --out runs/replication-fork
```

`--ticks` is the destination's absolute terminal tick. Select a published commit and use a fresh destination outside the ancestral run directory. The fork pins the ancestral registration, commit and checkpoint by SHA-256 and records the run location relative to its own directory. It inherits the world and worker binary. Its first commit links to the ancestral commit and stores only new metrics and events after the fork tick.

Verification follows the pinned prefix, including older ancestors for a nested fork. Later segments on an ancestor are outside that verification. Resume fails when a required ancestor is missing or damaged. Preserve the relative layout of the run directories when relocating them. Before its first commit, a registered branch reports the inherited terminal metrics and zero local commits.

## Archived worker handoff

A fork with a different worker digest requires `--verify-worker-transition`. Before creating its destination, the runner replays the ordinary segment ending at the selected commit from the immediately preceding archived checkpoint. The new worker must reproduce all three SHA-256 digests for checkpoint, event and metric bytes. The branch registration pins the source and destination binary digests, the two commit digests and all three payload digests. Branch verification reconciles that receipt with the archived chain. Resume continues to require the destination worker digest.

Use `verify-worker` for the same compatibility replay and receipt without creating a branch:

```sh
python3 scripts/run_segments.py verify-worker --binary build/release/ebl \
  --ancestor runs/replication-segmented --at-tick 128
```

The witness applies to the selected archived segment. It is a finite compatibility check for the handoff.
