# Initial VM contract

## Fixture configuration

The initial reader accepts a restricted TOML schema. The top-level keys are the required `schema_version = 1` and optional `seed`, `ticks`, `founder_program` and `founder_uptake_request` with defaults 1, 256, 1 and 32. Founder program 1 is the original replicator. Founder program 2 alternates north and east steps while the current cell has no food, then enters the copy loop. The processing fixture defines programs 3–7. The uptake request sets the founder's first immediate and accepts values from 1 through 65,535. An optional `[world]` table accepts decimal integers for the fields in [WorldConfig](../include/ebl/config.hpp). Line comments use `#`. The reader rejects unknown and duplicate keys, unsupported versions, non-decimal values and invalid bounds. This schema serves the development fixture and calibration. Campaign configuration and canonical config digests belong to the campaign runner. [Processing programs](b05-processing.md)

## Scheduling and accounting

The grid is toroidal. One cell holds at most one organism. Initialization shuffles row-major cell indices and assigns founder IDs from 1 upward. Each tick renews R0 at cells whose x and y coordinates are both multiples of `source_stride`, then decrements nonzero signals by one. Food starts at zero. Only accepted food increments admitted influx. Decay removes signal, an informational channel whose creation cost has already been recorded as dissipation.

At tick start the scheduler shuffles the living IDs in ascending order with a deterministic Fisher–Yates algorithm. Each organism pays one basal energy and one per instruction attempt. It dies with its cell released if it cannot pay a base charge. A zero-energy organism that finished its quantum stays in the cell until its next activation. A successful move or birth updates occupancy immediately. Newborns first run on the following tick. `born_at` is the index of that following tick.

Organism energy and R0 are interchangeable at a 1:1 rate. `ABSORB` leaves excess food in the cell. Instruction and operation charges dissipate immediately. Death dissipates residual organism energy. The ledger checks initial energy plus admitted influx against stored energy plus dissipation.

## Instructions and local channels

Instructions use an opcode and three operand bytes. Register operands use the low three bits. Its arithmetic is unsigned modulo 2³². Jumps are relative to the executing instruction and wrap correctly for either sign. CALL pushes the next PC, with a 16-frame cap. RET on an empty stack fails. New organisms start with zeroed registers and 16 memory words, an empty stack and offspring buffer, PC zero, and north facing. Directions are north, east, south, west in that order.

CALL, RET and operations from READ through DIVIDE set r7 to status. When a result and status both target r7, status takes precedence. BUILD and TRANSFER consume base energy and report failure. PROCESS uses the optional [processing rules](b05-processing.md) and reports failure when processing is disabled. Other undefined opcode values act as NOP. Mutation samples opcodes 0–20 and adds PROCESS in processing worlds.

For SENSE, operand b is 0 for the current cell and 1–4 for north, east, south and west. Operand c selects food (0), occupancy (1), signal (2), own energy (3) or own genome length (4). The last two channels require b=0. Invalid queries return zero with failure status. ABSORB and EMIT accept channel zero. EMIT creates signal at one extra energy per unit and fails if the complete deposit would exceed cell capacity or energy. MOVE costs two additional energy on success. ALLOC costs one energy per new word. COPY costs one additional energy per instruction appended.

## Division order

1. Pay the base instruction cost. Reject a buffer shorter than four words or a parent unable to pay the unedited cost plus the energy endowment.
2. Select the first empty neighbor clockwise from the parent's facing. A blocked attempt stops here.
3. Copy the buffer and apply point replacement per instruction, at most one insertion, then at most one deletion. A configured probability of zero consumes no draws. Check final length against configured bounds. Reject a final child whose cost exceeds remaining parent energy. These rejections retain the draws already consumed.
4. Charge eight plus the final length divided by four and rounded up. Transfer the child endowment, allocate the next ID, install occupancy, and clear the buffer. A rejection preserves the buffer and allocates no ID. Rejection consumes only the base instruction energy.

PCG-XSH-RR 64/32 and bounded rejection sampling are defined in [core.hpp](../include/ebl/core.hpp). Initialization, scheduling and mutation have separate derived streams. Integer domain IDs and the mixing formula are part of the replay contract.
