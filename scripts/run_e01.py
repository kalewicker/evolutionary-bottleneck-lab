#!/usr/bin/env python3
"""Execute an E01 registration once in a fresh output directory."""
import argparse
import csv
import hashlib
from itertools import product
import json
from pathlib import Path
import platform
import statistics
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
REGISTRATIONS = ("E01-001", "E01-002")
OUTCOMES = ("sustained", "extinct", "non_established", "no_late_births")
CSV_FIELDS = (
    "ticks seed live peak_live births deaths late_window_start late_births extinction_tick "
    "multigeneration_birth division_attempts invalid_edits unaffordable_edits activations "
    "instructions initial admitted rejected dissipated stored ledger_balanced outcome"
).split()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    staging = path.with_suffix(".tmp")
    staging.write_text(json.dumps(value, indent=2) + "\n")
    staging.replace(path)


def matrix(protocol):
    for influx, (mutation, rates), seed in product(
        protocol["influx_per_source"], protocol["mutation_ppm"].items(), protocol["seeds"]
    ):
        yield {
            "case": f"influx-{influx}-{mutation}-{seed}",
            "influx": influx,
            "mutation": mutation,
            "seed": seed,
            "world": {
                **protocol["world"],
                "influx": influx,
                **dict(zip(("point_ppm", "insert_ppm", "delete_ppm"), rates, strict=True)),
            },
        }


def config_text(case, protocol):
    program = protocol.get("founder_program", 1)
    return (
        f'schema_version = 1\nseed = {case["seed"]}\nticks = {protocol["ticks"]}\n'
        f'founder_program = {program}\n\n[world]\n'
        + "".join(f"{key} = {value}\n" for key, value in case["world"].items())
    )


def check_observation(path, case, ticks):
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != CSV_FIELDS:
            raise ValueError("unexpected observation schema")
        record, = reader
    text_fields = ("outcome", "ledger_balanced", "multigeneration_birth")
    numbers = {key: int(record[key]) for key in CSV_FIELDS if key not in text_fields}
    n = numbers
    w = case["world"]
    if n["seed"] != case["seed"] or n["ticks"] != ticks:
        raise ValueError("seed or tick horizon mismatch")
    if min(numbers.values()) < 0 or not n["live"] <= n["peak_live"] <= w["width"] * w["height"]:
        raise ValueError("invalid counters or occupancy")
    if n["late_window_start"] != ticks - (ticks + 3) // 4 or n["late_births"] > n["births"]:
        raise ValueError("invalid late birth count or horizon")
    if n["live"] + n["deaths"] != w["founders"] + n["births"]:
        raise ValueError("population ledger mismatch")
    source_count = ((w["width"] - 1) // w["source_stride"] + 1) * (
        (w["height"] - 1) // w["source_stride"] + 1
    )
    if n["admitted"] + n["rejected"] != ticks * source_count * case["influx"]:
        raise ValueError("influx ledger mismatch")
    if (
        n["initial"] != w["founders"] * w["founder_energy"]
        or n["initial"] + n["admitted"] != n["stored"] + n["dissipated"]
        or record["ledger_balanced"] != "true"
    ):
        raise ValueError("energy ledger mismatch")
    multi = record["multigeneration_birth"]
    if multi not in ("true", "false") or (multi == "true" and n["births"] < 2):
        raise ValueError("invalid multigeneration flag")
    extinct = n["extinction_tick"] > 0
    if extinct != (n["live"] == 0) or n["extinction_tick"] > ticks:
        raise ValueError("inconsistent extinction outcome")
    expected = (
        "extinct" if extinct else "non_established" if multi == "false" else
        "no_late_births" if n["late_births"] == 0 else "sustained"
    )
    if record["outcome"] != expected:
        raise ValueError("inconsistent terminal outcome")
    return record


def run_case(output, binary, protocol, case):
    directory = output / case["case"]
    directory.mkdir()
    config = directory / "config.toml"
    config.write_text(config_text(case, protocol))
    command = [str(binary), "calibrate", "--config", str(config)]
    write_json(directory / "invocation.json", command)
    stdout = directory / "stdout.csv"
    started = time.monotonic()
    try:
        with stdout.open("wb") as out, (directory / "stderr.txt").open("wb") as err:
            process = subprocess.run(
                command, stdout=out, stderr=err, timeout=protocol["timeout_seconds_per_case"]
            )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "wall_seconds": time.monotonic() - started}
    except OSError as error:
        return {"status": "error", "reason": str(error), "wall_seconds": time.monotonic() - started}

    elapsed = time.monotonic() - started
    result = {"wall_seconds": elapsed, "returncode": process.returncode}
    if process.returncode != 0:
        return {**result, "status": "error", "reason": "nonzero worker exit"}
    try:
        record = check_observation(stdout, case, protocol["ticks"])
    except (ValueError, KeyError, TypeError, OSError) as error:
        return {**result, "status": "invalid", "reason": str(error)}
    return {**result, "status": "valid", **record}


def finalize(output, protocol, cases):
    rows = []
    for case in cases:
        directory = output / case["case"]
        path = directory / "result.json"
        if path.exists():
            record = json.loads(path.read_text())
        else:
            record = {"status": "interrupted" if directory.exists() else "unstarted"}
        rows.append({**{key: case[key] for key in ("case", "influx", "mutation", "seed")}, **record})
    fields = [
        "case", "influx", "mutation", "seed", "status", "reason", "returncode", "wall_seconds",
        *[key for key in CSV_FIELDS if key != "seed"],
    ]
    with (output / "results.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    valid = [row for row in rows if row["status"] == "valid"]
    group_rows = []
    eligible_influx = []
    rule = protocol["candidate_rule"]
    for influx in protocol["influx_per_source"]:
        sustained = {}
        for mutation in protocol["mutation_ppm"]:
            group = [row for row in valid if row["influx"] == influx and row["mutation"] == mutation]
            counts = [sum(row["outcome"] == outcome for row in group) for outcome in OUTCOMES]
            sustained[mutation] = counts[0]
            group_rows.append((influx, mutation, len(group), *counts))
        if sustained["off"] >= rule["off_min_sustained"] and sustained["nominal"] >= rule["nominal_min_sustained"]:
            eligible_influx.append(influx)
    complete = len(valid) == len(rows)
    selected = min(eligible_influx, default=None) if complete else None

    write_json(output / "summary.json", {
        "scheduled": len(rows), "valid": len(valid),
        "qualifying_influx": eligible_influx if complete else None, "selected_influx": selected,
        "total_case_wall_seconds": sum(row.get("wall_seconds", 0) for row in rows),
        "median_case_wall_seconds": statistics.median(row["wall_seconds"] for row in valid) if valid else None,
        "instructions": sum(int(row["instructions"]) for row in valid),
        "ticks": sum(int(row["ticks"]) for row in valid),
    })
    header = (
        f'# {protocol["id"]} calibration results\n\n'
        f'{len(valid)}/{len(rows)} cases have valid records. '
        f'Selected influx per source per tick: {selected if selected is not None else "none"}.\n\n'
        "| Influx | Mutation | Valid | Sustained | Extinct | Non-established | No late births |\n"
        "|---:|---|---:|---:|---:|---:|---:|\n"
    )
    table = "".join("| " + " | ".join(map(str, row)) + " |\n" for row in group_rows)
    (output / "REPORT.md").write_text(header + table)
    print(header + table, end="")
    return 0 if complete else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--registration", choices=REGISTRATIONS, default=REGISTRATIONS[0])
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    output = args.out.resolve()
    registration = ROOT / "protocols" / f"{args.registration}.json"
    protocol = json.loads(registration.read_text())
    cases = list(matrix(protocol))
    source_paths = [ROOT / "CMakeLists.txt", ROOT / "CMakePresets.json", Path(__file__).resolve()]
    for directory in ("app", "include", "src"):
        source_paths.extend(sorted(path for path in (ROOT / directory).rglob("*") if path.is_file()))
    manifest = {
        "registration_sha256": digest(registration),
        "binary": str(binary), "binary_sha256": digest(binary),
        "platform": platform.platform(),
        "source_sha256": {str(path.relative_to(ROOT)): digest(path) for path in source_paths},
        "cases": cases,
    }

    output.mkdir(parents=True)  # The final directory must be fresh.
    (output / registration.name).write_bytes(registration.read_bytes())
    write_json(output / "manifest.json", manifest)
    try:
        for case in cases:
            result = run_case(output, binary, protocol, case)
            write_json(output / case["case"] / "result.json", result)
    finally:
        status = finalize(output, protocol, cases)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
