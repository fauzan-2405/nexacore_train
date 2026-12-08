# Specification Used in this Design

## Control unit 'select' (sel) table

| Instruction group | `alu_a_sel` | `alu_b_sel` | `wb_sel` | reg write |
|---|---|---|---|---|
| R-type | `00` | 0 | `00` | yes |
| I-type ALU | `00` | 1 | `00` | yes |
| Loads | `00` | 1 | `01` | yes |
| Stores | `00` | 1 | don't care | no |
| Branches | `01` | 1 | don't care | no |
| JAL | `01` | 1 | `10` | yes |
| JALR | `00` | 1 | `10` | yes |
| AUIPC | `01` | 1 | `00` | yes |
| LUI | `10` | 1 | `00` | yes |

## Retire Log & Lockstep Trace Specification

Every retired instruction produces an 8-field `RetireEntry` record. Both the Python golden model (`iss.py`) and the RTL retire trace port must adhere to the exact same field semantics for lockstep verification:

| Field | Width | Description |
| :--- | :--- | :--- |
| `pc` | 32-bit | Byte address of the retiring instruction. |
| `instr` | 32-bit | Raw 32-bit instruction word fetched from `imem`. |
| `rd` | 5-bit | Architectural destination register index (`0` if the instruction does not write a register or targets `x0`). |
| `rd_value` | 32-bit | Value committed to `rd` (`0x00000000` whenever `rd == 0`). |
| `next_pc` | 32-bit | Architectural PC of the next instruction to execute (`pc + 4` or branch/jump target). |
| `mem_we` | 1-bit | Store commit flag: `1` for retiring store instructions (`sb`, `sh`, `sw`), `0` for all other instructions. |
| `mem_addr` | 32-bit | Full 32-bit byte address (`rs1 + imm_s`) when `mem_we == 1`; `0x00000000` otherwise. |
| `mem_data` | 32-bit | Architectural store value (`rs2 & mask`) when `mem_we == 1`; `0x00000000` otherwise. |

### Memory Field Rules (RTL vs. ISS Alignment)

1. **`mem_addr` is the full byte address:** Report the exact byte address (`addr[31:0]`), not a word-aligned address (`{addr[31:2], 2'b00}`) or word index (`addr[31:2]`).
2. **`mem_data` is the architectural masked value (`rs2 & mask`):**
   - `sb`: `rs2 & 0x000000FF` (e.g., storing `0x9988777A` to byte offset `1` reports `0x0000007A`, **not** the byte-lane-shifted `wr_data_aligned` word `0x00007A00` internal to `data_mem`).
   - `sh`: `rs2 & 0x0000FFFF` (e.g., storing `0xABCD1234` to halfword offset `2` reports `0x00001234`, **not** `0x12340000`).
   - `sw`: `rs2 & 0xFFFFFFFF`.
3. **Loads report no memory fields:** Load instructions (`lb`, `lh`, `lw`, `lbu`, `lhu`) report their architectural side effect strictly through `rd` and `rd_value`. On all loads (and all non-store instructions), `mem_we = 0`, `mem_addr = 0x00000000`, and `mem_data = 0x00000000`.