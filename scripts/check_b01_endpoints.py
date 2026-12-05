#!/usr/bin/env python3
"""Verify worker handoff and the common and native B01 endpoint assays."""

import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

from b01_endpoint_report import audit_endpoint
from check_branch_ancestry import sha, snapshot
from check_segment_recovery import require, success
from run_segments import sha256

RUNNER = Path(__file__).resolve().with_name("run_segments.py")


def config(path, insertion):
    path.write_text(f"""schema_version = 1
seed = 47001
founder_program = 2
ticks = 128
[world]
width = 8
height = 8
founders = 4
source_stride = 2
influx = 8
insert_ppm = {insertion}
""", encoding="utf-8")


def endpoints(binary, out):
    settings = out / "endpoint.toml"
    config(settings, 1_000_000)
    ordinary = out / "ordinary.state"
    success(binary, "checkpoint", "--config", settings, "--out", ordinary, "--ticks", "0")
    checkpoints = {"ordinary": ordinary}
    for policy in ("random-block", "duplication"):
        state = out / f"{policy}.state"
        success(binary, "resume", "--checkpoint", ordinary, "--ticks", "0", "--out", state,
                "--insertion-policy", policy)
        checkpoints[policy] = state

    config(settings, 0)
    quiet = out / "no-mutation.state"
    success(binary, "checkpoint", "--config", settings, "--out", quiet, "--ticks", "0")
    checkpoints["no-mutation"] = quiet
    common = None
    summaries = {}
    for policy, checkpoint in checkpoints.items():
        before = sha256(checkpoint)
        raw = success(binary, "b01-endpoint", "--checkpoint", checkpoint,
                      "--entities", "4", "--draws", "8", "--seed", "51")
        (out / f"{policy}.json").write_bytes(raw)
        report = json.loads(raw)
        result = audit_endpoint(checkpoint, report, 4, 8, 51)
        measured = [sample["common"] for sample in report["samples"]]
        if common is None:
            common = measured
        require(measured == common, "common challenge depended on the native policy or probabilities")
        require(sha256(checkpoint) == before, "endpoint probe changed its source")
        k = "0" if policy == "no-mutation" else "1"
        require(result["native_edit_count"] == {k: 32} and result["native"]["4"]["J"] is None and
                result["native"]["2"]["J"] is None, "native counts or empty bins changed")
        if policy in ("random-block", "duplication"):
            require(all(2 <= draw["final_length"] - len(sample["parent_words"]) <= 8
                        for sample in report["samples"] for draw in sample["native"]),
                    "native block length differs from treatment")
        summaries[policy] = result
    return summaries


def worker_transition(binary, out):
    settings = out / "handoff.toml"
    config(settings, 25000)
    source = out / "ancestor"
    success(sys.executable, RUNNER, "start", "--config", settings, "--out", source,
            "--binary", binary, "--ticks", "128", "--segment-ticks", "64")
    before = snapshot(source)
    wrapper = out / "compatible-worker"
    wrapper.write_text("#!/bin/sh\nexec " + shlex.quote(str(binary)) + ' "$@"\n', encoding="utf-8")
    wrapper.chmod(0o700)
    altered = out / "incompatible-worker"
    altered.write_text("#!/bin/sh\nprintf 'changed\n'\nexec " + shlex.quote(str(binary)) +
                       ' "$@"\n', encoding="utf-8")
    altered.chmod(0o700)
    branch = out / "branch"

    def command(worker, destination):
        return [sys.executable, RUNNER, "fork", "--ancestor", source, "--at-tick", "128",
                "--out", destination, "--binary", worker, "--ticks", "256", "--segment-ticks", "64",
                "--insertion-policy", "duplication"]

    denied = subprocess.run(command(wrapper, branch), capture_output=True, timeout=30)
    require(denied.returncode == 2 and not branch.exists() and b"differs from ancestral" in denied.stderr,
            "unproved worker change created a registration")
    bad = subprocess.run([*command(altered, branch), "--verify-worker-transition"],
                         capture_output=True, timeout=30)
    require(bad.returncode == 2 and not branch.exists() and b"replay differs" in bad.stderr,
            "divergent worker passed transition verification")
    receipt = json.loads(success(sys.executable, RUNNER, "verify-worker",
                                 "--ancestor", source, "--at-tick", "128", "--binary", wrapper))
    success(*command(wrapper, branch), "--verify-worker-transition")
    registered = json.loads((branch / "run.json").read_bytes())
    require(registered["ancestor"]["worker_transition"] == receipt and
            receipt["source_binary_sha256"] == sha256(binary) and
            receipt["destination_binary_sha256"] == sha256(wrapper),
            "fork registration lost its transition witness")
    verified = json.loads(success(sys.executable, RUNNER, "verify", "--out", branch))
    require(verified["complete"] and snapshot(source) == before, "handoff modified the ancestor")
    return receipt


def check(binary, out, cohort):
    report = {"binary_sha256": sha(binary.read_bytes()), "endpoints": endpoints(binary, out),
              "worker_transition": worker_transition(binary, out)}
    if cohort is not None:
        decisions = json.loads((cohort / "decisions.json").read_bytes())
        nominated = decisions["ready_cohort"]
        receipts = {}
        fork_observations = {}
        for seed in nominated["seeds"]:
            worker_source = cohort / f"{nominated['setting']}-{seed}" / "trajectory"
            witness = success(sys.executable, RUNNER, "verify-worker", "--ancestor", worker_source,
                              "--at-tick", "1280", "--binary", binary)
            receipt = json.loads(witness)
            ancestor = next(w["candidate"] for w in decisions["worlds"] if w["world_seed"] == seed)
            require(receipt["anchor_commit_sha256"] == ancestor["commit_sha256"] and
                    receipt["payload_sha256"]["checkpoint.state"] == ancestor["checkpoint_sha256"],
                    "archived witness does not reach nominated commit")
            receipts[str(seed)] = receipt
            checkpoint = cohort / ancestor["checkpoint"]
            probe_seed = 58000000 + seed
            raw = success(binary, "b01-endpoint", "--checkpoint", checkpoint,
                          "--entities", "16", "--draws", "64", "--seed", str(probe_seed))
            (out / f"fork-{seed}.json").write_bytes(raw)
            fork_observations[str(seed)] = audit_endpoint(checkpoint, json.loads(raw), 16, 64, probe_seed)
            require(sha256(checkpoint) == ancestor["checkpoint_sha256"], "fork assay altered its source")
        report["archived_witnesses"] = receipts
        report["fork_observations"] = fork_observations
    (out / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified common depths 1/2/4, native bins, worker-transition guards and "
          f"{len(report.get('archived_witnesses', {}))} archived witnesses.")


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
        with tempfile.TemporaryDirectory(prefix="ebl-endpoints-") as tmp:
            check(args.binary.resolve(), Path(tmp), args.cohort)


if __name__ == "__main__":
    main()
