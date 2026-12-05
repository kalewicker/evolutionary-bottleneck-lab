#!/usr/bin/env python3
"""Exercise segment recovery by sending SIGKILL to an isolated run worker."""

import argparse
import csv
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

import run_segments

ROOT = Path(__file__).resolve().parent
RUNNER = ROOT / "run_segments.py"
SEED = 47001
HORIZON = 384
INTERVAL = 64
INTERRUPT_TICK = 192
PHASES = (
    "attempt_reserved", "worker_finished", "checkpoint_verified", "events_verified",
    "metrics_verified", "manifest_staged", "manifest_published",
)


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def command(*args):
    return subprocess.run(args, capture_output=True, timeout=30)


def success(*args):
    result = command(*args)
    require(result.returncode == 0 and not result.stderr,
            f"command failed: {result.stderr.decode(errors='replace')}")
    return result.stdout


def registration_config(path):
    path.write_text(
        f"schema_version = 1\nseed = {SEED}\nfounder_program = 2\nticks = {HORIZON}\n"
        "[world]\nwidth = 8\nheight = 8\nfounders = 4\nsource_stride = 2\ninflux = 8\n"
        "point_ppm = 5000\ninsert_ppm = 50000\ndelete_ppm = 50000\n",
        encoding="utf-8",
    )


def read_commits(root):
    return [json.loads(path.read_bytes()) for path in sorted((root / "commits").glob("*.json"))]


def compare_payloads(root, reference, status):
    commits = read_commits(root)
    require([c["end_tick"] for c in commits] == list(range(0, HORIZON + 1, INTERVAL)),
            "unexpected published tick ranges")
    segments = [root / "segments" / c["segment"] for c in commits]
    state = (segments[-1] / "checkpoint.state").read_bytes()
    events = b"".join((segment / "events.jsonl").read_bytes() for segment in segments)
    metric_parts = [(segment / "metrics.csv").read_bytes() for segment in segments]
    metrics = metric_parts[0] + b"".join(chunk.split(b"\n", 1)[1] for chunk in metric_parts[1:])
    require((state, events, metrics) == reference, "run differs from uninterrupted reference")
    rows = list(csv.DictReader(io.StringIO(metrics.decode("ascii"))))
    last = {key: int(value) for key, value in rows[-1].items()}
    require(len(rows) == HORIZON and status["terminal_metrics"] == last and status["complete"],
            "report disagrees with uninterrupted reference")

    # Independent lifecycle reconciliation, including impossible duplicate births or deaths.
    live = {entity: (0, entity) for entity in range(1, 5)}
    next_entity = 5
    death_count = 0
    last_event = (0, -1)
    for line in events.splitlines():
        event = json.loads(line)
        tick, sequence = event["tick"], event["sequence"]
        require(last_event < (tick, sequence) and
                sequence == (last_event[1] + 1 if last_event[0] == tick else 0),
                "duplicate or out-of-order lifecycle event")
        last_event = (tick, sequence)
        entity, parent, founder = (event[field] for field in ("entity", "parent", "founder"))
        if event["type"] == "birth":
            require(entity == next_entity and parent in live and live[parent][1] == founder,
                    "inconsistent birth provenance")
            live[entity] = (parent, founder)
            next_entity += 1
        else:
            require(live.pop(entity, None) == (parent, founder), "repeated or inconsistent death")
            death_count += 1
    require(0 < death_count == last["deaths"] and 0 < next_entity - 5 == last["births"] and
            len(live) == last["live"], "fixture lacks lifecycle coverage or counts disagree")
    return last


def inject_crash(binary, config, root, phase, tick):
    # A subprocess imports the same run functions as the CLI. The callback
    # kills only that subprocess at one specified commit boundary.
    driver = """
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from run_segments import start

root, binary, config = map(Path, sys.argv[2:5])
phase, tick, horizon, interval = sys.argv[5:]
def interrupt(name, end):
    if (name, end) == (phase, int(tick)):
        os.kill(os.getpid(), signal.SIGKILL)
start(root, binary, config, int(horizon), int(interval), stage=interrupt)
"""
    result = command(sys.executable, "-B", "-c", driver, str(ROOT), str(root), str(binary), str(config),
                     phase, str(tick), str(HORIZON), str(INTERVAL))
    require(result.returncode == -signal.SIGKILL, f"fault did not reach {phase}: {result.stderr!r}")


def recovery(binary, config, root, cases, reference):
    outcomes = []
    for index, (phase, tick) in enumerate(cases):
        directory = root / f"crash-{index:02}-{phase}"
        inject_crash(binary, config, directory, phase, tick)
        before = json.loads(success(sys.executable, RUNNER, "verify", "--out", directory))
        previous_tick = tick if phase == "manifest_published" else tick - INTERVAL
        require((before["terminal_metrics"] or {}).get("tick") ==
                (previous_tick if previous_tick >= 0 else None), "restart exposed the wrong commit")
        orphans = int(phase != "manifest_published")
        require(before["uncommitted_attempts"] == orphans, "unexpected staged attempt inventory")
        after = json.loads(success(sys.executable, RUNNER, "resume", "--out", directory,
                                   "--binary", binary))
        require(after["uncommitted_attempts"] == orphans, "resume modified orphan evidence")
        compare_payloads(directory, reference, after)
        require(after == json.loads(success(sys.executable, RUNNER, "resume", "--out", directory,
                                           "--binary", binary)), "completed resume changed report")
        outcomes.append({"phase": phase, "kill_tick": tick, "visible_tick":
                         previous_tick if previous_tick >= 0 else None, "orphan_attempts": orphans})
    return outcomes


def negative_controls(binary, root, normal):
    # A cooperative writer must hold the same lock even when the run is complete.
    with (normal / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        locked = command(sys.executable, RUNNER, "resume", "--out", normal, "--binary", binary)
    require(locked.returncode == 2, "concurrent resume bypassed the writer lock")
    wrong = command(sys.executable, RUNNER, "resume", "--out", normal, "--binary", RUNNER)
    require(wrong.returncode == 2 and b"binary differs" in wrong.stderr,
            "resume accepted a different worker")

    # Copying into an independent negative-control directory leaves original evidence intact.
    damaged = root / "damaged"
    shutil.copytree(normal, damaged)
    commit = read_commits(damaged)[-1]
    with (damaged / "segments" / commit["segment"] / "events.jsonl").open("ab") as stream:
        stream.write(b"partial")
    inventory = set((damaged / "segments").iterdir())
    failure = command(sys.executable, RUNNER, "resume", "--out", damaged, "--binary", binary)
    require(failure.returncode == 2 and b"hash mismatch" in failure.stderr and
            set((damaged / "segments").iterdir()) == inventory,
            "resume fell back past a corrupt published commit")


def check(binary, root, full):
    config = root / "world.toml"
    registration_config(config)
    state, events = root / "reference.state", root / "reference.events.jsonl"
    metrics = success(binary, "checkpoint", "--config", config, "--out", state, "--events", events)
    (root / "reference.metrics.csv").write_bytes(metrics)
    reference = (state.read_bytes(), events.read_bytes(), metrics)
    quiet = root / "reference-no-events.state"
    require(success(binary, "checkpoint", "--config", config, "--out", quiet) == metrics and
            quiet.read_bytes() == reference[0], "event logging altered the trajectory")
    normal = root / "uninterrupted-commits"
    status = json.loads(success(sys.executable, RUNNER, "start", "--config", config, "--out", normal,
                                "--binary", binary, "--ticks", str(HORIZON),
                                "--segment-ticks", str(INTERVAL)))
    require(status["uncommitted_attempts"] == 0, "clean run left uncommitted attempts")
    counts = compare_payloads(normal, reference, status)
    cases = [(phase, INTERRUPT_TICK) for phase in PHASES] if full else [
        ("manifest_staged", INTERRUPT_TICK), ("manifest_published", INTERRUPT_TICK)
    ]
    if full:
        cases += [("manifest_staged", 0), ("manifest_published", HORIZON)]
    outcomes = recovery(binary, config, root, cases, reference)
    negative_controls(binary, root, normal)
    report = {
        "seed": SEED, "target_tick": HORIZON, "segment_ticks": INTERVAL,
        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "reference_sha256": dict(zip(run_segments.FILES, (hashlib.sha256(part).hexdigest()
                                                          for part in reference))),
        "reference_counts": counts, "recoveries": outcomes,
    }
    (root / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(outcomes)} SIGKILL recoveries over {HORIZON} ticks, with identical "
          f"checkpoints, {counts['births'] + counts['deaths']} lifecycle events, "
          "metrics rows and report counts. Negative controls passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    if args.out:
        root = args.out.resolve()
        root.mkdir(parents=True)
        check(args.binary.resolve(), root, args.full)
    else:
        with tempfile.TemporaryDirectory(prefix="ebl-commit-check-") as temp:
            check(args.binary.resolve(), Path(temp), args.full)


if __name__ == "__main__":
    main()
