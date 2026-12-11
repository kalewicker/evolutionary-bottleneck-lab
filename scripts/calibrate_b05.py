#!/usr/bin/env python3
"""Run and audit the B05 loss calibration and fixed transition fixture."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

from check_b01_population import Pcg
from run_segments import (FILES, event_records, read_json, registration_at,
                          require, sha256, staged_json, start, verified_chain)

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols/B05b-001.json"
REGISTRATIONS = (REGISTRATION.stem, "B05b-002")
ARENA_SEEDS = (62001, 62002)
ERRORS = (OSError, ValueError, RuntimeError, KeyError, TypeError, struct.error, subprocess.SubprocessError)


@dataclass(frozen=True)
class ProcessingCheckpoint:
    config: dict[str, int]
    tick: int
    next_id: int
    genomes: dict[int, bytes]
    ancestry: dict[int, tuple[int, int, int]]
    cells: dict[int, int]
    maintenance: int
    schedule: int
    activation: int
    material: tuple[int, ...]
    lifespan: int

    @property
    def offer(self):
        return self.material[0] + self.material[1], self.material[2] + self.material[3]


def read_processing_checkpoint(path):
    raw = path.read_bytes()
    magic, version, vm = struct.unpack_from("<8sII", raw)
    require((magic, vm) == (b"EBLSTATE", 1) and version in (3, 4, 5), "expected processing checkpoint")
    checksum, = struct.unpack_from("<I", raw, len(raw) - 4)
    require(zlib.crc32(raw[:-4]) == checksum, "processing checkpoint checksum differs")
    fields = ("width height founders quantum max_genome max_memory_words founder_energy child_energy energy_cap "
              "resource_cap influx source_stride uptake_cap point_ppm insert_ppm delete_ppm influx_r1").split()
    config = dict(zip(fields, struct.unpack_from("<17I", raw, 16), strict=True))
    tick, next_id = struct.unpack_from("<QQ", raw, 84)
    material = struct.unpack_from("<7Q", raw, 220)
    offset = 276 + 24 * config["width"] * config["height"]
    count, = struct.unpack_from("<I", raw, offset)
    offset += 4
    genomes, ancestry, cells = {}, {}, {}
    for _ in range(count):
        entity, parent, founder, born_at, cell = struct.unpack_from("<4QI", raw, offset)
        ancestry[entity] = (parent, founder, born_at)
        cells[entity] = cell
        offset += 80
        for field in range(4):
            length, = struct.unpack_from("<I", raw, offset)
            start = offset + 4
            offset = start + 4 * length
            if field == 2:
                genomes[entity] = raw[start:offset]
    maintenance, schedule, activation = (0, 0, 0)
    if version >= 4:
        maintenance, schedule, activation = struct.unpack_from("<IIQ", raw, offset)
        offset += 16
    lifespan = 0
    if version == 5:
        lifespan, = struct.unpack_from("<I", raw, offset)
        require(lifespan > 0, "invalid checkpoint lifespan")
        offset += 4
    require(offset + 8 == len(raw) and len(genomes) == count, "processing inventory length differs")
    return ProcessingCheckpoint(config, tick, next_id, genomes, ancestry, cells, maintenance, schedule, activation,
                                material, lifespan)


def decode(path):
    state = read_processing_checkpoint(path)
    lengths = {entity: len(genome) // 4 for entity, genome in state.genomes.items()}
    return (state.tick, lengths, state.maintenance, state.schedule, state.activation, state.offer,
            state.material, state.lifespan)


def observe(report, checkpoint, count, seed, *, uptake_cap=None):
    tick, genomes, stride, *_ = decode(checkpoint)
    require((report["schema"], report["assay"], report["tick"], report["population"], report["seed"],
             report["requested"], report["maintenance_stride"]) ==
            (1, "b05-pathway-v1", tick, len(genomes), seed, count, stride), "probe inputs disagree")
    require(report.get("uptake_cap") == uptake_cap, "probe uptake cap disagrees")
    rng = Pcg(seed, 4)
    ids = sorted(genomes)
    sampled = min(count, len(ids))
    for i in range(sampled):
        j = i + rng.bounded(len(ids) - i)
        ids[i], ids[j] = ids[j], ids[i]
    require([row["entity"] for row in report["rows"]] == ids[:sampled], "wrong sampled entities")
    viable = retained = 0
    for row in report["rows"]:
        require(row["genome_length"] == genomes[row["entity"]], "wrong sampled genome length")
        trials = row["trials"]
        require(tuple(t["seed"] for t in trials) == ARENA_SEEDS, "wrong arena seeds")
        for trial in trials:
            require(0 < trial["raw_ticks"] <= 256 and 0 <= trial["direct_grandchild_tick"] <= 256 and
                    0 <= trial["raw_derived_uptake"] <= 2 * trial["stage_two_batches"] <=
                    2 * trial["stage_one_batches"], "raw pathway accounting disagrees")
        reproduced = all(t["direct_grandchild_tick"] > 0 for t in trials)
        pathway = all(t["raw_derived_uptake"] > 0 for t in trials)
        viable += reproduced
        retained += reproduced and pathway
    return {"sampled": sampled, "direct_viable": viable, "retained_processing": retained,
            "population": len(genomes)}


def measurable_loss(windows):
    reference, endpoint = windows[0], windows[-1]
    if not (all(row["status"] == "observed" for row in windows) and
            all(row["direct_viable"] >= 16 and row["descendant_births"] >= 16 for row in (reference, endpoint))):
        return False
    start = Fraction(reference["retained_processing"], reference["direct_viable"])
    end = Fraction(endpoint["retained_processing"], endpoint["direct_viable"])
    return start >= Fraction(3, 4) and start - end >= Fraction(1, 4)


def launch(binary, *args):
    return subprocess.run([binary, *args], capture_output=True, check=True, timeout=60).stdout


def transition_fixture(binary, root, *, boundary_schedules=False):
    root.mkdir()
    config = root / "world.toml"
    config.write_text("schema_version = 1\nseed = 61001\nfounder_program = 3\nticks = 128\n"
                      "[world]\nwidth = 8\nheight = 8\nfounders = 4\nprocessing_enabled = 1\n"
                      "influx = 16\ngenome_maintenance_stride = 32\n", encoding="utf-8")
    anchor = root / "anchor.state"
    launch(binary, "checkpoint", "--config", config, "--out", anchor)
    initial_offer = decode(anchor)[5]
    summary = {}
    modes = (("fixed", 0, ((16, 0), (16, 0))),
             ("mixed", 1, ((12, 4), (8, 8))),
             ("yield-sham", 2, ((14, 0), (12, 0))))
    if boundary_schedules:
        modes += (("mixed-5-11", 3, ((12, 4), (5, 11))),
                  ("yield-sham-5-11", 4, ((14, 0), (11, 0))),
                  ("direct-match-5-11", 5, ((12, 0), (5, 0))))
    for name, policy, rates in modes:
        folder = root / name
        folder.mkdir()
        options = [] if not policy else ["--food-schedule", name]
        mid, end, straight = (folder / f"{part}.state" for part in ("mid", "end", "straight"))
        first = launch(binary, "resume", "--checkpoint", anchor, "--ticks", "256", "--out", mid,
                       *options, "--events", folder / "first.events")
        second = launch(binary, "resume", "--checkpoint", mid, "--ticks", "256", "--out", end,
                        "--events", folder / "second.events")
        whole = launch(binary, "resume", "--checkpoint", anchor, "--ticks", "512", "--out", straight,
                       *options, "--events", folder / "full.events")
        require(first + second.split(b"\n", 1)[1] == whole and end.read_bytes() == straight.read_bytes() and
                (folder / "first.events").read_bytes() + (folder / "second.events").read_bytes() ==
                (folder / "full.events").read_bytes(), "schedule changed under checkpoint replay")
        prior_offer = initial_offer
        for time, path, rate in zip((384, 640), (mid, end), rates, strict=True):
            tick, genomes, stride, schedule, assigned, offer, material, _ = decode(path)
            require((tick, stride, schedule, assigned) == (time, 32, policy, 128 if policy else 0) and genomes,
                    "transition timing changed or fixture went extinct")
            measured = tuple(a-b for a, b in zip(offer, prior_offer))
            require(measured == tuple(r * 256 * 64 for r in rate), "prospective food offer differs")
            prior_offer = offer
        require((material[5] > 0) == any(raw for _, raw in rates), "fixture conversion differs from its food offer")
        summary[name] = {"offer": list(offer), "material_counters": list(material), "live": len(genomes)}
    return summary


def audit_lifespans(chain, lifespan, founders):
    alive = dict.fromkeys(range(1, founders + 1), 0)
    next_id = founders + 1
    counts = {}
    for commit in chain:
        tick = commit.manifest["end_tick"]
        deaths = 0
        with (commit.folder / FILES[1]).open(encoding="utf-8") as stream:
            for event in event_records(stream):
                entity = event["entity"]
                if event["type"] == "birth":
                    require(entity == next_id and event["parent"] in alive, "invalid birth during lifespan audit")
                    alive[entity] = event["tick"]
                    next_id += 1
                elif event["type"] == "death":
                    require(entity in alive, "lifespan audit saw an unknown death")
                    age = event["tick"] - alive.pop(entity)
                    if event.get("cause") == "lifespan":
                        require(age == lifespan + 1, "scheduled expiry occurred at the wrong tick")
                        deaths += 1
                    else:
                        require(age <= lifespan, "missing lifespan cause")
        saved_tick, live, *_, saved_lifespan = decode(commit.checkpoint)
        require(saved_tick == tick and saved_lifespan == lifespan and live.keys() == alive.keys(),
                "lifespan audit disagrees with a checkpoint")
        counts[tick] = deaths
    return counts


def run_world(root, binary, protocol, index, seed, stride):
    folder = root / f"stride-{stride}-seed-{seed}"
    folder.mkdir()
    cfg = folder / "world.toml"
    cfg.write_text(f'schema_version = 1\nseed = {seed}\nfounder_program = 3\nticks = {protocol["ticks"][-1]}\n'
                   "[world]\n" + "".join(f"{key} = {value}\n" for key, value in protocol["world"].items()) +
                   f"genome_maintenance_stride = {stride}\n", encoding="utf-8")
    trajectory = folder / "trajectory"
    commits = {}
    age_deaths = {}
    lifespan = protocol["world"].get("lifespan_ticks", 0)
    try:
        start(trajectory, binary, cfg, protocol["ticks"][-1], protocol["segment_ticks"])
        reg, digest = registration_at(trajectory)
        chain, _ = verified_chain(trajectory, reg, digest)
        if lifespan:
            age_deaths = audit_lifespans(chain, lifespan, protocol["world"]["founders"])
        commits = {c.manifest["end_tick"]: c for c in chain}
    except ERRORS as error:
        (folder / "trajectory.error").write_text(str(error) + "\n", encoding="utf-8")
    rows = []
    for tick in protocol["ticks"]:
        row = {"tick": tick, "status": "missing"}
        if tick in commits:
            current = commits[tick]
            before = commits[tick - protocol["segment_ticks"]]
            probe_seed = protocol["probe_seed_base"] + 4096 * index + tick
            try:
                incoming = sha256(current.checkpoint)
                raw = launch(binary, "b05-probe", "--checkpoint", current.checkpoint,
                             "--entities", str(protocol["sample_size"]), "--seed", str(probe_seed))
                (folder / f"probe-{tick}.json").write_bytes(raw)
                decoded = observe(json.loads(raw), current.checkpoint, protocol["sample_size"], probe_seed)
                require(sha256(current.checkpoint) == incoming, "probe changed checkpoint")
                with (current.folder / FILES[1]).open() as stream:
                    births = [e for e in event_records(stream) if e["type"] == "birth"]
                instructions = (current.manifest["terminal_metrics"]["instructions"] -
                                before.manifest["terminal_metrics"]["instructions"])
                row.update(decoded, status="observed" if decoded["population"] else "extinct",
                           descendant_births=sum(e["parent"] > protocol["world"]["founders"] for e in births),
                           births=len(births), instructions=instructions,
                           births_per_1000_instructions=1000 * len(births) / instructions if instructions else None,
                           checkpoint_sha256=incoming)
                if lifespan:
                    row["lifespan_deaths"] = age_deaths[tick]
            except ERRORS as error:
                row.update(status="failed", detail=str(error))
        staged_json(folder / f"tick-{tick}.json", row)
        rows.append(row)
    return {"stride": stride, "seed": seed, "measurable_loss": measurable_loss(rows), "windows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--registration", choices=REGISTRATIONS, default=REGISTRATION.stem)
    parser.add_argument("--transition-only", action="store_true")
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    if args.transition_only:
        with tempfile.TemporaryDirectory(prefix="ebl-b05-transition-") as folder:
            transition_fixture(binary, Path(folder) / "transition", boundary_schedules=True)
        print("Verified the matched B05 food schedules and replay at the phase boundary.")
        return
    if not args.out:
        parser.error("calibration requires --out")
    root = args.out.resolve()
    root.mkdir(parents=True)
    snapshot = root / "registration.json"
    snapshot.write_bytes(REGISTRATION.with_stem(args.registration).read_bytes())
    protocol = read_json(snapshot)
    staged_json(root / "provenance.json", {"worker_sha256": sha256(binary), "registration_sha256": sha256(snapshot)})
    transition = None
    if not protocol["world"].get("lifespan_ticks"):
        transition = transition_fixture(binary, root / "transition")
    rows = [run_world(root, binary, protocol, index, seed, stride)
            for stride in protocol["maintenance_strides"] for index, seed in enumerate(protocol["seeds"])]
    ready = [stride for stride in protocol["maintenance_strides"]
             if all(w["measurable_loss"] for w in rows if w["stride"] == stride)]
    summary = {"transition": transition, "worlds": rows, "ready_strides": ready}
    staged_json(root / "report.json", summary)
    print(json.dumps({"assigned_worlds": len(rows), "ready_strides": ready,
                      "measurable_loss": sum(w["measurable_loss"] for w in rows)}, sort_keys=True))


if __name__ == "__main__":
    main()
