#!/usr/bin/env python3
"""Run or audit the fixed E04 B01 pilot."""

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import struct
import subprocess
import sys
import zlib

from b01_endpoint_report import audit_endpoint
from run_segments import (FILES, checkpoint_policy, event_records, read_json, registration_at,
                          require, sha256, staged_json, verified_chain)

SCRIPTS = Path(__file__).resolve().parent
REGISTRATION = SCRIPTS.parent / "protocols/E04-B01-001.json"
RUNNER = SCRIPTS / "run_segments.py"
ERRORS = (OSError, ValueError, RuntimeError, KeyError, TypeError, struct.error, subprocess.SubprocessError)


@dataclass(frozen=True)
class Ancestor:
    path: Path
    checkpoint: Path
    commit: str
    digest: str


def anchors(cohort, protocol):
    source = cohort / "decisions.json"
    require(sha256(source) == protocol["ancestor_decisions_sha256"] and
            read_json(cohort / "registration.json")["id"] == protocol["ancestor_registration"],
            "cohort differs from registration")
    decisions = read_json(source)
    require(decisions["ready_cohort"] == {"setting": protocol["setting"],
                                           "seeds": [row["seed"] for row in protocol["cohort"]]},
            "wrong nominated roster")
    result = {}
    for row in protocol["cohort"]:
        seed = row["seed"]
        chosen = next(w for w in decisions["worlds"] if w["world_seed"] == seed)
        expected = {key: row[key] for key in ("checkpoint", "commit_sha256", "checkpoint_sha256")}
        require(chosen["eligible"] and chosen["candidate"] == expected, "wrong nominated checkpoint")
        trajectory = cohort / f"{protocol['setting']}-{seed}" / "trajectory"
        reg, digest = registration_at(trajectory)
        chain, _ = verified_chain(trajectory, reg, digest, through=protocol["ticks"][0])
        selected = chain[-1]
        require(selected.digest == row["commit_sha256"] and
                selected.checkpoint == cohort / row["checkpoint"] and
                selected.manifest["sha256"][FILES[0]] == row["checkpoint_sha256"] and
                checkpoint_policy(selected.checkpoint) == "ordinary",
                "nominated ancestor does not match archived chain")
        result[seed] = Ancestor(trajectory, selected.checkpoint, selected.digest, row["checkpoint_sha256"])
    return result


def check_projection(ancestor, projected, policy):
    source = ancestor.checkpoint.read_bytes()
    projected = projected.read_bytes()
    value = {"random-block": 1, "duplication": 2}[policy]
    expected = source[:8] + struct.pack("<I", 2) + source[12:-4] + struct.pack("<I", value)
    expected += struct.pack("<I", zlib.crc32(expected))
    require(projected == expected, "fork projection changed state beyond the registered treatment")


def branch_commits(path, ancestor, protocol, policy):
    if not (path / "run.json").is_file():
        return {}
    registration, digest = registration_at(path)
    pin = registration["ancestor"]
    require((path / pin["run"]).resolve() == ancestor.path.resolve() and
            pin["commit_sha256"] == ancestor.commit and pin["checkpoint_sha256"] == ancestor.digest and
            pin["tick"] == protocol["ticks"][0] and registration["ticks"] == protocol["ticks"][-1] and
            registration["segment_ticks"] == protocol["segment_ticks"] and
            registration["binary_sha256"] == protocol["worker_sha256"] and
            registration.get("insertion_policy", "ordinary") == policy, "branch differs from assigned arm")
    chain, _ = verified_chain(path, registration, digest)
    return {c.manifest["end_tick"]: c for c in chain}


def run_probe(binary, folder, checkpoint, protocol, seed, tick):
    digest = sha256(checkpoint)
    probe_seed = protocol["probe_seed_base"] + seed + tick - protocol["ticks"][0]
    with (folder / "probe.json").open("xb") as raw, (folder / "probe.stderr").open("xb") as err:
        subprocess.run([binary, "b01-endpoint", "--checkpoint", checkpoint,
                        "--entities", str(protocol["sample_size"]), "--draws", str(protocol["draws"]),
                        "--seed", str(probe_seed)], check=True, stdout=raw, stderr=err,
                       timeout=protocol["probe_timeout_seconds"])
    require(sha256(checkpoint) == digest, "probe changed its input")
    raw = folder / "probe.json"
    audit_endpoint(checkpoint, read_json(raw), protocol["sample_size"], protocol["draws"], probe_seed)
    return {"status": "observed", "probe_sha256": sha256(raw), "checkpoint_sha256": digest}


def execute(binary, folder, ancestor, protocol, seed, policy):
    folder.mkdir()
    branch = folder / "trajectory"
    fork, _, end = protocol["ticks"]
    args = [sys.executable, RUNNER, "fork", "--ancestor", ancestor.path, "--at-tick", str(fork),
            "--ticks", str(end), "--segment-ticks", str(protocol["segment_ticks"]), "--binary", binary,
            "--out", branch, "--verify-worker-transition"]
    if policy != "ordinary":
        args += ["--insertion-policy", policy]
    launch = {"status": "completed"}
    with (folder / "branch.stdout").open("xb") as out, (folder / "branch.stderr").open("xb") as err:
        try:
            subprocess.run(args, check=True, stdout=out, stderr=err, timeout=protocol["branch_timeout_seconds"])
        except ERRORS as error:
            launch = {"status": "failed", "detail": str(error)}
    staged_json(folder / "launch.json", launch)
    try:
        commits = branch_commits(branch, ancestor, protocol, policy)
    except ERRORS as error:
        (folder / "archive.error.txt").write_text(str(error) + "\n", encoding="utf-8")
        commits = {}
    for tick in protocol["ticks"]:
        target = folder / f"tick-{tick}"
        target.mkdir()
        try:
            if tick == fork:
                checkpoint = ancestor.checkpoint
                if policy != "ordinary":
                    checkpoint = target / "projection.state"
                    subprocess.run([binary, "resume", "--checkpoint", ancestor.checkpoint, "--ticks", "0",
                                    "--out", checkpoint, "--insertion-policy", policy],
                                   check=True, capture_output=True, timeout=protocol["probe_timeout_seconds"])
                    check_projection(ancestor, checkpoint, policy)
            else:
                checkpoint = commits[tick].checkpoint if tick in commits else None
            row = (run_probe(binary, target, checkpoint, protocol, seed, tick)
                   if checkpoint else {"status": "missing"})
        except ERRORS as error:
            row = {"status": "failed", "detail": str(error)}
        staged_json(target / "status.json", row)


def primary(report):
    successes = 0
    for sample in report["samples"]:
        parent = sample["parent"]
        if not parent["viable"]:
            continue
        baseline = {key for key in ("uptake", "emission") if parent[key]}
        for draw in sample["common"][0]["draws"]:
            measured = draw["phenotype"]
            if measured and measured["viable"]:
                found = {key for key in ("uptake", "emission") if measured[key]}
                successes += baseline < found
    return successes


def common_identity(report):
    payload = json.dumps([(item["entity"], item["parent_words"], item["parent"], item["common"])
                          for item in report["samples"]], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def audit_observation(folder, checkpoint, protocol, seed, tick, policy):
    file = folder / "status.json"
    if not file.is_file():
        return {"status": "unstarted"}
    status = read_json(file)
    if status["status"] != "observed":
        return status
    require(checkpoint is not None and checkpoint_policy(checkpoint) == policy and
            sha256(checkpoint) == status["checkpoint_sha256"], "observation checkpoint differs")
    source = folder / "probe.json"
    require(sha256(source) == status["probe_sha256"], "probe artifact digest differs")
    raw = read_json(source)
    probe_seed = protocol["probe_seed_base"] + seed + tick - protocol["ticks"][0]
    summary = audit_endpoint(checkpoint, raw, protocol["sample_size"], protocol["draws"], probe_seed)
    samples = raw["samples"]
    lengths = [len(item["parent_words"]) for item in samples]
    catalogue = sorted({entry for s in samples if s["parent"]["viable"]
                        for entry in ("uptake", "emission") if s["parent"][entry]})
    result = {"status": "extinct" if not raw["live_entities"] else "observed",
              "live_entities": raw["live_entities"], "primary_successes": primary(raw),
              "scheduled_slots": protocol["sample_size"] * protocol["draws"],
              "catalogue": catalogue, "median_genome_length": statistics.median(lengths) if lengths else None,
              **summary}
    if tick == protocol["ticks"][0]:
        result["common_sha256"] = common_identity(raw)
    return result


def costs(commits):
    if not commits:
        return None
    changes = Counter()
    for commit in commits.values():
        with (commit.folder / FILES[1]).open(encoding="utf-8") as stream:
            for event in event_records(stream):
                if event["type"] == "block_insertion":
                    changes["attempted"] += 1
                    changes[event["outcome"]] += 1
                    changes["attempted_words"] += event["length"]
                    if event["outcome"] == "born":
                        changes["retained_words"] += event["retained"]
                        changes["paid"] += event["paid"]
    return dict(changes)


def summarize_arm(folder, ancestor, protocol, seed, policy):
    launch_path = folder / "launch.json"
    launch = read_json(launch_path) if launch_path.is_file() else {"status": "unstarted"}
    branch = folder / "trajectory"
    commits = {} if (folder / "archive.error.txt").exists() else branch_commits(branch, ancestor, protocol, policy)
    fork = protocol["ticks"][0]
    rows = []
    for tick in protocol["ticks"]:
        target = folder / f"tick-{tick}"
        if tick == fork:
            checkpoint = ancestor.checkpoint if policy == "ordinary" else target / "projection.state"
            if policy != "ordinary" and checkpoint.is_file():
                check_projection(ancestor, checkpoint, policy)
        else:
            checkpoint = commits[tick].checkpoint if tick in commits else None
        rows.append({"tick": tick, **audit_observation(target, checkpoint, protocol, seed, tick, policy)})
    outcome = rows[-1]
    endpoint = (outcome["primary_successes"] / outcome["scheduled_slots"]
                if outcome["status"] in ("observed", "extinct") else None)
    registration, registration_digest = registration_at(ancestor.path)
    parent_chain, _ = verified_chain(ancestor.path, registration, registration_digest, through=fork)
    baseline = parent_chain[-1].manifest["terminal_metrics"]
    end = max(commits, default=fork)
    terminal = commits[end].manifest["terminal_metrics"] if commits else baseline
    evolution = {k: terminal[k] - baseline[k] for k in ("births", "deaths", "instructions", "dissipated")}
    return {"launch": launch, "observations": rows, "endpoint": endpoint, "committed_through": end,
            "evolution": evolution, "block_insertions": costs(commits)}


def contrast(blocks, left, right, bootstrap):
    differences = []
    lower, upper = 0, 0
    for block in blocks:
        a, b = (block["arms"][name]["endpoint"] for name in (left, right))
        differences.append(None if a is None or b is None else a - b)
        lower += (0 if a is None else a) - (1 if b is None else b)
        upper += (1 if a is None else a) - (0 if b is None else b)
    n = len(blocks)
    if None in differences:
        return {"differences": differences, "mean": None, "interval": None,
                "identified_bounds": [lower / n, upper / n]}
    rng = random.Random(bootstrap["seed"])
    samples = sorted(sum(rng.choices(differences, k=n)) / n for _ in range(bootstrap["draws"]))
    lo, hi = (len(samples) * p // 1000 - 1 for p in (25, 975))
    return {"differences": differences, "mean": statistics.mean(differences),
            "interval": [samples[lo], samples[hi]], "identified_bounds": None}


def summarize(root, ancestors, protocol):
    blocks = []
    for seed, ancestor in ancestors.items():
        arms = {code: summarize_arm(root / f"seed-{seed}" / code, ancestor, protocol, seed, policy)
                for code, policy in protocol["arms"].items()}
        common = {a["observations"][0]["common_sha256"] for a in arms.values()
                  if "common_sha256" in a["observations"][0]}
        require(len(common) <= 1, "common fork-point assays differ within ancestral block")
        blocks.append({"seed": seed, "arms": arms})
    contrasts = {f"{a}-{b}": contrast(blocks, a, b, protocol["bootstrap"])
                 for a, b in (("D", "S"), ("D", "C"), ("S", "C"))}
    return {"blocks": blocks, "contrasts": contrasts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--cohort", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    root = args.out.resolve()
    if args.action == "run":
        if args.binary is None or args.cohort is None:
            parser.error("run requires --binary and --cohort")
        binary, cohort = args.binary.resolve(strict=True), args.cohort.resolve(strict=True)
        protocol = read_json(REGISTRATION)
        require(sha256(binary) == protocol["worker_sha256"], "worker differs from registration")
        nominated = anchors(cohort, protocol)
        root.mkdir(parents=True)
        (root / "registration.json").write_bytes(REGISTRATION.read_bytes())
        staged_json(root / "provenance.json", {"cohort": os.path.relpath(cohort, root),
                                              "registration_sha256": sha256(REGISTRATION)})
        for seed, ancestor in nominated.items():
            block = root / f"seed-{seed}"
            block.mkdir()
            for arm, policy in protocol["arms"].items():
                execute(binary, block / arm, ancestor, protocol, seed, policy)
        result = summarize(root, nominated, protocol)
        staged_json(root / "report.json", result)
    else:
        source = root / "registration.json"
        provenance = read_json(root / "provenance.json")
        require(sha256(source) == provenance["registration_sha256"] == sha256(REGISTRATION),
                "campaign snapshot differs from fixed registration")
        protocol = read_json(source)
        cohort = (root / provenance["cohort"]).resolve()
        result = summarize(root, anchors(cohort, protocol), protocol)
        if (root / "report.json").is_file():
            require(result == read_json(root / "report.json"), "saved report differs from reconstructed results")
    print(json.dumps({"assigned": len(result["blocks"]) * len(protocol["arms"]),
                      "available_endpoints": sum(a["endpoint"] is not None for b in result["blocks"]
                                                 for a in b["arms"].values()),
                      "primary": result["contrasts"]["D-S"]}, sort_keys=True))


if __name__ == "__main__":
    main()
