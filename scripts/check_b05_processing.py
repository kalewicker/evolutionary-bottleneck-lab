#!/usr/bin/env python3
"""Verify the B05 recipe fixture, paired controls, and processing checkpoint replay."""

import argparse
import csv
import io
import json
from itertools import product
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from check_replay import sha256
from run_segments import read_json, require

RUNNER = Path(__file__).resolve().with_name("run_segments.py")
MODES = {"processed": (0, 16), "direct-yield": (8, 0), "direct-potential": (16, 0)}
SEEDS = range(61001, 61005)


def checked(*args):
    return subprocess.run(args, check=True, capture_output=True, timeout=60).stdout


def audit_contests(raw):
    rows = {}
    for item in csv.DictReader(io.StringIO(raw.decode("ascii"))):
        mode = item.pop("mode")
        values = {name: int(value) for name, value in item.items()}
        require(values["ticks"] == 256 and values["initial"] == 4 * 128, "contest size changed")
        admitted = [values[f"admitted_r{n}"] for n in range(2)]
        rejected = [values[f"rejected_r{n}"] for n in range(2)]
        require([a + r for a, r in zip(admitted, rejected)] ==
                [256 * 256 * rate for rate in MODES[mode]], "offered resource schedule differs")
        first, second = values["stage_one_batches"], values["stage_two_batches"]
        stocks = [values[f"stored_r{n}"] for n in range(3)]
        require(admitted[1] == stocks[1] + 4 * first and 3 * first == stocks[2] + 3 * second and
                admitted[0] + 2 * second == stocks[0] + values["absorbed_r0"],
                "recipe balances disagree with independently computed stoichiometry")
        require(sum(admitted) + values["initial"] ==
                sum(stocks) + values["organism_energy"] + values["dissipated"], "energy balance drifted")
        require(first + second <= values["dissipated"], "conversion losses were absent")
        key = (values["seed"], mode, values["swap"])
        require(key not in rows, "duplicate contest")
        rows[key] = values
    require(set(rows) == set(product(SEEDS, MODES, (0, 1))), "contest inventory differs")
    for (seed, mode, swap), values in rows.items():
        opposite = rows[seed, mode, 1 - swap]
        if mode == "processed":
            require(values["stage_two_batches"] > 0 and values["absorbed_r0"] > 0 and
                    values["enabled_descendant_births"] > 0 and values["enabled_alive"] > 0 and
                    values["enabled_births"] > values["masked_births"],
                    "processing failed to confer the expected reproductive advantage")
        else:
            require(values["stage_one_batches"] == values["stage_two_batches"] == 0 and
                    values["enabled_births"] == opposite["masked_births"] and
                    values["enabled_births"] > 0, "direct food controls disagree")
    return rows


def replay(binary, root):
    settings = root / "replay.toml"
    settings.write_text(
        "schema_version = 1\nseed = 61001\nfounder_program = 3\nticks = 128\n"
        "[world]\nwidth = 8\nheight = 8\nprocessing_enabled = 1\ninflux = 0\ninflux_r1 = 16\n",
        encoding="utf-8")
    reference = root / "full.state"
    events = root / "full.events.jsonl"
    direct = checked(binary, "checkpoint", "--config", settings, "--out", reference, "--events", events)
    branch = root / "segmented"
    checked(sys.executable, RUNNER, "start", "--config", settings, "--out", branch, "--binary", binary,
            "--ticks", "128", "--segment-ticks", "64")
    commits = [read_json(file) for file in sorted((branch / "commits").glob("*.json"))]
    folders = [branch / "segments" / commit["segment"] for commit in commits]
    require([c["end_tick"] for c in commits] == [0, 64, 128], "wrong processing commit boundaries")
    require((folders[-1] / "checkpoint.state").read_bytes() == reference.read_bytes() and
            b"".join((folder / "events.jsonl").read_bytes() for folder in folders) ==
            events.read_bytes(), "segmented processing state or events differ")
    header = direct.split(b"\n", 1)[0] + b"\n"
    require(header + b"".join((folder / "metrics.csv").read_bytes().split(b"\n", 1)[1]
                              for folder in folders) == direct, "segmented processing metrics differ")
    data = reference.read_bytes()
    require(struct.unpack_from("<8sIII", data, 0)[:3] == (b"EBLSTATE", 3, 1),
            "processing state omitted its format version")
    # Format 3 adds R1 influx before the tick, then seven u64 material counters before cells.
    material = struct.unpack_from("<7Q", data, 220)
    require(material[2] > 0 and material[4] > 0 and material[5] > 0 and material[6] > 0,
            "replay skipped the processing path")
    status = json.loads(checked(sys.executable, RUNNER, "verify", "--out", branch))
    require(status["complete"] and status["terminal_metrics"]["births"] > 0, "process replay had no births")
    return sha256(data)


def check(binary, fixture, root):
    result = subprocess.run([fixture], capture_output=True, timeout=60)
    (root / "contests.csv").write_bytes(result.stdout)
    (root / "contests.stderr").write_bytes(result.stderr)
    rows = audit_contests(result.stdout)
    require(result.returncode == 0, "VM fixture failed")
    totals = {}
    for mode in MODES:
        subset = [row for key, row in rows.items() if key[1] == mode]
        totals[mode] = {key: sum(row[key] for row in subset)
                        for key in ("enabled_births", "masked_births", "enabled_descendant_births",
                                    "admitted_r0", "admitted_r1", "absorbed_r0",
                                    "stage_one_batches", "stage_two_batches")}
    report = {"contests": len(rows), "totals": totals, "checkpoint_sha256": replay(binary, root),
              "worker_sha256": sha256(binary.read_bytes()), "fixture_sha256": sha256(fixture.read_bytes())}
    (root / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Verified 24 paired processing contests, channel balances and segmented replay.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        root = args.out.resolve()
        root.mkdir(parents=True)
        check(args.binary.resolve(), args.fixture.resolve(), root)
    else:
        with tempfile.TemporaryDirectory(prefix="ebl-b05-") as folder:
            check(args.binary.resolve(), args.fixture.resolve(), Path(folder))


if __name__ == "__main__":
    main()
