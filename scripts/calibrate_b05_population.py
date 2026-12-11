#!/usr/bin/env python3
"""Run or audit the B05k-001 direct-food population panel."""

import argparse
from collections import Counter
import csv
import hashlib
from itertools import product
import json
from pathlib import Path

from calibrate_b05 import ERRORS, measurable_loss, observe, read_processing_checkpoint
from calibrate_b05_establishment import CONFIG, founder_cells
from calibrate_b05_mutation import PARENT_SHA256, POINT_PPM, STRUCTURAL_PPM
from calibrate_b05_transition import receipts, replay, run_command, verify_segmented_replay
from run_segments import FILES, event_records, observation, read_json, read_segment, require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05k-001.md"
SEEDS = range(74001, 74005)
ARMS = ("native", "mutation-off")
SEGMENT_TICKS = 256
END_TICK = 1280
OBSERVATIONS = (256, 768, 1280)
SAMPLE = 32
PROBE_SEED_BASE = 75000000
SITES = {"delete-stage-1": 21, "delete-stage-2": 22}


def world_config(arm):
    if arm == "mutation-off":
        return CONFIG
    return {**CONFIG, "point_ppm": POINT_PPM, "insert_ppm": STRUCTURAL_PPM, "delete_ppm": STRUCTURAL_PPM}


def config_text(seed, arm):
    config = {**world_config(arm), "processing_enabled": 1, "genome_maintenance_stride": 32, "lifespan_ticks": 192}
    return (f"schema_version = 1\nseed = {seed}\nticks = {END_TICK}\nfounder_program = 5\n"
            "founder_uptake_request = 48\n[world]\n" + "".join(f"{key} = {value}\n" for key, value in config.items()))


def probe_seed(seed, tick):
    return PROBE_SEED_BASE + 4096 * (seed - SEEDS.start) + tick


def launch(binary, folder, seed, arm):
    config = folder / "world.toml"
    config.write_text(config_text(seed, arm), encoding="utf-8")
    anchor = folder / "anchor.state"
    run_command(binary, ["checkpoint", "--config", config, "--out", anchor, "--ticks", "0"],
                folder / "anchor-create.csv", folder / "anchor.stderr")
    run_command(binary, ["inspect", "--checkpoint", anchor], folder / "anchor-metrics.csv", folder / "inspect.stderr")
    previous = anchor
    for tick in range(SEGMENT_TICKS, END_TICK + 1, SEGMENT_TICKS):
        target = folder / str(tick)
        replay(binary, previous, SEGMENT_TICKS, target, birth_genomes=True)
        previous = target / FILES[0]
        if tick in OBSERVATIONS:
            run_command(binary, ["b05-probe", "--checkpoint", previous, "--entities", str(SAMPLE),
                                 "--seed", str(probe_seed(seed, tick)), "--uptake-cap", "48"],
                        target / "probe.json", target / "probe.stderr")
    replay(binary, anchor, END_TICK, folder / "full", birth_genomes=True)


def read_anchor(folder, seed, arm):
    anchor = read_processing_checkpoint(folder / "anchor.state")
    with (folder / "anchor-metrics.csv").open(newline="") as stream:
        row, = csv.DictReader(stream)
        metrics = observation(row)
    locations = founder_cells(seed)
    require(anchor.config == world_config(arm) and anchor.maintenance == 32 and anchor.lifespan == 192 and
            anchor.tick == anchor.schedule == anchor.activation == metrics["tick"] == 0 and not any(anchor.material) and
            anchor.cells == locations and anchor.ancestry == {founder: (0, founder, 0) for founder in locations} and
            anchor.next_id == len(locations) + 1, "founder geometry or configuration differs")
    parent = anchor.genomes[1]
    require(hashlib.sha256(parent).hexdigest() == PARENT_SHA256 and all(g == parent for g in anchor.genomes.values()),
            "founder genome differs from the canonical 48-unit processor")
    require(metrics["live"] == len(locations) and
            metrics["initial"] == metrics["stored"] == len(locations) * anchor.config["founder_energy"] and
            all(value == 0 for key, value in metrics.items() if key not in ("live", "initial", "stored")),
            "initial metrics differ")
    return anchor, metrics


class BirthAudit:
    def __init__(self, anchor, *, late_start=END_TICK - SEGMENT_TICKS):
        self.alive = anchor.ancestry.copy()
        self.genomes = anchor.genomes.copy()
        self.parent = self.genomes[1]
        self.alleles = {self.parent[:4 * site] + self.parent[4 * (site + 1):]: name for name, site in SITES.items()}
        self.origins = {}
        self.carriers = {}
        self.next_id = anchor.next_id
        self.founders = anchor.config["founders"]
        self.lifespan = anchor.lifespan
        self.max_genome = anchor.config["max_genome"]
        self.late_start = late_start

    def birth(self, entity, parent, founder, tick, genome):
        require(entity == self.next_id and parent in self.alive and self.alive[parent][1] == founder,
                "birth ancestry differs")
        require(4 <= len(genome) // 4 <= self.max_genome, "accepted genome is outside configured bounds")
        source = self.genomes[parent]
        self.alive[entity] = (parent, founder, tick)
        self.genomes[entity] = genome
        self.next_id += 1
        if genome in self.alleles:
            if genome == source:
                origin = self.carriers[parent]
                self.origins[origin]["descendant_births"] += 1
                self.origins[origin]["late_descendant_births"] += tick > self.late_start
            else:
                origin = entity
                self.origins[origin] = {"entity": entity, "tick": tick, "parent": parent, "allele": self.alleles[genome],
                                        "canonical_parent": source == self.parent, "descendant_births": 0,
                                        "late_descendant_births": 0}
            self.carriers[entity] = origin
        return genome != source

    def window(self, path, endpoint):
        counts = Counter(births=0, changed_births=0, descendant_births=0, lifespan_deaths=0)
        with path.open(encoding="utf-8") as stream:
            for event in event_records(stream, birth_genomes=True):
                entity, parent, founder, tick = (event[key] for key in ("entity", "parent", "founder", "tick"))
                require(1 <= founder <= self.founders and 0 <= event["cell"] < 256, "invalid lifecycle event")
                if event["type"] == "birth":
                    counts["births"] += 1
                    counts["changed_births"] += self.birth(entity, parent, founder, tick, bytes.fromhex(event["genome"]))
                    counts["descendant_births"] += parent > self.founders
                else:
                    require(event["type"] == "death" and entity in self.alive and
                            self.alive[entity][:2] == (parent, founder), "death ancestry differs")
                    age = tick - self.alive.pop(entity)[2]
                    expires = event.get("cause") == "lifespan"
                    require(0 < age <= self.lifespan + 1 and expires == (age == self.lifespan + 1),
                            "death cause differs from lifespan")
                    counts["lifespan_deaths"] += expires
                    del self.genomes[entity]
                    self.carriers.pop(entity, None)
        require(endpoint.ancestry == self.alive and endpoint.genomes == self.genomes and endpoint.next_id == self.next_id,
                "birth genome history differs from checkpoint census")
        return dict(counts)

    def origin_records(self):
        alive = Counter(self.carriers.values())
        return [{**row, "endpoint_carriers": alive[entity],
                 "established": alive[entity] > 0 and row["late_descendant_births"] >= 8}
                for entity, row in self.origins.items()]


def audit_population_segment(folder, start, metrics, audit, arm):
    tick = int(folder.name)
    end = read_processing_checkpoint(folder / FILES[0])
    terminal = read_segment(folder, start.tick, tick, metrics, "ordinary", birth_genomes=True)
    require(end.tick == tick and end.config == start.config and end.maintenance == start.maintenance and
            end.lifespan == start.lifespan and end.schedule == end.activation == 0 and
            end.next_id == terminal["births"] + start.config["founders"] + 1 and
            len(end.genomes) == terminal["live"], "segment census or configuration differs")
    require(end.offer == (16 * 256 * tick, 0) and end.material[0] == terminal["admitted"] and
            end.material[1] == terminal["rejected"] and not any(end.material[2:6]), "direct-food ledger differs")
    counts = audit.window(folder / FILES[1], end)
    require(arm == "native" or not counts["changed_births"], "mutation-off birth changed genome")
    effort = terminal["instructions"] - metrics["instructions"]
    row = {"tick": tick, "live": terminal["live"], **counts,
           "births_per_1000_instructions": 1000 * counts["births"] / effort if effort else None}
    return end, terminal, row


def audit_world(folder, seed, arm):
    require((folder / "world.toml").read_text(encoding="utf-8") == config_text(seed, arm), "world config differs")
    start, metrics = read_anchor(folder, seed, arm)
    audit = BirthAudit(start)
    segments = [folder / str(t) for t in range(SEGMENT_TICKS, END_TICK + 1, SEGMENT_TICKS)]
    full = folder / "full"
    verify_segmented_replay(segments, full)
    files = {"anchor": receipts(folder, ("world.toml", "anchor.state", "anchor-create.csv", "anchor.stderr",
                                         "anchor-metrics.csv", "inspect.stderr")),
             "full": receipts(full, (*FILES, "worker.stderr"))}
    windows, census = [], []
    for segment in segments:
        tick = int(segment.name)
        end, terminal, row = audit_population_segment(segment, start, metrics, audit, arm)
        census.append(row)
        names = (*FILES, "worker.stderr")
        if tick in OBSERVATIONS:
            sampled = observe(read_json(segment / "probe.json"), segment / FILES[0], SAMPLE, probe_seed(seed, tick),
                              uptake_cap=48)
            windows.append({**sampled, **census[-1], "status": "observed" if sampled["population"] else "extinct"})
            names += ("probe.json", "probe.stderr")
        files[segment.name] = receipts(segment, names)
        start, metrics = end, terminal
    return {"status": "complete", "windows": windows, "census": census, "origins": audit.origin_records(),
            "measurable_loss": measurable_loss(windows), "files": files}


def control_passed(world):
    if world["status"] != "complete":
        return False
    windows = world["windows"]
    return (all(row["status"] == "observed" and row["sampled"] == row["direct_viable"] == row["retained_processing"]
                for row in windows) and
            all(row["direct_viable"] >= 16 and row["descendant_births"] >= 16 for row in (windows[0], windows[-1])))


def evaluate(root, worker_digest, binary=None):
    plan = {"seeds": list(SEEDS), "arms": {arm: world_config(arm) for arm in ARMS}, "end_tick": END_TICK,
            "segment_ticks": SEGMENT_TICKS, "observations": list(OBSERVATIONS), "sample_size": SAMPLE,
            "probe_seed_base": PROBE_SEED_BASE, "worker_sha256": worker_digest}
    plan_path = root / "plan.json"
    if binary is not None:
        staged_json(plan_path, plan)
    require(read_json(plan_path) == plan, "population panel differs from registration")
    worlds = {}
    for seed, arm in product(SEEDS, ARMS):
        name = f"{seed}-{arm}"
        path = root / name
        failure = path / "launch-error.json"
        if binary is not None:
            path.mkdir()
            try:
                launch(binary, path, seed, arm)
            except ERRORS as error:
                staged_json(failure, {"status": "incomplete", "error": str(error)})
        try:
            worlds[name] = read_json(failure) if failure.is_file() else audit_world(path, seed, arm)
        except ERRORS as error:
            worlds[name] = {"status": "audit_failed", "error": str(error)}
    native = sum(worlds[f"{seed}-native"].get("measurable_loss", False) for seed in SEEDS)
    controls = sum(control_passed(worlds[f"{seed}-mutation-off"]) for seed in SEEDS)
    return {"id": REGISTRATION.stem, "worker_sha256": worker_digest, "protocol_sha256": sha256(REGISTRATION),
            "plan_sha256": sha256(plan_path), "native_worlds_meeting_loss": native, "passing_controls": controls,
            "qualified": native == controls == len(SEEDS), "worlds": worlds}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--binary", type=Path)
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    path = args.out / "report.json"
    if args.verify:
        saved = read_json(path)
        report = evaluate(args.out, saved["worker_sha256"])
        require(report == saved, "recomputed population report differs from archive")
    else:
        binary = args.binary.resolve(strict=True)
        args.out.mkdir(parents=True)
        report = evaluate(args.out, sha256(binary), binary)
        staged_json(path, report)
    print(json.dumps({key: report[key] for key in ("id", "native_worlds_meeting_loss", "passing_controls", "qualified")},
                     sort_keys=True))


if __name__ == "__main__":
    main()
