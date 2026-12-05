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

This protocol covers process termination on the tested local filesystem. Host power-loss durability requires file and directory sync checks. Branches with a common ancestral manifest and their own registrations require campaign-layer integration.
