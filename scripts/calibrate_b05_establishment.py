#!/usr/bin/env python3
"""Run or audit the B05j-001 rare-founder competitions."""

import argparse
import csv
from fractions import Fraction
import hashlib
from itertools import product
import json
from pathlib import Path

from calibrate_b05 import read_processing_checkpoint
from calibrate_b05_mutation import PARENT_SHA256
from calibrate_b05_transition import (CONFIG as CAP48_CONFIG, lineage_counts, receipts,
                                      replay, run_command, verify_phase_replay)
from check_b01_population import Pcg
from run_segments import FILES, observation, read_json, read_segment, require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05j-001.md"
SEEDS = range(73001, 73005)
FOCAL_POSITIONS = (1, 5, 9, 13)
ARMS = {"neutral": None, "delete-stage-1": 21, "delete-stage-2": 22}
CONFIG = {**CAP48_CONFIG, "founders": 16}
LATE_START = 1024
END_TICK = 1280


def founder_cells(seed):
    rng = Pcg(seed, 1)
    cells = list(range(CONFIG["width"] * CONFIG["height"]))
    for size in range(len(cells), 1, -1):
        draw = rng.bounded(size)
        cells[size - 1], cells[draw] = cells[draw], cells[size - 1]
    return {founder: cells[founder - 1] for founder in range(1, CONFIG["founders"] + 1)}


def read_anchor(path, locations, focal, arm):
    anchor = read_processing_checkpoint(path / "anchor.state")
    with (path / "anchor.metrics.csv").open(newline="") as stream:
        row, = csv.DictReader(stream)
        baseline = observation(row)
    expected_ancestry = {founder: (0, founder, 0) for founder in locations}
    require(anchor.config == CONFIG and anchor.maintenance == 32 and anchor.lifespan == 192 and
            anchor.tick == anchor.schedule == anchor.activation == 0 and not any(anchor.material) and
            anchor.cells == locations and anchor.ancestry == expected_ancestry and
            anchor.next_id == CONFIG["founders"] + 1, "unexpected initial world")
    require(baseline["live"] == CONFIG["founders"] and baseline["initial"] == CONFIG["founders"] * CONFIG["founder_energy"]
            and baseline["stored"] == baseline["initial"] and
            all(value == 0 for name, value in baseline.items() if name not in ("live", "initial", "stored")),
            "unexpected initial counters")
    parent = anchor.genomes[2 if focal == 1 else 1]
    require(hashlib.sha256(parent).hexdigest() == PARENT_SHA256, "resident is not the registered processor")
    site = ARMS[arm]
    carrier = parent if site is None else parent[:4 * site] + parent[4 * (site + 1):]
    expected = {founder: carrier if founder == focal else parent for founder in locations}
    require(anchor.genomes == expected, "founder genome differs from assignment")
    return anchor, baseline, expected


def audit_window(folder, start, baseline, genotypes, groups, end_tick):
    end = read_processing_checkpoint(folder / FILES[0])
    observed = read_segment(folder, start.tick, end_tick, baseline, "ordinary")
    require(end.tick == end_tick and end.config == start.config and end.maintenance == start.maintenance and
            end.lifespan == start.lifespan and end.schedule == end.activation == 0, "window checkpoint differs")
    require(end.next_id == observed["births"] + CONFIG["founders"] + 1 and len(end.genomes) == observed["live"] and
            all(end.genomes[entity] == genotypes[founder] for entity, (_, founder, _) in end.ancestry.items()),
            "window census or genotype differs")
    admitted, rejected, raw, rejected_raw, first, second, absorbed = (
        b - a for a, b in zip(start.material, end.material, strict=True)
    )
    require(raw == rejected_raw == first == second == 0 and min(admitted, rejected, absorbed) >= 0 and
            admitted + rejected == 16 * CONFIG["width"] * CONFIG["height"] * (end_tick - start.tick) and
            admitted == observed["admitted"] - baseline["admitted"] and
            rejected == observed["rejected"] - baseline["rejected"], "direct-food ledger disagrees")
    counts = lineage_counts(folder / FILES[1], start, end, groups)
    return end, observed, {**counts, "admitted_r0": admitted, "rejected_r0": rejected, "absorbed_r0": absorbed}


def assess_world(path, seed, locations, focal, arm, binary, fixture):
    first, late, full = (path / name for name in ("first", "late", "full"))
    checkpoint = path / "anchor.state"
    if binary is not None:
        path.mkdir(parents=True)
        run_command(fixture, ["establishment-anchor", str(seed), str(focal), arm], checkpoint, path / "anchor.stderr")
        run_command(binary, ["inspect", "--checkpoint", checkpoint], path / "anchor.metrics.csv", path / "inspect.stderr")
        replay(binary, checkpoint, LATE_START, first)
        replay(binary, first / FILES[0], END_TICK - LATE_START, late)
        replay(binary, checkpoint, END_TICK, full)
    verify_phase_replay(first, late, full)
    anchor, baseline, genotypes = read_anchor(path, locations, focal, arm)
    groups = {founder: "focal" if founder == focal else "resident" for founder in locations}
    midpoint, metrics, before = audit_window(first, anchor, baseline, genotypes, groups, LATE_START)
    _, _, last = audit_window(late, midpoint, metrics, genotypes, groups, END_TICK)
    files = {folder.name: receipts(folder, (*FILES, "worker.stderr")) for folder in (first, late, full)}
    files["anchor"] = receipts(path, ("anchor.state", "anchor.metrics.csv", "anchor.stderr", "inspect.stderr"))
    return {"focal_cell": locations[focal], "first": before, "late": last, "files": files,
            "established": last["focal_descendant_births"] >= 8 and last["focal_live"] > 0}


def pooled(worlds, field):
    focal = sum(world["late"][f"focal_{field}"] for world in worlds)
    residents = sum(world["late"][f"resident_{field}"] for world in worlds)
    return focal, residents


def share(counts):
    return Fraction(counts[0], sum(counts)) if sum(counts) else None


def score_block(worlds, seed):
    neutral = [worlds[seed, focal, "neutral"] for focal in FOCAL_POSITIONS]
    neutral_births = pooled(neutral, "descendant_births")
    neutral_share = share(neutral_births)
    results = {}
    for arm in ("delete-stage-1", "delete-stage-2"):
        treated = [worlds[seed, focal, arm] for focal in FOCAL_POSITIONS]
        births, live = (pooled(treated, field) for field in ("descendant_births", "live"))
        birth_share, live_share = share(births), share(live)
        gain = None if birth_share is None or neutral_share is None else birth_share - neutral_share
        established = sum(world["established"] for world in treated)
        floor = all(world["late"]["focal_descendant_births"] + world["late"]["resident_descendant_births"] >= 16
                    for world in neutral + treated)
        results[arm] = {"established_positions": established, "late_births": list(births), "endpoint_live": list(live),
                        "birth_share_gain_pp": None if gain is None else float(100 * gain), "reproduction_floor": floor,
                        "passed": established >= 3 and floor and gain is not None and gain > 0 and
                        live_share is not None and live_share > Fraction(1, CONFIG["founders"])}
    return {"seed": seed, "neutral_births": list(neutral_births), "neutral_endpoint_live": list(pooled(neutral, "live")),
            "neutral_established_positions": sum(world["established"] for world in neutral), "deletions": results}


def evaluate(root, workers, binary=None, fixture=None):
    cases = list(product(SEEDS, FOCAL_POSITIONS, ARMS))
    trajectories = {(seed, focal, arm): f"{seed}-neutral" if arm == "neutral" else f"{seed}-{focal}-{arm}"
                    for seed, focal, arm in cases}
    plan = {"config": CONFIG, "late_start": LATE_START, "end_tick": END_TICK, "deletion_sites": ARMS,
            "assignments": [{"seed": seed, "focal_founder": focal, "arm": arm,
                             "trajectory": trajectories[seed, focal, arm]} for seed, focal, arm in cases]}
    plan_path = root / "plan.json"
    if binary is not None:
        staged_json(plan_path, plan)
    require(read_json(plan_path) == plan, "establishment panel differs from its registration")
    placements = {seed: founder_cells(seed) for seed in SEEDS}
    worlds = {}
    for (seed, focal, arm), trajectory in trajectories.items():
        worker = None if arm == "neutral" and focal != FOCAL_POSITIONS[0] else binary
        worlds[seed, focal, arm] = assess_world(root / trajectory, seed, placements[seed], focal, arm, worker, fixture)
    blocks = [score_block(worlds, seed) for seed in SEEDS]
    passed = [arm for arm in ("delete-stage-1", "delete-stage-2") if all(b["deletions"][arm]["passed"] for b in blocks)]
    return {"id": REGISTRATION.stem, "protocol_sha256": sha256(REGISTRATION), "plan_sha256": sha256(plan_path),
            "workers": workers, "trajectories": len(set(trajectories.values())), "passed_deletions": passed, "blocks": blocks,
            "worlds": {"-".join(map(str, key)): result for key, result in worlds.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--binary", type=Path)
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report_path = args.out / "report.json"
    if args.verify:
        saved = read_json(report_path)
        report = evaluate(args.out, saved["workers"])
        require(report == saved, "recomputed establishment report differs from archive")
    else:
        if args.fixture is None:
            parser.error("a new run requires --fixture")
        binary, fixture = (path.resolve(strict=True) for path in (args.binary, args.fixture))
        args.out.mkdir(parents=True)
        report = evaluate(args.out, {"vm": sha256(binary), "anchor_fixture": sha256(fixture)}, binary, fixture)
        staged_json(report_path, report)
    print(json.dumps({"id": report["id"], "assignments": len(report["worlds"]), "trajectories": report["trajectories"],
                      "passed_deletions": report["passed_deletions"]}, sort_keys=True))


if __name__ == "__main__":
    main()
