#!/usr/bin/env python3
"""Check treated branch commits against direct replay and archived ordinary behavior."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from check_branch_ancestry import sha, snapshot
from check_segment_recovery import read_commits, require, success
from run_segments import checkpoint_policy, event_records, registration_at, verified_chain

SCRIPTS = Path(__file__).resolve().parent
RUNNER = SCRIPTS / "run_segments.py"
ARMS = ("ordinary", "random-block", "duplication")
FORK_TICK = 128
END_TICK = 384


def records(path):
    with path.open(encoding="utf-8") as stream:
        return list(event_records(stream))


def continued(binary, checkpoint, ticks, folder, arm="ordinary"):
    folder.mkdir()
    state, events = folder / "final.state", folder / "events.jsonl"
    args = [binary, "resume", "--checkpoint", checkpoint, "--ticks", str(ticks), "--out", state]
    if arm != "ordinary":
        args += ["--insertion-policy", arm]
    metrics = success(*args, "--events", events)
    (folder / "metrics.csv").write_bytes(metrics)
    return state, events, metrics


def compare_run(binary, path, reference, arm):
    commits = read_commits(path)
    folders = [path / "segments" / commit["segment"] for commit in commits]
    state, events, metrics = reference
    require((folders[-1] / "checkpoint.state").read_bytes() == state.read_bytes(),
            "final state differs after checkpoint resumes")
    require(checkpoint_policy(state) == arm and
            all(checkpoint_policy(folder / "checkpoint.state") == arm for folder in folders),
            "treatment was absent or changed after resume")
    require(b"".join((folder / "events.jsonl").read_bytes() for folder in folders) == events.read_bytes(),
            "segmented event history differs from direct replay")
    header = metrics.split(b"\n", 1)[0] + b"\n"
    merged = header + b"".join((folder / "metrics.csv").read_bytes().split(b"\n", 1)[1]
                               for folder in folders)
    require(merged == metrics, "segmented metrics differ from direct replay")
    before = snapshot(path)
    success(sys.executable, RUNNER, "resume", "--out", path, "--binary", binary)
    require(snapshot(path) == before, "resume modified a completed treatment")
    edits = [e for e in records(events) if e["type"] == "block_insertion"]
    require(all(e["policy"] == arm for e in edits), "event labels disagree with branch assignment")
    return Counter(event["outcome"] for event in edits)


def engineering(binary, out):
    config = out / "fixture.toml"
    config.write_text(
        "schema_version = 1\nseed = 47001\nfounder_program = 2\nticks = 128\n"
        "[world]\nwidth = 8\nheight = 8\nfounders = 4\nsource_stride = 2\ninflux = 8\n"
        "point_ppm = 2500\ninsert_ppm = 100000\ndelete_ppm = 25000\n", encoding="utf-8")
    ancestor = out / "ancestor"
    success(sys.executable, RUNNER, "start", "--binary", binary, "--config", config,
            "--out", ancestor, "--ticks", str(FORK_TICK), "--segment-ticks", "64")
    previous = snapshot(ancestor)
    last = read_commits(ancestor)[-1]
    pinned = ancestor / "segments" / last["segment"] / "checkpoint.state"
    anchor = ancestor / "commits" / f"{FORK_TICK:020d}.json"
    results = {}
    for arm in ARMS:
        folder = out / arm
        args = [sys.executable, RUNNER, "fork", "--ancestor", ancestor, "--at-tick", str(FORK_TICK),
                "--binary", binary, "--out", folder, "--ticks", str(END_TICK), "--segment-ticks", "64"]
        if arm != "ordinary":
            args += ["--insertion-policy", arm]
        success(*args)
        registration = json.loads((folder / "run.json").read_bytes())
        require(registration["ancestor"]["commit_sha256"] == sha(anchor.read_bytes()),
                "branches were assigned from different ancestors")
        reference = continued(binary, pinned, END_TICK - FORK_TICK, out / ("direct-" + arm), arm)
        counts = compare_run(binary, folder, reference, arm)
        require((arm == "ordinary" and not counts) or counts["born"] > 0,
                "fixture did not exercise the assigned insertion mode")
        if arm != "ordinary":
            rejected = out / ("reassigned-" + arm + ".state")
            error = subprocess.run([binary, "resume", "--checkpoint", reference[0], "--ticks", "0",
                                    "--out", rejected, "--insertion-policy", "duplication"],
                                   capture_output=True, timeout=15)
            require(error.returncode == 2 and not rejected.exists(), "treated checkpoint accepted reassignment")
        results[arm] = dict(counts)
    require(snapshot(ancestor) == previous, "treatment changed the ancestor")
    print("Verified three pinned arms, persistent treatment and byte-identical segmented replay.")
    return results


def archived_controls(binary, cohort, out):
    decisions = json.loads((cohort / "decisions.json").read_bytes())
    ready = decisions["ready_cohort"]
    require(ready is not None and len(ready["seeds"]) == 8, "expected a nominated cohort")
    receipts = []
    for seed in ready["seeds"]:
        source = cohort / f"{ready['setting']}-{seed}" / "trajectory"
        reg, digest = registration_at(source)
        chain, _ = verified_chain(source, reg, digest)
        before, anchor = chain[-2:]
        require(before.manifest["end_tick"] == 1024 and anchor.manifest["end_tick"] == 1280,
                "unexpected archived control window")
        world = next(w for w in decisions["worlds"] if w["world_seed"] == seed)
        require(world["eligible"] and world["candidate"]["commit_sha256"] == anchor.digest and
                world["candidate"]["checkpoint_sha256"] == anchor.manifest["sha256"]["checkpoint.state"],
                "archived commit differs from the nominated checkpoint")
        state, events, metrics = continued(binary, before.checkpoint, 256, out / f"control-{seed}")
        expected = anchor.manifest["sha256"]
        require(sha(state.read_bytes()) == expected["checkpoint.state"] and
                sha(events.read_bytes()) == expected["events.jsonl"] and
                sha(metrics) == expected["metrics.csv"], "ordinary archived replay differs")
        receipts.append({"seed": seed, "old_worker_sha256": reg["binary_sha256"],
                         "parent": before.digest, "anchor": anchor.digest, "payload_sha256": expected})
    print("Reproduced the archived 256-tick ordinary segment for each of the eight nominated ancestors.")
    return receipts


def check(binary, out, cohort):
    result = {"binary_sha256": sha(binary.read_bytes()), "engineering": engineering(binary, out)}
    if cohort:
        result["archived_controls"] = archived_controls(binary, cohort.resolve(), out)
    (out / "verification.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--cohort", type=Path)
    args = parser.parse_args()
    if args.out:
        out = args.out.resolve()
        out.mkdir(parents=True)
        check(args.binary.resolve(), out, args.cohort)
    else:
        with tempfile.TemporaryDirectory(prefix="ebl-b01-treatments-") as temp:
            check(args.binary.resolve(), Path(temp), args.cohort)


if __name__ == "__main__":
    main()
