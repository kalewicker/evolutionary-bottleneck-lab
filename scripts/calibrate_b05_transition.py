#!/usr/bin/env python3
"""Run or audit the B05g-001 staged food transition."""

import argparse
from collections import Counter
import csv
from fractions import Fraction
from itertools import product
from pathlib import Path
import subprocess

from calibrate_b05 import read_processing_checkpoint
from calibrate_b05_supply import reproduced, summarize_pair
from run_segments import FILES, event_records, observation, read_json, read_segment, require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05g-001.md"
SEEDS = range(71001, 71005)
ANCHOR_TICK = 128
PHASE_TICKS = 256
SCHEDULES = {
    "fixed": (0, (16, 0), (16, 0)),
    "mixed-5-11": (3, (12, 4), (5, 11)),
    "yield-sham-5-11": (4, (14, 0), (11, 0)),
    "direct-match-5-11": (5, (12, 0), (5, 0)),
}
ARMS = {"bypass": tuple(SCHEDULES), "mask": ("mixed-5-11", "direct-match-5-11")}
CONFIG = {"width": 16, "height": 16, "founders": 4, "quantum": 4, "max_genome": 256, "max_memory_words": 256,
          "founder_energy": 128, "child_energy": 128, "energy_cap": 1024, "resource_cap": 256,
          "influx": 16, "influx_r1": 0, "source_stride": 1, "uptake_cap": 48,
          "point_ppm": 0, "insert_ppm": 0, "delete_ppm": 0}
MATERIAL = ("admitted_r0", "rejected_r0", "admitted_r1", "rejected_r1", "stage_one_batches",
            "stage_two_batches", "absorbed_r0")


def run_command(binary, args, output, errors):
    with output.open("xb") as data, errors.open("xb") as stderr:
        subprocess.run([binary, *args], check=True, stdout=data, stderr=stderr, timeout=60)


def processor_lineage(founder, swapped):
    return (founder % 2 == 1) != bool(swapped)


def read_anchor(path, swapped):
    state = read_processing_checkpoint(path / "anchor.state")
    with (path / "anchor.metrics.csv").open(newline="") as stream:
        row, = csv.DictReader(stream)
        metrics = observation(row)
    require(state.config == CONFIG and state.maintenance == 32 and state.lifespan == 192,
            "ancestor uses different world settings")
    require(state.schedule == state.activation == 0 and state.offer == (16 * 256 * ANCHOR_TICK, 0) and
            state.tick == metrics["tick"] == ANCHOR_TICK and len(state.genomes) == metrics["live"] and
            state.next_id == 5 + metrics["births"], "ancestor does not match the registered run-in")
    genomes = {}
    for entity, (_, founder, _) in state.ancestry.items():
        code = state.genomes[entity]
        group = processor_lineage(founder, swapped)
        require(1 <= founder <= CONFIG["founders"] and len(code) == 100 and code[:4] == bytes((1, 0, 0, 48)) and
                code == genomes.setdefault(group, code), "ancestor genotypes disagree")
    require(len(set(genomes.values())) == len(genomes), "ancestor lineages have identical genomes")
    return state, metrics, genomes


def replay(binary, checkpoint, ticks, target, schedule="fixed", *, birth_genomes=False):
    target.mkdir()
    args = ["resume", "--checkpoint", checkpoint, "--ticks", str(ticks), "--out", target / FILES[0]]
    if schedule != "fixed":
        args.extend(("--food-schedule", schedule))
    args.extend(("--events", target / FILES[1]))
    if birth_genomes:
        args.append("--birth-genomes")
    run_command(binary, args, target / FILES[2], target / "worker.stderr")


def lineage_counts(path, start, end, groups):
    alive = start.ancestry.copy()
    next_id = start.next_id
    counts = Counter()
    cell_count = start.config["width"] * start.config["height"]
    with path.open(encoding="utf-8") as stream:
        for event in event_records(stream):
            entity, parent, founder, tick = (event[key] for key in ("entity", "parent", "founder", "tick"))
            require(founder in groups and 0 <= event["cell"] < cell_count, "invalid lineage observation")
            group = groups[founder]
            if event["type"] == "birth":
                require(entity == next_id and parent in alive and alive[parent][1] == founder,
                        "birth disagrees with ancestry")
                alive[entity] = (parent, founder, tick)
                next_id += 1
                counts[f"{group}_births"] += 1
                counts[f"{group}_descendant_births"] += parent > start.config["founders"]
            else:
                require(event["type"] == "death" and entity in alive and alive[entity][:2] == (parent, founder),
                        "death disagrees with ancestry")
                age = tick - alive.pop(entity)[2]
                expected_age = start.lifespan + 1
                require(0 < age <= expected_age and (age == expected_age) == (event.get("cause") == "lifespan"),
                        "expiry disagrees with recorded age")
                counts[f"{group}_deaths"] += 1
    require(alive == end.ancestry and next_id == end.next_id, "events disagree with the endpoint census")
    for group in dict.fromkeys(groups.values()):
        for field in ("births", "descendant_births", "deaths"):
            counts.setdefault(f"{group}_{field}", 0)
        counts[f"{group}_live"] = sum(groups[founder] == group for _, founder, _ in alive.values())
    return dict(counts)


def audit_phase(folder, start, metrics, genomes, swapped, schedule, offer):
    end = read_processing_checkpoint(folder / FILES[0])
    expect_tick = start.tick + PHASE_TICKS
    terminal = read_segment(folder, start.tick, expect_tick, metrics, "ordinary")
    require((end.tick, end.config, end.maintenance, end.lifespan, end.schedule, end.activation) ==
            (expect_tick, start.config, start.maintenance, start.lifespan, schedule, ANCHOR_TICK if schedule else 0),
            "saved phase uses different settings or schedule")
    require(end.next_id == terminal["births"] + 5 and len(end.genomes) == terminal["live"] and
            all(end.genomes[entity] == genomes[processor_lineage(founder, swapped)]
                for entity, (_, founder, _) in end.ancestry.items()), "phase census or genotypes disagree")
    delta = dict(zip(MATERIAL, (b - a for a, b in zip(start.material, end.material, strict=True)), strict=True))
    measured_offer = tuple(b - a for a, b in zip(start.offer, end.offer, strict=True))
    require(min(delta.values()) >= 0 and measured_offer == tuple(rate * 256 * PHASE_TICKS for rate in offer),
            "saved phase material differs from the registered offer")
    require(terminal["admitted"] - metrics["admitted"] == delta["admitted_r0"] + delta["admitted_r1"] and
            terminal["rejected"] - metrics["rejected"] == delta["rejected_r0"] + delta["rejected_r1"],
            "material and energy accounting disagree")
    require(offer[1] or (delta["stage_one_batches"] == delta["stage_two_batches"] == 0),
            "direct-only branch converted raw food")
    groups = {i: "processor" if processor_lineage(i, swapped) else "other" for i in range(1, CONFIG["founders"] + 1)}
    counts = lineage_counts(folder / FILES[1], start, end, groups)
    return end, terminal, {**counts, **delta}


def receipts(path, names):
    return {name: sha256(path / name) for name in names}


def verify_segmented_replay(segments, full):
    header, metrics = (full / FILES[2]).read_bytes().split(b"\n", 1)
    events = b"".join((folder / FILES[1]).read_bytes() for folder in segments)
    chunks = [(folder / FILES[2]).read_bytes().split(b"\n", 1) for folder in segments]
    require((segments[-1] / FILES[0]).read_bytes() == (full / FILES[0]).read_bytes() and
            events == (full / FILES[1]).read_bytes() and all(name == header for name, _ in chunks) and
            b"".join(payload for _, payload in chunks) == metrics, "checkpoint replay changed the trajectory")


def verify_phase_replay(first, second, full):
    verify_segmented_replay((first, second), full)


def assess_branch(path, anchor, baseline, genomes, swapped, schedule, binary):
    parent = path.parent / "anchor.state"
    early, late, full = (path / label for label in ("early", "late", "full"))
    if binary is not None:
        path.mkdir()
        replay(binary, parent, PHASE_TICKS, early, schedule)
        replay(binary, early / FILES[0], PHASE_TICKS, late)
        replay(binary, parent, 2 * PHASE_TICKS, full, schedule)
    verify_phase_replay(early, late, full)
    policy, early_offer, late_offer = SCHEDULES[schedule]
    middle, middle_metrics, first = audit_phase(early, anchor, baseline, genomes, swapped, policy, early_offer)
    _, _, second = audit_phase(late, middle, middle_metrics, genomes, swapped, policy, late_offer)
    return {"early": first, "late": second,
            "files": {folder.name: receipts(folder, (*FILES, "worker.stderr")) for folder in (early, late, full)}}


def processor_share(pair):
    total = pair["processor_births"] + pair["other_births"]
    return Fraction(pair["processor_births"], total) if total else None


def score_block(branches, seed):
    def pair(opponent, schedule, phase):
        return [branches[seed, opponent, swapped, schedule][phase] for swapped in (0, 1)]

    comparisons = {f"{opponent}/{schedule}": {phase: summarize_pair(pair(opponent, schedule, phase))
                                             for phase in ("early", "late")}
                   for opponent, arms in ARMS.items() for schedule in arms}
    late = {key: value["late"] for key, value in comparisons.items()}
    mixed, mask = (late[f"{opponent}/mixed-5-11"] for opponent in ARMS)
    sham, fixed, direct = (late[f"bypass/{name}"] for name in ("yield-sham-5-11", "fixed", "direct-match-5-11"))
    shares = {name: processor_share(late[f"bypass/{name}"]) for name in ARMS["bypass"]}
    mixed_share, sham_share = shares["mixed-5-11"], shares["yield-sham-5-11"]
    mask_direct = pair("mask", "direct-match-5-11", "late")
    gates = {
        "mixed_bypass": mixed_share is not None and mixed_share >= Fraction(55, 100) and
        reproduced(mixed, "processor", "other") and mixed["conversion_both_placements"] and
        comparisons["bypass/mixed-5-11"]["early"]["conversion_both_placements"],
        "mixed_mask": mask["processor_births"] > mask["other_births"] and reproduced(mask, "processor") and
        mask["conversion_both_placements"] and comparisons["mask/mixed-5-11"]["early"]["conversion_both_placements"],
        "yield_sham": sham["other_births"] > sham["processor_births"] and reproduced(sham, "processor", "other"),
        "fixed": fixed["other_births"] > fixed["processor_births"] and reproduced(fixed, "processor", "other"),
        "mixed_vs_same_direct": mixed["processor_births"] > direct["processor_births"],
        "direct_mask_parity": all(mask_direct[i]["processor_births"] == mask_direct[1-i]["other_births"]
                                  for i in (0, 1)),
    }
    return {"seed": seed, "comparisons": comparisons, "gates": gates, "passed": all(gates.values()),
            "late_processor_share_pct": {name: None if share is None else float(100 * share)
                                         for name, share in shares.items()},
            "mixed_minus_sham_pp": (None if mixed_share is None or sham_share is None
                                    else float(100 * (mixed_share - sham_share)))}


def evaluate(root, workers, binary=None, fixture=None):
    cases = list(product(SEEDS, ARMS, (0, 1)))
    plan = {"fork_tick": ANCHOR_TICK, "phase_ticks": PHASE_TICKS, "config": CONFIG,
            "offers": {name: [list(early), list(late)] for name, (_, early, late) in SCHEDULES.items()},
            "cases": [{"seed": seed, "opponent": opponent, "swapped": swap, "arms": list(ARMS[opponent])}
                      for seed, opponent, swap in cases]}
    plan_path = root / "plan.json"
    if binary is not None:
        staged_json(plan_path, plan)
    require(read_json(plan_path) == plan, "transition plan differs from the registered panel")
    anchors, branches = {}, {}
    for seed, opponent, swap in cases:
        name = f"{seed}-{opponent}-{swap}"
        path = root / name
        if binary is not None:
            path.mkdir()
            run_command(fixture, ["transition-anchor", str(seed), opponent, str(swap)],
                        path / "anchor.state", path / "anchor.stderr")
            run_command(binary, ["inspect", "--checkpoint", path / "anchor.state"],
                        path / "anchor.metrics.csv", path / "inspect.stderr")
        state, baseline, genomes = read_anchor(path, swap)
        anchors[name] = {"live": baseline["live"], "births": baseline["births"],
                         "files": receipts(path, ("anchor.state", "anchor.metrics.csv", "anchor.stderr", "inspect.stderr"))}
        for schedule in ARMS[opponent]:
            data = assess_branch(path / schedule, state, baseline, genomes, swap, schedule, binary)
            branches[seed, opponent, swap, schedule] = data
    blocks = [score_block(branches, seed) for seed in SEEDS]
    return {"id": REGISTRATION.stem, "workers": workers, "protocol_sha256": sha256(REGISTRATION),
            "plan_sha256": sha256(plan_path), "passed": all(block["passed"] for block in blocks), "blocks": blocks,
            "anchors": anchors, "branches": {"-".join(map(str, key)): value for key, value in branches.items()}}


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
        require(report == saved, "recomputed transition report differs from the archive")
    else:
        if args.fixture is None:
            parser.error("a new run requires --fixture")
        binary, fixture = (path.resolve(strict=True) for path in (args.binary, args.fixture))
        args.out.mkdir(parents=True)
        workers = {"vm": sha256(binary), "anchor_fixture": sha256(fixture)}
        report = evaluate(args.out, workers, binary, fixture)
        staged_json(report_path, report)
    print(f"{report['id']} passed={str(report['passed']).lower()} "
          f"anchors={len(report['anchors'])} branches={len(report['branches'])}")


if __name__ == "__main__":
    main()
