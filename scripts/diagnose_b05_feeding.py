#!/usr/bin/env python3
"""Trace or audit local feeding constraints in the registered B05 boundary panel."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import subprocess

from calibrate_b05_supply import BOUNDARY_DOSE, BOUNDARY_SEEDS, evaluate, schedule
from check_b05_bypass import read_rows
from run_segments import require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05e-001.md"
FIELDS = ("seed", "food", "swapped", "tick", "entity", "founder", "action", "requested", "input_stock",
          "output_room", "amount")
# Input and output quanta per unit of work.
ACTIONS = {"absorb": (1, 1), "process-r1": (4, 3), "process-r2": (3, 2)}


def audit_trace(path, rows, *, uptake_cap=32):
    counts = defaultdict(Counter)
    last_tick = {}
    founders = {}
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        require(tuple(reader.fieldnames or ()) == FIELDS, "unexpected feeding trace header")
        for row in reader:
            require(set(row) == set(FIELDS) and None not in row.values(), "invalid feeding trace row")
            seed, swap, tick, entity, founder, request, stock, room, amount = (
                int(row[key]) for key in FIELDS if key not in ("food", "action")
            )
            world = (seed, row["food"], swap)
            require(world in rows and last_tick.get(world, 1) <= tick <= 512 and 1 <= founder <= 4 and entity >= founder,
                    "feeding trace row falls outside its registered world")
            last_tick[world] = tick
            require(founders.setdefault((*world, entity), founder) == founder, "entity changed founder")
            processor = ((founder - 1) % 2 == 0) != bool(swap)
            action = row["action"]
            require(action in ACTIONS and (processor or action == "absorb"), "unexpected action for lineage")
            consumed, produced = ACTIONS[action]
            expected_request = uptake_cap if action == "absorb" else 16
            require(request == expected_request and 0 <= stock <= 256 and
                    0 <= room <= (1024 if action == "absorb" else 256), "feeding request or stock out of bounds")
            by_input, by_output = stock // consumed, room // produced
            require(amount == min(request, by_input, by_output), "feeding action broke local accounting")
            input_limited = amount < request and amount == by_input
            output_limited = amount < request and amount == by_output
            lineage = "processor" if processor else "other"
            observed = counts[world, lineage, action]
            observed.update(calls=1, requested=request, realized=amount, input_limited=int(input_limited),
                            output_limited=int(output_limited), tied=int(input_limited and output_limited),
                            zero=int(amount == 0))
            if action == "absorb" and amount > 32:
                observed["above_32"] += 1
    return counts


def summarize(rows, counts):
    worlds = []
    for world, row in rows.items():
        actions = {lineage: {action: counts[world, lineage, action] for action in ACTIONS}
                   for lineage in ("processor", "other")}
        processor, other = (actions[k] for k in ("processor", "other"))
        require(processor["process-r1"]["calls"] > 0 and processor["process-r2"]["calls"] > 0 and
                processor["absorb"]["calls"] > 0 and other["absorb"]["calls"] > 0,
                "feeding trace omitted a required action")
        first = processor["process-r1"]["realized"]
        second = processor["process-r2"]["realized"]
        require(second == row["stage_two_batches"] and second <= first <= row["admitted_r1"] // 4 and
                sum(actions[k]["absorb"]["realized"] for k in actions) == row["absorbed_r0"],
                "feeding totals disagree with archived material accounting")
        seed, food, swap = world
        worlds.append({"seed": seed, "food": food, "swapped": swap, "lineages": actions})
    return worlds


def primary_summary(worlds):
    primary = defaultdict(lambda: defaultdict(Counter))
    for world in worlds:
        if world["food"] == "r0-5-r1-11-bypass":
            for action in ("process-r1", "absorb"):
                primary[world["seed"]][action].update(world["lineages"]["processor"][action])
    require(primary.keys() == set(BOUNDARY_SEEDS), "mixed bypass blocks are incomplete")
    blocks = []
    for seed, actions in primary.items():
        input_majority = {action: 2 * counts["input_limited"] > counts["calls"]
                          for action, counts in actions.items()}
        blocks.append({"seed": seed, "actions": actions, "input_majority": input_majority})
    if all(all(block["input_majority"].values()) for block in blocks):
        diagnosis = "input_limited_at_conversion_and_uptake"
    elif all(block["input_majority"]["process-r1"] and not block["input_majority"]["absorb"] for block in blocks):
        diagnosis = "conversion_input_limited_without_majority_uptake_limit"
    else:
        diagnosis = "mixed"
    return {"blocks": blocks, "diagnosis": diagnosis}


def analyze(root, archive, fixture_digest):
    original = archive / "boundary.csv"
    replay, feeding, stderr = (root / name for name in ("replay.csv", "feeding.csv", "fixture.stderr"))
    require(replay.read_bytes() == original.read_bytes(), "traced replay differs from the boundary archive")
    rows = read_rows(replay, ("seed", "food", "swapped"))
    require(rows.keys() == schedule(BOUNDARY_SEEDS, (BOUNDARY_DOSE,)).keys(), "unexpected replay inventory")
    counts = audit_trace(feeding, rows)
    worlds = summarize(rows, counts)
    return {"id": REGISTRATION.stem, "protocol_sha256": sha256(REGISTRATION), "fixture_sha256": fixture_digest,
            "boundary_report_sha256": sha256(archive / "report.json"), "primary": primary_summary(worlds),
            "events": sum(count["calls"] for count in counts.values()), "worlds": worlds,
            "files": {path.name: sha256(path) for path in (replay, feeding, stderr)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", type=Path)
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    archive = json.loads((args.boundary / "report.json").read_text(encoding="utf-8"))
    require(evaluate("B05d-002", args.boundary, archive["fixture_sha256"]) == archive, "invalid boundary archive")
    report_path = args.out / "report.json"
    if args.verify:
        saved = json.loads(report_path.read_text(encoding="utf-8"))
        report = analyze(args.out, args.boundary, saved["fixture_sha256"])
        require(report == saved, "recomputed feeding report differs from archive")
    else:
        binary = args.fixture.resolve(strict=True)
        args.out.mkdir(parents=True)
        with (args.boundary / "boundary.plan").open("rb") as plan, (args.out / "replay.csv").open("xb") as output, \
             (args.out / "fixture.stderr").open("xb") as stderr:
            subprocess.run([binary, "trace-panel", args.out / "feeding.csv"], check=True, stdin=plan,
                           stdout=output, stderr=stderr, timeout=60)
        report = analyze(args.out, args.boundary, sha256(binary))
        staged_json(report_path, report)
    print(json.dumps({"id": report["id"], "worlds": len(report["worlds"]), "events": report["events"],
                      "diagnosis": report["primary"]["diagnosis"]}, sort_keys=True))


if __name__ == "__main__":
    main()
