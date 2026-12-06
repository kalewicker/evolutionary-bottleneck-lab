# Checkpoint format 1

A checkpoint contains VM state at a completed tick boundary. Integers are unsigned and little-endian. Fields have no padding. The final four bytes are the IEEE CRC-32 of all preceding bytes, with the same algorithm as zlib's `crc32`. The checksum detects accidental damage. Replay verification also computes SHA-256 externally.

| Section | Fields in wire order |
|---|---|
| Header | Eight ASCII bytes `EBLSTATE`, format version u32, VM semantics version u32. Both versions are 1. |
| Configuration | Sixteen u32 values in order: width, height, founders, quantum, max genome, max memory words, founder energy, child energy, energy cap, resource cap, influx, source stride, uptake cap, point ppm, insert ppm, delete ppm. |
| Clock and IDs | Completed tick u64, next entity ID u64. |
| RNG | Scheduler state and increment, then mutation state and increment. All are u64. Initialization has no live stream at a completed tick. |
| Counters | Initial, admitted, rejected and dissipated energy. Then births, deaths, division attempts, activations, instructions, invalid edits and unaffordable edits. All are u64. |
| Grid | Width × height cells in row-major order. Each is occupant ID u64, food u32, signal u32. Occupant zero means empty. |
| Organisms | Count u32, then that many organism records in strictly increasing entity ID order. |
| Trailer | CRC-32 u32. |

An organism record starts with entity ID, parent ID, founder ID and birth tick, all u64. Next are cell index, energy, PC, facing and eight registers, all u32. Four variable-length arrays follow in order: memory words, return PCs, genome instructions and offspring instructions. Each array starts with a u32 count. Words and return PCs are u32. An instruction is four bytes in opcode, a, b, c order.

Restore checks the versions and checksum, validates configuration and VM limits, and reconciles occupancy, population, ID allocation and the energy ledger before returning a world. The founder program has already been materialized in genome state. Build revision, campaign metadata and event history belong to the run layer.

## CLI publication

```sh
build/release/ebl checkpoint --config configs/fixtures/replication.toml --out runs/parent.state
build/release/ebl inspect --checkpoint runs/parent.state
build/release/ebl resume --checkpoint runs/parent.state --ticks 10000 --out runs/fork.state
```

Create the output directory before invoking these commands. A fresh sibling staging directory holds the checkpoint until the file closes successfully. A hard link on the same filesystem makes the complete file visible under the requested name. Existing targets are rejected, including when two writers race. Process termination can leave staging files. Publication of this single file carries no power-loss durability guarantee.

Checkpoint and resume stream cumulative per-tick metrics to stdout. Resume starts its metrics at the following tick and supports zero steps for a round trip. Either command accepts an optional `--events PATH` to write the ordered birth and death stream. Direct CLI outputs are published separately. The [segment runner](segment-commits.md) uses these commands to commit all three payloads together.

## Treatment extension

Treated worlds use checkpoint format 2 with VM version 1. Fields through the organism records retain their format-1 layout. A u32 insertion policy follows the last organism record and precedes the CRC-32. Its value is 1 for random block insertion or 2 for duplication. The checksum includes that field. Ordinary worlds retain the original format-1 bytes.

## Processing extension

Format 3 retains the magic, VM version 1 and existing world configuration fields. Immediately after the 16 base configuration fields it adds the u32 R1 offer per source per tick. Processing is enabled by the format. Seven u64 counters follow the ordinary counters, in order: admitted R0, rejected R0, admitted R1, rejected R1, stage-one batches, stage-two batches, and absorbed R0. Each cell record appends u32 R1 and u32 R2 stocks after signal. Organism records retain their original layout. The final pre-CRC u32 is the insertion policy, including 0 for ordinary mutation.

## Processing calibration extension

Format 4 retains the format-3 layout through all organism records. It inserts the u32 genome maintenance stride, u32 food schedule code, and u64 completed tick of food schedule assignment before the insertion-policy word and CRC. A schedule code of 0 means fixed offers, 1 means mixed food, and 2 means the nominal-yield sham. A fixed schedule has assignment tick zero. Processing worlds with zero genome maintenance stride and fixed offers retain format 3.

## Lifespan extension

Format 5 retains format 4 and inserts a positive u32 lifespan in ticks between the u64 food schedule assignment tick and the insertion-policy word. A zero genome maintenance stride and fixed food schedule are canonical in this format. Each organism's existing birth tick determines expiry. Processing worlds with lifespan disabled retain their earlier checkpoint formats.
