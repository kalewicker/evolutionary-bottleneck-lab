#!/usr/bin/env python3
"""Run or verify one checkpointed ecology with atomic segment commits."""

import argparse
from collections import Counter
from contextlib import contextmanager
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

FILES = ("checkpoint.state", "events.jsonl", "metrics.csv")
METRICS = (
    "tick live births deaths division_attempts activations instructions invalid_edits "
    "unaffordable_edits initial admitted rejected dissipated stored"
).split()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def staged_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")


@contextmanager
def exclusive(root):
    # Keep this inode for the life of the run. Closing the fd releases the lock.
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def observation(row):
    require(set(row) == set(METRICS) and None not in row.values(), "invalid metric row")
    values = {key: int(row[key]) for key in METRICS}
    require(min(values.values()) >= 0, "negative metric value")
    require(values["initial"] + values["admitted"] ==
            values["stored"] + values["dissipated"], "invalid energy ledger")
    return values


def event_records(stream):
    fields = {"schema", "tick", "sequence", "type", "entity", "parent", "founder", "cell"}
    for line in stream:
        record = json.loads(line)
        require(isinstance(record, dict) and set(record) == fields, "invalid event record")
        require(all(type(record[name]) is int for name in fields - {"type"}), "invalid event field")
        yield record


def read_segment(folder, start, end, previous):
    with (folder / "metrics.csv").open(newline="") as metrics, (folder / "events.jsonl").open() as events:
        rows = csv.DictReader(metrics)
        require(rows.fieldnames == METRICS, "invalid metric header")
        records = event_records(events)
        current = next(records, None)
        last = previous
        for tick in range(start + 1, end + 1):
            row = next(rows, None)
            require(row is not None, f"missing metrics at tick {tick}")
            values = observation(row)
            require(values["tick"] == tick, f"metrics disagree with range at tick {tick}")
            counts = Counter()
            sequence = 0
            while current is not None and current["tick"] == tick:
                require(current["schema"] == 1 and current["sequence"] == sequence and
                        current["type"] in ("birth", "death"), f"invalid event at tick {tick}")
                require(current["entity"] > current["parent"] >= 0 and
                        0 < current["founder"] <= current["entity"] and current["cell"] >= 0,
                        f"invalid event entity at tick {tick}")
                counts[current["type"]] += 1
                sequence += 1
                current = next(records, None)
            for event_type in ("birth", "death"):
                field = event_type + "s"
                require(values[field] - last[field] == counts[event_type],
                        f"{field} disagree with events at tick {tick}")
            require(values["live"] == last["live"] + counts["birth"] - counts["death"],
                    f"population balance failed at tick {tick}")
            last = values
        require(current is None and next(rows, None) is None, "payload exceeds committed tick range")
        return last


def inspect(binary, checkpoint):
    result = subprocess.run([binary, "inspect", "--checkpoint", checkpoint],
                            check=True, capture_output=True, text=True)
    row, = csv.DictReader(result.stdout.splitlines())
    return observation(row)


def boundary(registration, previous):
    if previous is None:
        return 0, 0
    start = previous["end_tick"]
    return start, min(start + registration["segment_ticks"], registration["ticks"])


def registration_at(root):
    path = root / "run.json"
    registration = read_json(path)
    require(registration["schema"] == 1 and
            1 <= registration["segment_ticks"] <= registration["ticks"] <= 100_000,
            "invalid run registration")
    return registration, sha256(path)


def verified_chain(root, registration, run_hash):
    previous = None
    parent_hash = None
    chain = []
    for path in sorted((root / "commits").iterdir()):
        commit = read_json(path)
        start, end = boundary(registration, previous)
        require(previous is None or start < end, "commit after end of run")
        require(path.name == f"{end:020d}.json" and commit["schema"] == 1 and
                commit["start_tick"] == start and commit["end_tick"] == end and
                commit["run_sha256"] == run_hash and commit["previous_sha256"] == parent_hash,
                f"broken commit chain at {path.name}")
        segment = commit["segment"]
        require(re.fullmatch(r"attempt-[A-Za-z0-9_-]+", segment), "invalid segment path")
        folder = root / "segments" / segment
        require(set(commit["sha256"]) == set(FILES), "incomplete commit file inventory")
        for name in FILES:
            require(sha256(folder / name) == commit["sha256"][name],
                    f"committed file hash mismatch: {segment}/{name}")
        terminal = observation(commit["terminal_metrics"])
        require(terminal["tick"] == end, "checkpoint observation disagrees with commit tick")
        if previous is None:
            require(terminal["births"] == terminal["deaths"] == 0 and terminal["live"] > 0,
                    "invalid initial population")
            base = terminal
        else:
            base = previous["terminal_metrics"]
        require(read_segment(folder, start, end, base) == terminal,
                "checkpoint observation disagrees with segment end")
        previous = commit
        parent_hash = sha256(path)
        chain.append(commit)
    return chain, parent_hash


def commit_segment(root, binary, registration, run_hash, previous, parent_hash, stage):
    start, end = boundary(registration, previous)
    folder = Path(tempfile.mkdtemp(prefix="attempt-", dir=root / "segments"))
    stage("attempt_reserved", end)
    if previous is None:
        config = folder / "config.toml"
        config.write_text(registration["config"], encoding="utf-8")
        args = ["checkpoint", "--config", config, "--out", folder / FILES[0], "--ticks", "0"]
    else:
        parent = root / "segments" / previous["segment"] / FILES[0]
        args = ["resume", "--checkpoint", parent, "--ticks", str(end - start),
                "--out", folder / FILES[0]]
    args += ["--events", folder / FILES[1]]
    with (folder / FILES[2]).open("xb") as metrics, (folder / "worker.stderr").open("xb") as errors:
        subprocess.run([binary, *args], check=True, stdout=metrics, stderr=errors)
    stage("worker_finished", end)

    terminal = inspect(binary, folder / FILES[0])
    base = previous["terminal_metrics"] if previous is not None else terminal
    require(terminal["tick"] == end and read_segment(folder, start, end, base) == terminal,
            "worker outputs disagree with scheduled segment")
    hashes = {}
    for name, step in zip(FILES, ("checkpoint_verified", "events_verified", "metrics_verified")):
        hashes[name] = sha256(folder / name)
        stage(step, end)
    commit = {
        "schema": 1, "run_sha256": run_hash, "previous_sha256": parent_hash,
        "start_tick": start, "end_tick": end, "segment": folder.name,
        "sha256": hashes, "terminal_metrics": terminal,
    }
    draft = folder / "commit.json"
    target = root / "commits" / f"{end:020d}.json"
    staged_json(draft, commit)
    stage("manifest_staged", end)
    os.link(draft, target)
    stage("manifest_published", end)
    return commit, sha256(target)


def run_status(root, registration, chain):
    used = {commit["segment"] for commit in chain}
    saved = set(path.name for path in (root / "segments").iterdir())
    last = chain[-1]["terminal_metrics"] if chain else None
    return {
        "complete": last is not None and last["tick"] == registration["ticks"],
        "target_tick": registration["ticks"], "commits": len(chain),
        "uncommitted_attempts": len(saved - used), "terminal_metrics": last,
    }


def continue_run(root, binary, registration, run_hash, stage):
    require(sha256(binary) == registration["binary_sha256"], "worker binary differs from registration")
    chain, parent_hash = verified_chain(root, registration, run_hash)
    while not chain or chain[-1]["end_tick"] < registration["ticks"]:
        commit, parent_hash = commit_segment(root, binary, registration, run_hash,
                                             chain[-1] if chain else None, parent_hash, stage)
        chain.append(commit)
    return run_status(root, registration, chain)


def ignore_stage(name, end):
    pass


def start(root, binary, config, ticks, segment_ticks, stage=ignore_stage):
    require(1 <= segment_ticks <= ticks <= 100_000, "require 1 <= segment ticks <= ticks <= 100000")
    registration = {
        "schema": 1, "ticks": ticks, "segment_ticks": segment_ticks,
        "binary_sha256": sha256(binary), "config": config.read_text(encoding="utf-8"),
    }
    root.mkdir(parents=True)
    with exclusive(root):
        (root / "segments").mkdir()
        (root / "commits").mkdir()
        draft = root / ".registration.json"
        staged_json(draft, registration)
        os.link(draft, root / "run.json")
        return continue_run(root, binary, registration, sha256(root / "run.json"), stage)


def resume(root, binary, stage=ignore_stage):
    with exclusive(root):
        registration, run_hash = registration_at(root)
        return continue_run(root, binary, registration, run_hash, stage)


def verify(root):
    with exclusive(root):
        registration, run_hash = registration_at(root)
        chain, _ = verified_chain(root, registration, run_hash)
        return run_status(root, registration, chain)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    fresh = actions.add_parser("start")
    fresh.add_argument("--config", type=Path, required=True)
    fresh.add_argument("--ticks", type=int, required=True)
    fresh.add_argument("--segment-ticks", type=int, required=True)
    existing = actions.add_parser("resume")
    check = actions.add_parser("verify")
    for action in (fresh, existing, check):
        action.add_argument("--out", type=Path, required=True)
    for action in (fresh, existing):
        action.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    try:
        root = args.out.resolve()
        if args.command == "start":
            result = start(root, args.binary.resolve(), args.config, args.ticks, args.segment_ticks)
        elif args.command == "resume":
            result = resume(root, args.binary.resolve())
        else:
            result = verify(root)
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(2, f"run_segments: {error}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
