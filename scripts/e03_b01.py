#!/usr/bin/env python3
"""Run and verify the preregistered E03-B01 ordinary baseline panel."""

import argparse
import json
from pathlib import Path
import struct
import subprocess

from calibrate_b01 import collect, config_text
from check_b01_population import audit
from run_segments import event_records, registration_at, require, sha256, staged_json, start, verified_chain

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols/E03-B01-001.json"
REGISTRATIONS = (REGISTRATION.stem, "E03-B01-002")
ERRORS = (OSError, RuntimeError, ValueError, KeyError, TypeError, struct.error, subprocess.SubprocessError)


def schedule(protocol):
    for setting in protocol["settings"]:
        for seed in setting["seeds"]:
            yield setting, seed


def world_protocol(protocol, setting):
    names = ("point_ppm", "insert_ppm", "delete_ppm")
    return {**protocol, "world": {**protocol["world"], **dict(zip(names, setting["ppm"], strict=True))}}


def classify(rows, rule):
    violations = {}
    reference = set(rows[0].get("viable_parent_catalogue", []))
    catalogue = set(rule["catalogue"])
    for index, row in enumerate(rows):
        flags = []
        if row["status"] != "verified":
            flags.append(row["status"])
        else:
            if row["live_entities"] < rule["min_live"] or row["descendant_births"] < rule["min_descendant_births"]:
                flags.append("reproduction_below_floor")
            viable = row["sampled"] - row["parent_categories"]["parent_nonviable"]
            observed = set(row["viable_parent_catalogue"])
            if viable < rule["min_viable_parents"]:
                flags.append("coverage_below_floor")
            if not index:
                if not reference:
                    flags.append("reference_unobserved")
                if reference == catalogue:
                    flags.append("catalogue_exhausted_at_reference")
            else:
                if observed - reference and rows[0]["status"] == "verified":
                    flags.append("new_sentinel_observed")
                if reference - observed:
                    flags.append("reference_sentinel_unobserved")
                attempts = row["attempts_with_viable_parent_and_headroom"]
                valid = attempts - row["invalid_attempts_with_headroom"]
                live_edits = row["viable_edits_with_headroom"]
                gains = row["retained_gains_with_headroom"]
                if attempts < rule["min_headroom_attempts"]:
                    flags.append("headroom_attempts_below_floor")
                if attempts and 100 * gains >= rule["j_upper_percent_exclusive"] * attempts:
                    flags.append("retained_gain_fraction_at_or_above_ceiling")
                if not live_edits:
                    flags.append("no_viable_edits")
                elif 2 * live_edits >= valid:
                    flags.append("destructive_minority_or_tie")
        if flags:
            violations[str(row["tick"])] = flags
    return {"eligible": not violations, "violations_by_tick": violations}


def commits_at(folder):
    trajectory = folder / "trajectory"
    registration, digest = registration_at(trajectory)
    chain, _ = verified_chain(trajectory, registration, digest)
    return {commit.manifest["end_tick"]: commit for commit in chain}


def descendant_births(commit, founders):
    with (commit.folder / "events.jsonl").open(encoding="utf-8") as stream:
        return sum(event["type"] == "birth" and event["parent"] > founders
                   for event in event_records(stream))


def probe_seed(protocol, index, tick):
    return protocol["probe_seed_base"] + 4096 * index + tick


def run_world(folder, binary, protocol, index, seed):
    folder.mkdir()
    config = folder / "world.toml"
    config.write_text(config_text(seed, protocol), encoding="utf-8")
    ticks = protocol["checkpoint_ticks"]
    trajectory = folder / "trajectory"
    try:
        start(trajectory, binary, config, ticks[-1], ticks[0])
    except ERRORS as error:
        (folder / "trajectory.error.txt").write_text(str(error) + "\n", encoding="utf-8")
    try:
        commits = commits_at(folder)
    except ERRORS as error:
        (folder / "verification.error.txt").write_text(str(error) + "\n", encoding="utf-8")
        commits = {}
    for tick in ticks:
        if tick not in commits:
            staged_json(folder / f"tick-{tick}.json", {"status": "missing"})
            continue
        target = folder / f"tick-{tick}"
        try:
            row = collect(binary, target, commits[tick], protocol, probe_seed(protocol, index, tick))
            row["probe_sha256"] = sha256(target / "probe.json")
            row["descendant_births"] = descendant_births(commits[tick], protocol["world"]["founders"])
        except ERRORS as error:
            row = {"status": "failed", "detail": str(error)}
        staged_json(folder / f"tick-{tick}.json", row)


def verify_world(folder, commits, protocol, index):
    rows = []
    for tick in protocol["checkpoint_ticks"]:
        record = folder / f"tick-{tick}.json"
        row = json.loads(record.read_bytes()) if record.exists() else {"status": "unstarted"}
        if row["status"] in ("verified", "extinct"):
            anchor = commits[tick]
            checkpoint = anchor.checkpoint
            source = folder / f"tick-{tick}" / "probe.json"
            require(row["probe_sha256"] == sha256(source) and
                    row["commit_sha256"] == anchor.digest and
                    row["checkpoint_sha256"] == sha256(checkpoint), "evidence digest mismatch")
            seed = probe_seed(protocol, index, tick)
            replay = audit(checkpoint, json.loads(source.read_bytes()), protocol["entities"],
                           protocol["edits_per_operator"], seed)
            expected_status = "verified" if replay["live_entities"] else "extinct"
            require(row["probe_seed"] == seed and row["status"] == expected_status and
                    row["descendant_births"] == descendant_births(anchor, protocol["world"]["founders"]) and
                    all(row[key] == value for key, value in replay.items()), "observations disagree")
        rows.append({"tick": tick, **row})
    return rows


def summarize(root, protocol):
    worlds = []
    for index, (setting, seed) in enumerate(schedule(protocol)):
        folder = root / f"{setting['id']}-{seed}"
        local = world_protocol(protocol, setting)
        commits = {}
        registered = folder / "trajectory" / "run.json"
        if registered.exists() and not (folder / "verification.error.txt").exists():
            require((folder / "world.toml").read_text() == config_text(seed, local),
                    "world config differs from schedule")
            run_reg, _ = registration_at(folder / "trajectory")
            provenance = json.loads((root / "provenance.json").read_bytes())
            require(run_reg["binary_sha256"] == provenance["binary_sha256"] and
                    run_reg["config"] == config_text(seed, local), "worker registration differs from schedule")
            commits = commits_at(folder)
        rows = verify_world(folder, commits, local, index)
        decision = classify(rows, protocol["eligibility"])
        anchor = commits[rows[-1]["tick"]] if decision["eligible"] else None
        candidate = None if anchor is None else {
            "checkpoint": str(anchor.checkpoint.relative_to(root)),
            "commit_sha256": anchor.digest,
            "checkpoint_sha256": rows[-1]["checkpoint_sha256"],
        }
        worlds.append({"setting": setting["id"], "world_seed": seed, **decision,
                       "candidate": candidate, "windows": rows})
    return {"ready_cohort": select_cohort(worlds, protocol), "worlds": worlds}


def select_cohort(worlds, protocol):
    size = protocol["eligibility"]["cohort_size"]
    selection = protocol.get("cohort_selection", "exact")
    require(selection in ("exact", "first_eligible"), "unknown cohort selection rule")
    eligible = {(world["setting"], world["world_seed"]) for world in worlds if world["eligible"]}
    for setting in protocol["settings"]:
        cohort = [seed for seed in setting["seeds"] if (setting["id"], seed) in eligible]
        if len(cohort) == size or (selection == "first_eligible" and len(cohort) > size):
            return {"setting": setting["id"], "seeds": cohort[:size]}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "verify"])
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--registration", choices=REGISTRATIONS,
                        help="registration for a new run (default: E03-B01-001)")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    root = args.out.resolve()
    if args.action == "run":
        if args.binary is None:
            parser.error("run requires --binary")
        binary = args.binary.resolve(strict=True)
        registration = REGISTRATION.with_stem(args.registration or REGISTRATION.stem)
        root.mkdir(parents=True)
        (root / "registration.json").write_bytes(registration.read_bytes())
        staged_json(root / "provenance.json", {"registration_sha256": sha256(root / "registration.json"),
                                              "binary_sha256": sha256(binary)})
        protocol = json.loads((root / "registration.json").read_bytes())
        for index, (setting, seed) in enumerate(schedule(protocol)):
            run_world(root / f"{setting['id']}-{seed}", binary, world_protocol(protocol, setting), index, seed)
    elif args.registration is not None:
        parser.error("verify uses the registration saved with the run")
    protocol = json.loads((root / "registration.json").read_bytes())
    provenance = json.loads((root / "provenance.json").read_bytes())
    require(sha256(root / "registration.json") == provenance["registration_sha256"],
            "registration digest mismatch")
    summary = summarize(root, protocol)
    if args.action == "run":
        staged_json(root / "decisions.json", summary)
    else:
        require(summary == json.loads((root / "decisions.json").read_bytes()), "saved decisions differ")
    print(json.dumps({"worlds": len(summary["worlds"]), "eligible": sum(w["eligible"] for w in summary["worlds"]),
                      "ready_cohort": summary["ready_cohort"]}, sort_keys=True))


if __name__ == "__main__":
    main()
