#!/usr/bin/env python3
"""Run or audit the B05m-001 direct-food continuation."""

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

from calibrate_b05 import ERRORS, measurable_loss, read_processing_checkpoint
from calibrate_b05_population import (ARMS, END_TICK as PARENT_END, SEEDS, SEGMENT_TICKS, BirthAudit,
                                      audit_population_segment, control_passed, probe_seed, read_anchor)
from calibrate_b05_transition import receipts, replay, run_command, verify_segmented_replay
from diagnose_b05_census import CENSUS_SIZE, assess_census, evaluate as verify_census, retention_drop
from diagnose_b05_delay import terminal_metrics
from run_segments import FILES, read_json, require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05m-001.md"
SOURCE_INVENTORY_SHA256 = "8d79817bbee2e53faa25fa708a1b0763913fdc0e919071e2fb94f55f58d5c89d"
END_TICK = 2560
TICKS = tuple(range(PARENT_END + SEGMENT_TICKS, END_TICK + 1, SEGMENT_TICKS))


def parent_archives(archive, census_archive):
    parent_path = archive / "report.json"
    census_path = census_archive / "report.json"
    parent, census = map(read_json, (parent_path, census_path))
    require(census == verify_census(census_archive, archive, census["worker_sha256"]), "source census did not verify")
    sources = {}
    for key, world in sorted(parent["worlds"].items()):
        checkpoint = world["files"][str(PARENT_END)][FILES[0]]
        reference, _, endpoint = census["worlds"][key]["windows"]
        require(reference["tick"] == 256 and endpoint["tick"] == PARENT_END and
                endpoint["files"]["checkpoint"] == checkpoint, "source census disagrees with its checkpoint")
        sources[key] = (checkpoint, reference["files"]["census"], endpoint["files"]["census"])
    inventory = "".join(f"{name} {' '.join(hashes)}\n" for name, hashes in sources.items()).encode("ascii")
    require(hashlib.sha256(inventory).hexdigest() == SOURCE_INVENTORY_SHA256, "different continuation source inventory")
    return census["worlds"], {"population_report_sha256": sha256(parent_path), "census_report_sha256": sha256(census_path),
                              "source_inventory_sha256": SOURCE_INVENTORY_SHA256}


def launch(binary, folder, source, seed):
    anchor = source / str(PARENT_END) / FILES[0]
    checkpoint = anchor
    for tick in TICKS:
        target = folder / str(tick)
        replay(binary, checkpoint, SEGMENT_TICKS, target, birth_genomes=True)
        checkpoint = target / FILES[0]
        prior_digest = sha256(checkpoint)
        run_command(binary, ["b05-probe", "--checkpoint", checkpoint, "--entities", str(CENSUS_SIZE),
                             "--seed", str(probe_seed(seed, tick)), "--uptake-cap", "48"],
                    target / "census.json", target / "probe.stderr")
        require(sha256(checkpoint) == prior_digest, "census changed continuation checkpoint")
    replay(binary, anchor, END_TICK - PARENT_END, folder / "full", birth_genomes=True)


def audit_world(folder, source, seed, arm, previous, phenotypes):
    segments = [folder / str(tick) for tick in TICKS]
    full = folder / "full"
    verify_segmented_replay(segments, full)
    start, _ = read_anchor(source, seed, arm)
    audit = BirthAudit(start, late_start=END_TICK - SEGMENT_TICKS)
    for tick in range(SEGMENT_TICKS, PARENT_END + 1, SEGMENT_TICKS):
        archived = source / str(tick)
        start = read_processing_checkpoint(archived / FILES[0])
        audit.window(archived / FILES[1], start)
    metrics = terminal_metrics(source / str(PARENT_END) / FILES[2])
    files = {"full": receipts(full, (*FILES, "worker.stderr"))}
    windows = list(previous["windows"])
    observations = []
    for segment in segments:
        tick = int(segment.name)
        start, metrics, counts = audit_population_segment(segment, start, metrics, audit, arm)
        census, loss = assess_census(read_json(segment / "census.json"), segment / FILES[0], probe_seed(seed, tick),
                                     audit.alleles, phenotypes)
        window = {**counts, **census, **loss, "status": "observed" if census["population"] else "extinct"}
        windows.append(window)
        observations.append({**window, "loss_from_reference_pp": retention_drop(windows),
                             "census_crosses_threshold": measurable_loss(windows)})
        files[segment.name] = receipts(segment, (*FILES, "worker.stderr", "census.json", "probe.stderr"))
    endpoint = observations[-1]
    return {"status": "complete", "reference": previous["windows"][0], "continuation_start": previous["windows"][-1],
            "observations": observations, "origins": audit.origin_records(), "files": files,
            "first_census_crossing": next((row["tick"] for row in observations if row["census_crosses_threshold"]), None),
            "endpoint_crosses_threshold": endpoint["census_crosses_threshold"],
            "control_passed": arm == "mutation-off" and control_passed({"status": "complete", "windows": windows})}


def evaluate(root, archive, census_archive, worker_digest, binary=None):
    prior_censuses, archives = parent_archives(archive, census_archive)
    plan = {**archives, "worker_sha256": worker_digest, "start_tick": PARENT_END, "segment_ticks": SEGMENT_TICKS,
            "observations": list(TICKS), "seeds": list(SEEDS), "arms": list(ARMS), "census_capacity": CENSUS_SIZE}
    plan_path = root / "plan.json"
    if binary is not None:
        staged_json(plan_path, plan)
    require(read_json(plan_path) == plan, "continuation plan differs")
    worlds, phenotypes = {}, {}
    for seed, arm in product(SEEDS, ARMS):
        name = f"{seed}-{arm}"
        folder, source = root / name, archive / name
        failure = folder / "launch-error.json"
        if binary is not None:
            folder.mkdir()
            try:
                launch(binary, folder, source, seed)
            except ERRORS as error:
                staged_json(failure, {"status": "incomplete", "error": str(error)})
        try:
            worlds[name] = (read_json(failure) if failure.is_file() else
                            audit_world(folder, source, seed, arm, prior_censuses[name], phenotypes))
        except ERRORS as error:
            worlds[name] = {"status": "audit_failed", "error": str(error)}
    native = sum(worlds[f"{seed}-native"].get("endpoint_crosses_threshold", False) for seed in SEEDS)
    controls = sum(worlds[f"{seed}-mutation-off"].get("control_passed", False) for seed in SEEDS)
    return {"id": REGISTRATION.stem, "protocol_sha256": sha256(REGISTRATION), "plan_sha256": sha256(plan_path),
            "worker_sha256": worker_digest, "native_endpoints_crossing_threshold": native, "passing_controls": controls,
            "longer_horizon_nominated": native == controls == len(SEEDS), "worlds": worlds}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--binary", type=Path)
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--census-archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report_path = args.out / "report.json"
    if args.verify:
        saved = read_json(report_path)
        report = evaluate(args.out, args.archive, args.census_archive, saved["worker_sha256"])
        require(report == saved, "recomputed continuation differs from archive")
    else:
        binary = args.binary.resolve(strict=True)
        args.out.mkdir(parents=True)
        report = evaluate(args.out, args.archive, args.census_archive, sha256(binary), binary)
        staged_json(report_path, report)
    keys = ("id", "native_endpoints_crossing_threshold", "passing_controls", "longer_horizon_nominated")
    print(json.dumps({key: report[key] for key in keys}, sort_keys=True))


if __name__ == "__main__":
    main()
