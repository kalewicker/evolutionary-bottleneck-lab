#!/usr/bin/env python3
"""Verify no-op forks, crash recovery, and shared ancestry."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from check_segment_recovery import command, read_commits, registration_config, require, success

SCRIPTS = Path(__file__).resolve().parent
RUNNER = SCRIPTS / "run_segments.py"
FORK_TICK = 128
HORIZON = 384


def sha(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(root):
    return {path.relative_to(root): sha(path.read_bytes())
            for path in root.rglob("*") if path.is_file()}


def check_suffix(directory, start, interval, reference):
    state, events, metrics = reference
    commits = read_commits(directory)
    ends = list(range(start + interval, HORIZON, interval)) + [HORIZON]
    require([entry["end_tick"] for entry in commits] == ends, "branch contains wrong tick ranges")
    require([entry["start_tick"] for entry in commits] == [start, *ends[:-1]],
            "branch ranges leave a gap or overlap")
    registration = json.loads((directory / "run.json").read_bytes())
    require(commits[0]["previous_sha256"] == registration["ancestor"]["commit_sha256"],
            "first branch commit does not point to its ancestor")
    folders = [directory / "segments" / entry["segment"] for entry in commits]
    require((folders[-1] / "checkpoint.state").read_bytes() == state, "branch state differs")
    tail_events = b"".join(line for line in events.splitlines(keepends=True)
                           if json.loads(line)["tick"] > start)
    actual_events = b"".join((folder / "events.jsonl").read_bytes() for folder in folders)
    require(tail_events and tail_events == actual_events, "branch lifecycle event suffix differs")
    lines = metrics.splitlines(keepends=True)
    tail_metrics = lines[0] + b"".join(lines[start + 1:])
    actual_metrics = lines[0] + b"".join((folder / "metrics.csv").read_bytes().split(b"\n", 1)[1]
                                        for folder in folders)
    require(tail_metrics == actual_metrics, "branch metrics suffix differs")
    status = json.loads(success(sys.executable, RUNNER, "verify", "--out", directory))
    require(status["complete"] and status["fork_tick"] == start and
            status["terminal_metrics"] == commits[-1]["terminal_metrics"],
            "branch report disagrees with committed metrics")
    return len(tail_events.splitlines())


def crash_first_commit(root, binary, ancestor, interval):
    driver = """
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from run_segments import fork

root, binary, ancestor = map(Path, sys.argv[2:5])
tick, horizon, cadence = map(int, sys.argv[5:])
def interrupt(phase, end):
    if phase == "manifest_staged":
        os.kill(os.getpid(), signal.SIGKILL)
fork(root, binary, ancestor, tick, horizon, cadence, stage=interrupt)
"""
    process = command(sys.executable, "-B", "-c", driver, SCRIPTS, root, binary, ancestor,
                      str(FORK_TICK), str(HORIZON), str(interval))
    require(process.returncode == -signal.SIGKILL, f"branch did not reach fault: {process.stderr!r}")


def fork_cli(root, binary, ancestor, tick, interval):
    return (sys.executable, RUNNER, "fork", "--ancestor", ancestor, "--at-tick", str(tick),
            "--out", root, "--binary", binary, "--ticks", str(HORIZON),
            "--segment-ticks", str(interval))


def check(binary, output):
    config = output / "world.toml"
    registration_config(config)
    reference_out, events_out = output / "reference.state", output / "reference.events.jsonl"
    metrics = success(binary, "checkpoint", "--config", config, "--out", reference_out,
                      "--events", events_out)
    (output / "reference.metrics.csv").write_bytes(metrics)
    reference = (reference_out.read_bytes(), events_out.read_bytes(), metrics)

    runs = output / "runs"
    ancestor = runs / "ancestor"
    success(sys.executable, RUNNER, "start", "--config", config, "--out", ancestor,
            "--binary", binary, "--ticks", "320", "--segment-ticks", "64")
    ancestor_files = snapshot(ancestor)
    anchor = ancestor / "commits" / f"{FORK_TICK:020d}.json"
    anchor_sha = sha(anchor.read_bytes())
    bad = runs / "unpublished"
    failure = command(*fork_cli(bad, binary, ancestor, FORK_TICK + 1, 32))
    require(failure.returncode == 2 and b"no published ancestral commit" in failure.stderr and
            not bad.exists(), "fork accepted an unpublished tick")

    left, right = runs / "left", runs / "right"
    success(*fork_cli(left, binary, ancestor, FORK_TICK, 32))
    left_files = snapshot(left)
    crash_first_commit(right, binary, ancestor, 48)
    partial = json.loads(success(sys.executable, RUNNER, "verify", "--out", right))
    require(partial["terminal_metrics"]["tick"] == FORK_TICK and partial["commits"] == 0 and
            partial["uncommitted_attempts"] == 1 and partial["ancestor_commit_sha256"] == anchor_sha,
            "interrupted branch did not expose its pinned ancestor")
    success(sys.executable, RUNNER, "resume", "--out", right, "--binary", binary)
    events_count = check_suffix(left, FORK_TICK, 32, reference)
    require(check_suffix(right, FORK_TICK, 48, reference) == events_count,
            "siblings disagree on event count")
    for branch in (left, right):
        pin = json.loads((branch / "run.json").read_bytes())["ancestor"]
        require(pin["commit_sha256"] == anchor_sha and
                pin["checkpoint_sha256"] == json.loads(anchor.read_bytes())["sha256"]["checkpoint.state"],
                "siblings reference different ancestry")
    require(snapshot(left) == left_files and snapshot(ancestor) == ancestor_files,
            "right branch modified its sibling or ancestor")

    descendant = runs / "descendant"
    success(*fork_cli(descendant, binary, left, 192, 61))
    descendant_events = check_suffix(descendant, 192, 61, reference)
    require(snapshot(left) == left_files, "nested fork modified its ancestor")

    # Relocate the entire directory structure, then damage later and pinned payloads separately.
    archive = output / "archive"
    shutil.copytree(runs, archive)
    check_suffix(archive / "descendant", 192, 61, reference)
    archived_ancestor = archive / "ancestor"
    commits = read_commits(archived_ancestor)
    for tick in (320, FORK_TICK):
        commit = next(row for row in commits if row["end_tick"] == tick)
        with (archived_ancestor / "segments" / commit["segment"] / "events.jsonl").open("ab") as stream:
            stream.write(b"damaged\n")
        if tick == 320:
            check_suffix(archive / "left", FORK_TICK, 32, reference)
        else:
            archived_descendant = archive / "descendant"
            before = snapshot(archived_descendant)
            rejected = command(sys.executable, RUNNER, "resume", "--out", archived_descendant,
                               "--binary", binary)
            require(rejected.returncode == 2 and b"hash mismatch" in rejected.stderr and
                    before == snapshot(archived_descendant),
                    "descendant accepted corrupted pinned ancestry")

    result = {"fork_tick": FORK_TICK, "target_tick": HORIZON, "sibling_events": events_count,
              "nested_fork_tick": 192, "nested_events": descendant_events,
              "reference_checkpoint_sha256": sha(reference[0]), "ancestor_commit_sha256": anchor_sha,
              "binary_sha256": sha(binary.read_bytes())}
    (output / "verification.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Verified two sibling forks (256 ticks, {events_count} events each) and a nested fork "
          f"(192 ticks, {descendant_events} events). Recovery and pinned ancestry checks passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        output = args.out.resolve()
        output.mkdir(parents=True)
        check(args.binary.resolve(), output)
    else:
        with tempfile.TemporaryDirectory(prefix="ebl-fork-check-") as temp:
            check(args.binary.resolve(), Path(temp))


if __name__ == "__main__":
    main()
