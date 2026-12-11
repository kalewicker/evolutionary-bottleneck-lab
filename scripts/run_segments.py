#!/usr/bin/env python3
"""Run or verify one checkpointed ecology with atomic segment commits."""

import argparse
from collections import Counter
from contextlib import contextmanager
import csv
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

FILES = ("checkpoint.state", "events.jsonl", "metrics.csv")
POLICIES = {1: "random-block", 2: "duplication"}
METRICS = (
    "tick live births deaths division_attempts activations instructions invalid_edits "
    "unaffordable_edits initial admitted rejected dissipated stored"
).split()


@dataclass(frozen=True)
class Commit:
    manifest: dict
    digest: str
    folder: Path

    @property
    def checkpoint(self):
        return self.folder / FILES[0]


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


def event_records(stream, *, birth_genomes=False):
    fields = {"schema", "tick", "sequence", "type", "entity", "parent", "founder", "cell"}
    edit_fields = {"policy", "outcome", "before", "length", "gap", "source", "retained", "final_length", "paid"}
    for line in stream:
        record = json.loads(line)
        kind = record.get("type") if isinstance(record, dict) else None
        expected = fields | edit_fields if kind == "block_insertion" else fields
        if kind == "birth" and birth_genomes:
            expected = expected | {"genome"}
            genome = record.get("genome")
            require(type(genome) is str and 32 <= len(genome) <= 8192 and len(genome) % 8 == 0 and
                    re.fullmatch(r"[0-9a-f]+", genome), "invalid birth genome")
        if kind == "death" and "cause" in record:
            require(record["cause"] == "lifespan", "unknown death cause")
            expected = expected | {"cause"}
        require(kind in ("birth", "death", "block_insertion") and set(record) == expected,
                "invalid event record")
        require(all(type(record[name]) is int for name in expected - {"type", "policy", "outcome", "cause", "genome"}),
                "invalid event field")
        yield record


def read_insertion(event, policy):
    before, length, final = (event[key] for key in ("before", "length", "final_length"))
    outcome = event["outcome"]
    require(policy != "ordinary" and event["policy"] == policy and
            event["entity"] == 0 and event["parent"] >= event["founder"] > 0 and
            4 <= before <= 1024 and 2 <= length <= min(before, 8) and 0 <= event["gap"] <= before and
            0 <= event["source"] <= before - length and before + length - 1 <= final <= before + length and
            final - before <= event["retained"] <= length and
            outcome in ("born", "invalid_length", "unaffordable") and
            event["paid"] == (8 + (final + 3) // 4 if outcome == "born" else 0),
            "invalid block insertion observation")
    return outcome


def read_segment(folder, start, end, previous, policy, *, birth_genomes=False):
    with (folder / "metrics.csv").open(newline="") as metrics, (folder / "events.jsonl").open() as events:
        rows = csv.DictReader(metrics)
        require(rows.fieldnames == METRICS, "invalid metric header")
        records = event_records(events, birth_genomes=birth_genomes)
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
                require(current["schema"] == 1 and current["sequence"] == sequence and current["cell"] >= 0,
                        f"invalid event at tick {tick}")
                if current["type"] == "block_insertion":
                    edit = current
                    outcome = read_insertion(edit, policy)
                    counts[outcome] += 1
                    sequence += 1
                    current = next(records, None)
                    if outcome != "born":
                        continue
                    require(current is not None and current["schema"] == 1 and current["tick"] == tick and
                            current["sequence"] == sequence and current["type"] == "birth" and
                            all(current[key] == edit[key] for key in ("parent", "founder", "cell")),
                            f"accepted insertion lacks its birth at tick {tick}")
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
            for outcome, metric in (("invalid_length", "invalid_edits"), ("unaffordable", "unaffordable_edits")):
                require(counts[outcome] <= values[metric] - last[metric],
                        f"{metric} disagree with insertion events at tick {tick}")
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
    ancestor = registration.get("ancestor")
    start = ancestor["tick"] if ancestor is not None else 0
    require(registration["schema"] == 1 and 0 <= start < registration["ticks"] <= 100_000 and
            1 <= registration["segment_ticks"] <= registration["ticks"] - start,
            "invalid run registration")
    require(registration.get("insertion_policy", "ordinary") in ("ordinary", *POLICIES.values()),
            "invalid registered insertion policy")
    return registration, sha256(path)


def checkpoint_policy(path):
    with path.open("rb") as stream:
        magic, version, vm = struct.unpack("<8sII", stream.read(16))
        require(magic == b"EBLSTATE" and version in (1, 2, 3, 4, 5) and vm == 1,
                "unexpected checkpoint format")
        if version == 1:
            return "ordinary"
        stream.seek(-8, os.SEEK_END)
        value, = struct.unpack("<I", stream.read(4))
        if version in (3, 4, 5) and value == 0:
            return "ordinary"
        require(value in POLICIES, "invalid treatment checkpoint policy")
        return POLICIES[value]


def transition_fields(chain, old_worker, new_worker):
    require(len(chain) >= 2, "worker transition requires an archived segment and its preceding commit")
    previous, anchor = chain[-2:]
    require(checkpoint_policy(previous.checkpoint) == checkpoint_policy(anchor.checkpoint) == "ordinary",
            "worker transition requires an ordinary archived segment")
    return {
        "source_binary_sha256": old_worker, "destination_binary_sha256": new_worker,
        "previous_commit_sha256": previous.digest, "anchor_commit_sha256": anchor.digest,
        "payload_sha256": anchor.manifest["sha256"],
    }


def replay_transition(binary, chain, old_worker, new_worker):
    receipt = transition_fields(chain, old_worker, new_worker)
    previous, anchor = chain[-2:]
    ticks = anchor.manifest["end_tick"] - previous.manifest["end_tick"]
    with tempfile.TemporaryDirectory(prefix="ebl-worker-transition-") as directory:
        folder = Path(directory)
        with (folder / FILES[2]).open("xb") as metrics:
            subprocess.run([binary, "resume", "--checkpoint", previous.checkpoint,
                            "--ticks", str(ticks), "--out", folder / FILES[0],
                            "--events", folder / FILES[1]], check=True, stdout=metrics)
        observed = {name: sha256(folder / name) for name in FILES}
    require(observed == receipt["payload_sha256"] and sha256(binary) == new_worker,
            "worker transition replay differs from the pinned segment or binary")
    return receipt


def verify_worker(binary, ancestor, at_tick):
    registration, digest = registration_at(ancestor)
    chain, _ = verified_chain(ancestor, registration, digest, through=at_tick)
    return replay_transition(binary, chain, registration["binary_sha256"], sha256(binary))


def verified_ancestor(root, registration, lineage):
    pinned = registration.get("ancestor")
    if pinned is None:
        return None
    source = Path(pinned["run"])
    require(not source.is_absolute(), "ancestral run locator must be relative")
    source = (root / source).resolve()
    ancestor_registration, ancestor_hash = registration_at(source)
    require(ancestor_hash == pinned["run_sha256"], "ancestral registration digest mismatch")
    old_worker, worker = ancestor_registration["binary_sha256"], registration["binary_sha256"]
    chain, _ = verified_chain(source, ancestor_registration, ancestor_hash,
                              through=pinned["tick"], lineage=lineage)
    anchor = chain[-1]
    require(anchor.digest == pinned["commit_sha256"] and
            anchor.manifest["sha256"][FILES[0]] == pinned["checkpoint_sha256"],
            "ancestral commit or checkpoint digest mismatch")
    receipt = pinned.get("worker_transition")
    if old_worker != worker:
        require(receipt is not None and receipt == transition_fields(chain, old_worker, worker),
                "ancestral worker transition receipt mismatch")
    else:
        require(receipt is None, "unexpected worker transition for matching binaries")
    return anchor


def verified_chain(root, registration, run_hash, *, through=None, lineage=frozenset()):
    require(root not in lineage, "cyclic run ancestry")
    anchor = verified_ancestor(root, registration, lineage | {root})
    previous = anchor.manifest if anchor is not None else None
    parent_hash = anchor.digest if anchor is not None else None
    chain = []
    for path in sorted((root / "commits").iterdir()):
        if through is not None and path.name > f"{through:020d}.json":
            break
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
        policy = registration.get("insertion_policy", "ordinary")
        require(checkpoint_policy(folder / FILES[0]) == policy and
                read_segment(folder, start, end, base, policy) == terminal,
                "checkpoint observation disagrees with segment end")
        previous = commit
        parent_hash = sha256(path)
        chain.append(Commit(commit, parent_hash, folder))
        if end == through:
            break
    if through is not None:
        require(chain and chain[-1].manifest["end_tick"] == through,
                f"no published ancestral commit at tick {through}")
    return chain, anchor


def commit_segment(root, binary, registration, run_hash, previous, stage):
    start, end = boundary(registration, previous.manifest if previous is not None else None)
    policy = registration.get("insertion_policy", "ordinary")
    folder = Path(tempfile.mkdtemp(prefix="attempt-", dir=root / "segments"))
    stage("attempt_reserved", end)
    if previous is None:
        config = folder / "config.toml"
        config.write_text(registration["config"], encoding="utf-8")
        args = ["checkpoint", "--config", config, "--out", folder / FILES[0], "--ticks", "0"]
    else:
        args = ["resume", "--checkpoint", previous.checkpoint, "--ticks", str(end - start),
                "--out", folder / FILES[0]]
        if checkpoint_policy(previous.checkpoint) != policy:
            args += ["--insertion-policy", policy]
    args += ["--events", folder / FILES[1]]
    with (folder / FILES[2]).open("xb") as metrics, (folder / "worker.stderr").open("xb") as errors:
        subprocess.run([binary, *args], check=True, stdout=metrics, stderr=errors)
    stage("worker_finished", end)

    terminal = inspect(binary, folder / FILES[0])
    base = previous.manifest["terminal_metrics"] if previous is not None else terminal
    require(terminal["tick"] == end and checkpoint_policy(folder / FILES[0]) == policy and
            read_segment(folder, start, end, base, policy) == terminal,
            "worker outputs disagree with scheduled segment")
    hashes = {}
    for name, step in zip(FILES, ("checkpoint_verified", "events_verified", "metrics_verified")):
        hashes[name] = sha256(folder / name)
        stage(step, end)
    commit = {
        "schema": 1, "run_sha256": run_hash,
        "previous_sha256": previous.digest if previous is not None else None,
        "start_tick": start, "end_tick": end, "segment": folder.name,
        "sha256": hashes, "terminal_metrics": terminal,
    }
    draft = folder / "commit.json"
    target = root / "commits" / f"{end:020d}.json"
    staged_json(draft, commit)
    stage("manifest_staged", end)
    os.link(draft, target)
    stage("manifest_published", end)
    return Commit(commit, sha256(target), folder)


def run_status(root, registration, chain, anchor):
    used = {commit.folder.name for commit in chain}
    saved = set(path.name for path in (root / "segments").iterdir())
    head = chain[-1] if chain else anchor
    last = head.manifest["terminal_metrics"] if head is not None else None
    status = {
        "complete": last is not None and last["tick"] == registration["ticks"],
        "target_tick": registration["ticks"], "commits": len(chain),
        "uncommitted_attempts": len(saved - used), "terminal_metrics": last,
    }
    if anchor is not None:
        status["fork_tick"] = anchor.manifest["end_tick"]
        status["ancestor_commit_sha256"] = anchor.digest
    return status


def continue_run(root, binary, registration, run_hash, stage):
    require(sha256(binary) == registration["binary_sha256"], "worker binary differs from registration")
    chain, anchor = verified_chain(root, registration, run_hash)
    head = chain[-1] if chain else anchor
    while head is None or head.manifest["end_tick"] < registration["ticks"]:
        head = commit_segment(root, binary, registration, run_hash, head, stage)
        chain.append(head)
    return run_status(root, registration, chain, anchor)


def ignore_stage(name, end):
    pass


def start(root, binary, config, ticks, segment_ticks, stage=ignore_stage):
    require(1 <= segment_ticks <= ticks <= 100_000, "require 1 <= segment ticks <= ticks <= 100000")
    registration = {
        "schema": 1, "ticks": ticks, "segment_ticks": segment_ticks,
        "binary_sha256": sha256(binary), "config": config.read_text(encoding="utf-8"),
    }
    return start_registered(root, binary, registration, stage)


def fork(root, binary, ancestor, at_tick, ticks, segment_ticks, stage=ignore_stage, *,
         insertion_policy=None, verify_worker_transition=False):
    require(0 <= at_tick < ticks <= 100_000 and 1 <= segment_ticks <= ticks - at_tick,
            "require a positive branch interval within the target horizon")
    root, ancestor = root.resolve(), ancestor.resolve()
    require(root != ancestor and ancestor not in root.parents,
            "branch directory must be outside the ancestral run directory")
    source_registration, run_hash = registration_at(ancestor)
    worker_hash = sha256(binary)
    old_worker = source_registration["binary_sha256"]
    require(worker_hash == old_worker or verify_worker_transition,
            "worker binary differs from ancestral registration")
    chain, _ = verified_chain(ancestor, source_registration, run_hash, through=at_tick)
    anchor = chain[-1]
    source_policy = checkpoint_policy(anchor.checkpoint)
    if insertion_policy is not None:
        require(source_policy == "ordinary" and insertion_policy in POLICIES.values(),
                "insertion treatment requires an ordinary ancestor")
    registration = {
        "schema": 1, "ticks": ticks, "segment_ticks": segment_ticks, "binary_sha256": worker_hash,
        "ancestor": {
            "run": os.path.relpath(ancestor, root), "tick": at_tick, "run_sha256": run_hash,
            "commit_sha256": anchor.digest, "checkpoint_sha256": anchor.manifest["sha256"][FILES[0]],
        },
    }
    if worker_hash != old_worker:
        registration["ancestor"]["worker_transition"] = replay_transition(binary, chain, old_worker, worker_hash)
    policy = insertion_policy or source_policy
    if policy != "ordinary":
        registration["insertion_policy"] = policy
    return start_registered(root, binary, registration, stage)


def start_registered(root, binary, registration, stage):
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
        chain, anchor = verified_chain(root, registration, run_hash)
        return run_status(root, registration, chain, anchor)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    fresh = actions.add_parser("start")
    fresh.add_argument("--config", type=Path, required=True)
    branch = actions.add_parser("fork")
    branch.add_argument("--ancestor", type=Path, required=True)
    branch.add_argument("--at-tick", type=int, required=True)
    branch.add_argument("--insertion-policy", choices=list(POLICIES.values()))
    branch.add_argument("--verify-worker-transition", action="store_true")
    witness = actions.add_parser("verify-worker")
    witness.add_argument("--ancestor", type=Path, required=True)
    witness.add_argument("--at-tick", type=int, required=True)
    for action in (fresh, branch):
        action.add_argument("--ticks", type=int, required=True)
        action.add_argument("--segment-ticks", type=int, required=True)
    existing = actions.add_parser("resume")
    check = actions.add_parser("verify")
    for action in (fresh, branch, existing, check):
        action.add_argument("--out", type=Path, required=True)
    for action in (fresh, branch, existing, witness):
        action.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "verify-worker":
            result = verify_worker(args.binary.resolve(), args.ancestor.resolve(), args.at_tick)
        elif args.command == "start":
            root = args.out.resolve()
            result = start(root, args.binary.resolve(), args.config, args.ticks, args.segment_ticks)
        elif args.command == "fork":
            result = fork(args.out.resolve(), args.binary.resolve(), args.ancestor, args.at_tick,
                          args.ticks, args.segment_ticks, insertion_policy=args.insertion_policy,
                          verify_worker_transition=args.verify_worker_transition)
        elif args.command == "resume":
            result = resume(args.out.resolve(), args.binary.resolve())
        else:
            result = verify(args.out.resolve())
    except (ValueError, OSError, KeyError, TypeError, struct.error, subprocess.SubprocessError) as error:
        parser.exit(2, f"run_segments: {error}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
