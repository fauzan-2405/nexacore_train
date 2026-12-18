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

## RV32I Instruction Verification Coverage

**RTL `.mem` Programs:**
- `imemory_rv32i` — Loop sum (`1..10`) using forward/backward `blt`
- `test_loop_asm` — Loop sum (`1..10`) using `bge` and `jal x0`
- `x0_and_signed_blt` — `x0` write-ignore check and signed `blt` (`-1 < 1`)
- `test_load_store` — Little-endian `sw`/`sh`/`sb`, `lw`/`lh`/`lhu`/`lb`/`lbu`, lane masking, and sign/zero extension
- `test_vector_top_rtl` — Stack frame (`sp = 0x1000`), `division`/`remainder`/`multiply` calls, and register restore
- `test_alu` — All 41 `ALU_CASES` corner vectors across all 10 R-type and 9 I-type ALU operations
- `test_branch` — All 12 `BRANCH_CASES` taken/not-taken vectors across all 6 conditional branches
- `test_jump` — `auipc` (`+/-` offsets), negative `lui`, `jal` (`rd != x0`), and `jalr` corners (odd target `& ~1`, `rd == rs1`, non-zero offset)

| Category | Instruction | Verified By (Tests) | RTL Lockstep |
| :--- | :--- | :--- | :--- |
| **U-Type** | `lui` | `test_load_store`, `test_vector_top_rtl`, `test_alu`, `test_branch`, `test_jump`, `test_iss.py` | [x] Yes |
| **U-Type** | `auipc` | `test_jump`, `test_iss.py` | [x] Yes |
| **Jumps** | `jal` | `test_loop_asm`, `test_vector_top_rtl`, `test_jump`, `test_iss.py` | [x] Yes |
| **Jumps** | `jalr` | `test_vector_top_rtl`, `test_jump` *(even + odd target, `rd == rs1`, `imm != 0`)*, `test_iss.py` | [x] Yes |
| **Branches** | `beq` | `test_branch`, `test_iss.py` | [x] Yes |
| **Branches** | `bne` | `test_branch`, `test_iss.py` | [x] Yes |
| **Branches** | `blt` | `imemory_rv32i`, `x0_and_signed_blt`, `test_vector_top_rtl`, `test_branch`, `test_iss.py` | [x] Yes |
| **Branches** | `bge` | `test_loop_asm`, `test_vector_top_rtl`, `test_branch`, `test_iss.py` | [x] Yes |
| **Branches** | `bltu` | `test_branch`, `test_iss.py` | [x] Yes |
| **Branches** | `bgeu` | `test_branch`, `test_iss.py` | [x] Yes |
| **Loads** | `lb` | `test_load_store`, `test_iss.py` | [x] Yes |
| **Loads** | `lh` | `test_load_store`, `test_iss.py` | [x] Yes |
| **Loads** | `lw` | `test_load_store`, `test_vector_top_rtl`, `test_iss.py` | [x] Yes |
| **Loads** | `lbu` | `test_load_store`, `test_iss.py` | [x] Yes |
| **Loads** | `lhu` | `test_load_store`, `test_iss.py` | [x] Yes |
| **Stores** | `sb` | `test_load_store`, `test_iss.py` | [x] Yes |
| **Stores** | `sh` | `test_load_store`, `test_iss.py` | [x] Yes |
| **Stores** | `sw` | `test_load_store`, `test_vector_top_rtl`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `addi` | `imemory_rv32i`, `test_loop_asm`, `x0_and_signed_blt`, `test_load_store`, `test_vector_top_rtl`, `test_alu`, `test_branch`, `test_jump`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `slti` | `test_alu`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `sltiu` | `test_vector_top_rtl`, `test_alu`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `xori` | `test_alu`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `ori` | `test_alu`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `andi` | `test_alu`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `slli` | `test_alu`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `srli` | `test_alu`, `test_iss.py` | [x] Yes |
| **I-Type ALU** | `srai` | `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `add` | `imemory_rv32i`, `test_loop_asm`, `test_vector_top_rtl`, `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `sub` | `test_vector_top_rtl`, `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `sll` | `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `slt` | `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `sltu` | `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `xor` | `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `srl` | `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `sra` | `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `or` | `test_alu`, `test_iss.py` | [x] Yes |
| **R-Type ALU** | `and` | `test_alu`, `test_iss.py` | [x] Yes |
| **System** | `ecall` | `imemory_rv32i`, `test_loop_asm`, `x0_and_signed_blt`, `test_load_store`, `test_alu`, `test_branch`, `test_jump`, `test_iss.py` | [x] Yes |
| **System** | `ebreak` | `test_iss.py` *(unimplemented guard)* | N/A *(Unimplemented)* |
| **Memory** | `fence` | `test_iss.py` *(unimplemented guard)* | N/A *(Unimplemented)* |

### Coverage Summary
- **Python ISS (`test_iss.py`):** 38 / 38 implemented RV32I instructions verified (plus `NotImplementedError` guards for `ebreak` and `fence`).
- **RTL Lockstep (`compare_retire.py`):** 38 / 38 implemented RV32I instructions (including odd-target `jalr` bit-0 clearing and `rd == rs1` corner cases) verified end-to-end via `.mem` regression programs.