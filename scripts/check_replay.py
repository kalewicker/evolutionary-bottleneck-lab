#!/usr/bin/env python3
"""Verify checkpoint round trips and CLI no-op forks with independent checks."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib


def command(binary, *args):
    return subprocess.run([binary, *args], capture_output=True, timeout=60)


def successful(binary, *args):
    result = command(binary, *args)
    if result.returncode or result.stderr:
        raise RuntimeError(f"{args[0]} failed: {result.stderr.decode(errors='replace')}")
    return result.stdout


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def verify_envelope(checkpoint, tick):
    magic, version, vm = struct.unpack_from("<8sII", checkpoint)
    require((magic, version, vm) == (b"EBLSTATE", 1, 1), "invalid checkpoint envelope")
    require(struct.unpack_from("<Q", checkpoint, 80)[0] == tick, "wrong checkpoint tick")
    require(struct.unpack_from("<I", checkpoint, len(checkpoint) - 4)[0] ==
            zlib.crc32(checkpoint[:-4]), "CRC mismatch")


def verify_metrics(metrics, start, stop):
    rows = list(csv.DictReader(io.StringIO(metrics.decode("ascii"))))
    require(len(rows) == stop - start, "missing replay observations")
    for tick, text in enumerate(rows, start + 1):
        row = {key: int(value) for key, value in text.items()}
        require(row["tick"] == tick, "noncontiguous metric ticks")
        require(row["initial"] + row["admitted"] == row["stored"] + row["dissipated"],
                "energy ledger disagrees with emitted metrics")
        require(4 + row["births"] == row["live"] + row["deaths"],
                "population ledger disagrees with emitted metrics")
    return rows[-1]


def negative_controls(binary, root, checkpoint, data):
    body = data[:-4]

    def replace_u32(offset, value):
        edited = body[:offset] + struct.pack("<I", value) + body[offset + 4:]
        return edited + struct.pack("<I", zlib.crc32(edited))

    extra = body + b"\0"
    cases = {
        "truncated": data[:-1],
        "corrupt": data[:100] + bytes([data[100] ^ 1]) + data[101:],
        "format-version": replace_u32(8, 5),
        "vm-version": replace_u32(12, 2),
        "invalid-config": replace_u32(16, 0),
        "trailing-byte": extra + struct.pack("<I", zlib.crc32(extra)),
    }
    for name, edited in cases.items():
        corrupt_path = root / f"{name}.state"
        corrupt_path.write_bytes(edited)
        unpublished = root / f"{name}-result.state"
        result = command(binary, "resume", "--checkpoint", corrupt_path, "--ticks", "1",
                         "--out", unpublished)
        require(result.returncode == 2 and not unpublished.exists() and not result.stdout,
                f"{name}: invalid input reached the simulator or published a file")
    result = command(binary, "resume", "--checkpoint", checkpoint, "--ticks", "1",
                     "--out", checkpoint)
    require(result.returncode == 2 and checkpoint.read_bytes() == data,
            "resume replaced its parent checkpoint")

    # Two independent writers may race, but exactly one may publish the destination.
    shared = root / "shared.state"
    args = [binary, "resume", "--checkpoint", checkpoint, "--ticks", "0", "--out", shared]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as left:
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as right:
            left.communicate(timeout=10)
            right.communicate(timeout=10)
    require(sorted([left.returncode, right.returncode]) == [0, 2] and shared.read_bytes() == data,
            "concurrent publication changed bytes or admitted multiple writers")


def replay(binary, root, seed, split, continuation, negatives):
    root.mkdir()
    prefix = root / "parent.state"
    restored = root / "roundtrip.state"
    fork = root / "fork.state"
    reference = root / "uninterrupted.state"
    config = (
        f"schema_version = 1\nseed = {seed}\nfounder_program = 2\n"
        "ticks = {ticks}\n\n[world]\nwidth = 8\nheight = 8\nfounders = 4\n"
        "source_stride = 2\ninflux = 8\npoint_ppm = 5000\ninsert_ppm = 50000\ndelete_ppm = 50000\n"
    )
    short = root / "prefix.toml"
    full = root / "uninterrupted.toml"
    short.write_text(config.format(ticks=split))
    full.write_text(config.format(ticks=split + continuation))
    prefix_csv = successful(binary, "checkpoint", "--config", short, "--out", prefix)
    full_csv = successful(binary, "checkpoint", "--config", full, "--out", reference)
    fork_csv = successful(binary, "resume", "--checkpoint", prefix, "--ticks", str(continuation),
                         "--out", fork)
    successful(binary, "resume", "--checkpoint", prefix, "--ticks", "0", "--out", restored)
    parent_bytes = prefix.read_bytes()
    final_bytes = reference.read_bytes()
    require(parent_bytes == restored.read_bytes(), "zero-tick round trip changed state bytes")
    require(fork.read_bytes() == final_bytes, "final checkpoint diverged on replay")
    verify_envelope(parent_bytes, split)
    verify_envelope(final_bytes, split + continuation)
    header, suffix = fork_csv.split(b"\n", 1)
    require(prefix_csv.startswith(header + b"\n") and prefix_csv + suffix == full_csv,
            "fork metric suffix diverged")
    last = verify_metrics(full_csv, 0, split + continuation)
    fork_count = verify_metrics(fork_csv, split, split + continuation)
    require(last == fork_count, "final observation changed")
    require(successful(binary, "inspect", "--checkpoint", fork).splitlines() ==
            [header, full_csv.splitlines()[-1]], "inspect disagrees with final metrics")
    if negatives:
        negative_controls(binary, root, prefix, parent_bytes)
    for name, data in (("prefix", prefix_csv), ("uninterrupted", full_csv), ("fork", fork_csv)):
        (root / f"{name}.csv").write_bytes(data)
    return {"seed": seed, "parent_sha256": sha256(parent_bytes), "final_sha256": sha256(final_bytes),
            "suffix_sha256": sha256(fork_csv), "live": last["live"], "births": last["births"],
            "deaths": last["deaths"]}


def run(binary, output, full):
    seeds = range(46001, 46009) if full else (46001,)
    split, continuation = (257, 10_000) if full else (67, 127)
    rows = [replay(binary, output / str(seed), seed, split, continuation, index == 0)
            for index, seed in enumerate(seeds)]
    summary = {"binary_sha256": sha256(binary.read_bytes()), "split_tick": split,
               "continuation_ticks": continuation, "cases": rows}
    (output / "verification.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Verified end-state bytes and every metrics row for {len(rows)} no-op fork(s), "
          f"{continuation} continuation ticks each. Negative controls passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    if args.out:
        output = args.out.resolve()
        output.mkdir(parents=True)
        run(binary, output, args.full)
    else:
        with tempfile.TemporaryDirectory(prefix="ebl-replay-") as directory:
            run(binary, Path(directory), args.full)


if __name__ == "__main__":
    main()
