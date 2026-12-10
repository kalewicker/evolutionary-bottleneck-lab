#!/usr/bin/env python3
"""Extend or audit the pinned B05g-001 trajectories for B05h-001."""

import argparse
from collections import Counter, defaultdict, deque
import csv
import hashlib
from itertools import product
from pathlib import Path

from calibrate_b05 import read_processing_checkpoint
from calibrate_b05_transition import (ANCHOR_TICK, ARMS, PHASE_TICKS, SCHEDULES, SEEDS, audit_phase,
                                      evaluate as verify_parent, processor_lineage, processor_share, read_anchor,
                                      receipts, replay, score_block, verify_phase_replay)
from run_segments import FILES, event_records, observation, read_json, require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05h-001.md"
ENDPOINT_INVENTORY_SHA256 = "22d8cbfc9d7605fe10573ea87cd4f7604b0429bd2241ac87931ec67b9df87b16"
FIRST_FINAL_TICK = ANCHOR_TICK + PHASE_TICKS
START_TICK = FIRST_FINAL_TICK + PHASE_TICKS
STOP_TICK = START_TICK + PHASE_TICKS
LINEAGES = ("processor", "other")


def terminal_metrics(path):
    with path.open(newline="") as stream:
        row, = deque(csv.DictReader(stream), maxlen=1)
    return observation(row)


def activation_counts(folder, start, metrics, swapped):
    by_tick = defaultdict(Counter)
    with (folder / FILES[1]).open(encoding="utf-8") as stream:
        for event in event_records(stream):
            group = "processor" if processor_lineage(event["founder"], swapped) else "other"
            changes = by_tick[event["tick"]]
            changes[group, event["type"]] += 1
            if event.get("cause") == "lifespan":
                changes[group, "expire"] += 1
    live = Counter("processor" if processor_lineage(founder, swapped) else "other"
                   for _, founder, _ in start.ancestry.values())
    require(sum(live.values()) == metrics["live"], "activation tally starts from a different census")
    totals = Counter(dict.fromkeys(LINEAGES, 0))
    previous = metrics["activations"]
    with (folder / FILES[2]).open(newline="") as stream:
        for row in csv.DictReader(stream):
            changes = by_tick[int(row["tick"])]
            activated = {group: live[group] - changes[group, "expire"] for group in LINEAGES}
            current = int(row["activations"])
            require(min(activated.values()) >= 0 and sum(activated.values()) == current - previous,
                    "lineage activations differ from tick metrics")
            totals.update(activated)
            previous = current
            for group in LINEAGES:
                live[group] += changes[group, "birth"] - changes[group, "death"]
            require(min(live[group] for group in LINEAGES) >= 0 and sum(live.values()) == int(row["live"]),
                    "activation tally disagrees with tick census")
    return {f"{group}_activations": totals[group] for group in LINEAGES}


def assess_continuation(path, parent, originals, genomes, swapped, schedule, binary):
    first, source = (parent / phase for phase in ("early", "late"))
    continued, replayed = (path / name for name in ("continued", "full-final"))
    if binary is not None:
        path.mkdir(parents=True)
        replay(binary, source / FILES[0], PHASE_TICKS, continued)
        replay(binary, first / FILES[0], 2 * PHASE_TICKS, replayed)
    verify_phase_replay(source, continued, replayed)
    middle, start = (read_processing_checkpoint(folder / FILES[0]) for folder in (first, source))
    require((middle.tick, start.tick) == (FIRST_FINAL_TICK, START_TICK), "saved final-ration window differs")
    middle_metrics, baseline = (terminal_metrics(folder / FILES[2]) for folder in (first, source))
    policy, _, offer = SCHEDULES[schedule]
    _, _, second = audit_phase(continued, start, baseline, genomes, swapped, policy, offer)
    return {"early": {**originals["late"], **activation_counts(source, middle, middle_metrics, swapped)},
            "late": {**second, **activation_counts(continued, start, baseline, swapped)},
            "files": {folder.name: receipts(folder, (*FILES, "worker.stderr")) for folder in (continued, replayed)}}


def summarize_block(branches, seed):
    block = score_block(branches, seed)
    for opponent, schedules in ARMS.items():
        for schedule in schedules:
            comparison = block["comparisons"][f"{opponent}/{schedule}"]
            for phase, counts in comparison.items():
                for group in LINEAGES:
                    field = f"{group}_activations"
                    exposures = sum(branches[seed, opponent, swap, schedule][phase][field] for swap in (0, 1))
                    counts[field] = exposures
                    counts[f"{group}_births_per_1000_activations"] = (
                        1000 * counts[f"{group}_births"] / exposures if exposures else None
                    )
    mixed = block["comparisons"]["bypass/mixed-5-11"]
    before, after = (processor_share(mixed[phase]) for phase in ("early", "late"))
    block["mixed_processor_majority"] = after is not None and after > 0.5
    block["mixed_share_change_pp"] = None if before is None or after is None else float(100 * (after - before))
    return block


def evaluate(root, archive, worker_digest, binary=None):
    source_report = archive / "report.json"
    source = read_json(source_report)
    require(source == verify_parent(archive, source["workers"]), "invalid parent transition archive")
    endpoints = {key: source["branches"][key]["files"]["late"][FILES[0]] for key in sorted(source["branches"])}
    inventory = "".join(f"{key} {value}\n" for key, value in endpoints.items()).encode("ascii")
    require(hashlib.sha256(inventory).hexdigest() == ENDPOINT_INVENTORY_SHA256, "different parent endpoint inventory")
    plan = {"archive_report_sha256": sha256(source_report), "worker_sha256": worker_digest,
            "windows": {"early": [FIRST_FINAL_TICK + 1, START_TICK], "late": [START_TICK + 1, STOP_TICK]},
            "assigned_endpoints": endpoints}
    plan_path = root / "plan.json"
    if binary is not None:
        staged_json(plan_path, plan)
    require(read_json(plan_path) == plan, "extension plan differs from the pinned panel")
    branches = {}
    for seed, opponent, swap in product(SEEDS, ARMS, (0, 1)):
        case = f"{seed}-{opponent}-{swap}"
        _, _, genomes = read_anchor(archive / case, swap)
        for schedule in ARMS[opponent]:
            record = source["branches"][f"{case}-{schedule}"]
            branch = assess_continuation(root / case / schedule, archive / case / schedule,
                                         record, genomes, swap, schedule, binary)
            branches[seed, opponent, swap, schedule] = branch
    blocks = [summarize_block(branches, seed) for seed in SEEDS]
    return {"id": REGISTRATION.stem, "protocol_sha256": sha256(REGISTRATION), "plan_sha256": sha256(plan_path),
            "worker_sha256": worker_digest, "passed": all(block["passed"] for block in blocks), "blocks": blocks,
            "branches": {"-".join(map(str, key)): value for key, value in branches.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--binary", type=Path)
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    path = args.out / "report.json"
    if args.verify:
        saved = read_json(path)
        report = evaluate(args.out, args.archive, saved["worker_sha256"])
        require(report == saved, "recomputed delay diagnosis differs from archive")
    else:
        binary = args.binary.resolve(strict=True)
        args.out.mkdir(parents=True)
        report = evaluate(args.out, args.archive, sha256(binary), binary)
        staged_json(path, report)
    majority = sum(block["mixed_processor_majority"] for block in report["blocks"])
    print(f"{report['id']} passed={str(report['passed']).lower()} "
          f"majority_blocks={majority}/{len(report['blocks'])} branches={len(report['branches'])}")


if __name__ == "__main__":
    main()
