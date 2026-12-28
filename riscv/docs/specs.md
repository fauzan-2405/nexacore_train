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
| CSR | don't care | don't care | `11` | yes |
| ECALL | don't care | don't care | don't care | no |
| MRET | don't care | don't care | don't care | no |

*Note: `don't care` mux selects default to `alu_a_sel = 00`, `alu_b_sel = 0`, and `wb_sel = 00` in `ctrl_unit_rv32i`; `CSR`, `ECALL`, and `MRET` additionally assert `csr_en = 1`, `trap_en = 1`, and `mret = 1`, respectively.*

## Retire Log & Lockstep Trace Specification

Every retired instruction produces an 8-field `RetireEntry` record. Both the Python golden model (`iss.py`) and the RTL retire trace port must adhere to the exact same field semantics for lockstep verification:

| Field | Width | Description |
| :--- | :--- | :--- |
| `pc` | 32-bit | Byte address of the retiring instruction. |
| `instr` | 32-bit | Raw 32-bit instruction word fetched from `imem`. |
| `rd` | 5-bit | Architectural destination register index (`0` if the instruction does not write a register or targets `x0`). |
| `rd_value` | 32-bit | Value committed to `rd` (`0x00000000` whenever `rd == 0`). |
| `next_pc` | 32-bit | Architectural PC of the next instruction to execute (`pc + 4`, branch/jump target, `mtvec`, or `mepc`). |
| `mem_we` | 1-bit | Store commit flag: `1` for retiring store instructions (`sb`, `sh`, `sw`), `0` for all other instructions. |
| `mem_addr` | 32-bit | Full 32-bit byte address (`rs1 + imm_s`) when `mem_we == 1`; `0x00000000` otherwise. |
| `mem_data` | 32-bit | Architectural store value (`rs2 & mask`) when `mem_we == 1`; `0x00000000` otherwise. |

### Memory Field Rules (RTL vs. ISS Alignment)

1. **`mem_addr` is the full byte address:** Report the exact byte address (`addr[31:0]`), not a word-aligned address (`{addr[31:2], 2'b00}`) or word index (`addr[31:2]`).
2. **`mem_data` is the architectural masked value (`rs2 & mask`):**
   - `sb`: `rs2 & 0x000000FF` (e.g., storing `0x9988777A` to byte offset `1` reports `0x0000007A`, **not** the byte-replicated `wdata` word `0x7A7A7A7A` output by `store_align`).
   - `sh`: `rs2 & 0x0000FFFF` (e.g., storing `0xABCD1234` to halfword offset `2` reports `0x00001234`, **not** the halfword-replicated `wdata` word `0x12341234` output by `store_align`).
   - `sw`: `rs2 & 0xFFFFFFFF`.
3. **Loads report no memory fields:** Load instructions (`lb`, `lh`, `lw`, `lbu`, `lhu`) report their architectural side effect strictly through `rd` and `rd_value`. On all loads (and all non-store instructions), `mem_we = 0`, `mem_addr = 0x00000000`, and `mem_data = 0x00000000`.

## RV32I & Zicsr Instruction Verification Coverage

**RTL `.mem` Programs:**
- `imemory_rv32i` — Loop sum (`1..10`) using forward/backward `blt`
- `test_loop_asm` — Loop sum (`1..10`) using `bge` and `jal x0`
- `x0_and_signed_blt` — `x0` write-ignore check and signed `blt` (`-1 < 1`)
- `test_load_store` — Little-endian `sw`/`sh`/`sb`, `lw`/`lh`/`lhu`/`lb`/`lbu`, lane masking, and sign/zero extension
- `test_vector_top_rtl` — Stack frame (`sp = 0x1000`), `division`/`remainder`/`multiply` calls, and register restore
- `test_alu` — All 41 `ALU_CASES` corner vectors across all 10 R-type and 9 I-type ALU operations
- `test_branch` — All 12 `BRANCH_CASES` taken/not-taken vectors across all 6 conditional branches
- `test_jump` — `auipc` (`+/-` offsets), negative `lui`, `jal` (`rd != x0`), and `jalr` corners (odd target `& ~1`, `rd == rs1`, non-zero offset)
- `test_csr_ops` — All 6 Zicsr instructions across writable, read-only (`mhartid`, `misa`), read-as-zero (`satp`), and unlisted (`0x999`) CSRs, including `rs1 = x0` no-write and `uimm = 0` / `0x1F` corners
- `test_csr_trap` — `ecall` trap entry (`mepc <= pc`, `mcause <= 11`, `next_pc = mtvec`), handler CSR read/update, `mret` return (`next_pc = mepc`), and `mtvec = 0` halt
- `reset_first_instr` — Post-reset first-instruction check (`addi x5, x5, 1` at `PC = 0x00` followed by `ecall` halt at `PC = 0x04`)

| Category | Instruction | Verified By (Tests) | RTL Lockstep |
| :--- | :--- | :--- | :--- |
| **U-Type** | `lui` | `test_load_store`, `test_vector_top_rtl`, `test_alu`, `test_branch`, `test_jump`, `test_csr_ops`, `test_iss.py` | [x] Yes |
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
| **I-Type ALU** | `addi` | `imemory_rv32i`, `test_loop_asm`, `x0_and_signed_blt`, `test_load_store`, `test_vector_top_rtl`, `test_alu`, `test_branch`, `test_jump`, `test_csr_ops`, `test_csr_trap`, `reset_first_instr`, `test_iss.py` | [x] Yes |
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
| **Zicsr** | `csrrw` | `test_csr_ops`, `test_csr_trap`, `test_iss.py` | [x] Yes |
| **Zicsr** | `csrrs` | `test_csr_ops`, `test_csr_trap`, `test_iss.py` | [x] Yes |
| **Zicsr** | `csrrc` | `test_csr_ops`, `test_iss.py` | [x] Yes |
| **Zicsr** | `csrrwi` | `test_csr_ops`, `test_csr_trap`, `test_iss.py` | [x] Yes |
| **Zicsr** | `csrrsi` | `test_csr_ops`, `test_iss.py` | [x] Yes |
| **Zicsr** | `csrrci` | `test_csr_ops`, `test_iss.py` | [x] Yes |
| **System** | `ecall` | `test_csr_trap` *(trap to `mtvec`)*, `test_csr_ops`, `reset_first_instr`, `imemory_rv32i`, `test_loop_asm`, `x0_and_signed_blt`, `test_load_store`, `test_alu`, `test_branch`, `test_jump`, `test_iss.py` | [x] Yes |
| **System** | `mret` | `test_csr_trap`, `test_iss.py` | [x] Yes |
| **System** | `ebreak` | `test_iss.py` *(unimplemented guard)*, `tb_ctrl_unit_rv32i.v` *(NOP)* | N/A *(Unimplemented)* |
| **Memory** | `fence` | `test_iss.py` *(unimplemented guard; becomes NOP in 6b)*, `tb_ctrl_unit_rv32i.v` *(NOP)* | N/A *(Unimplemented until 6b)* |

### Verified Corner Cases
- **Post-Reset First Instruction:** First instruction at `RESET_PC = 0x00000000` executes and retires cleanly on the first active cycle after `rst_n` release without skipping or duplicating cycle 0 (`reset_first_instr`).
- **Register `x0` Invariant:** Writes targeting `x0` discard data and retire `rd = 0`, `rd_value = 0x00000000` (`x0_and_signed_blt`, `test_load_store`, `test_csr_ops`).
- **ALU Boundaries:** 32-bit unsigned wraparound, signed overflow (`0x7FFFFFFF + 1`, `0x80000000 - 1`), `imm[10]` (`instr[30] = 1`) on `addi`, `sra`/`srai` sign-bit fill, and upper shift-amount bit masking (`test_alu`).
- **Branch Comparisons:** Signed vs. unsigned ordering across `0xFFFFFFFF` (`-1`) and `0x00000001`, plus taken and not-taken paths for all 6 branch types (`x0_and_signed_blt`, `test_branch`).
- **Jumps & Upper Immediates:** Odd-target `jalr` LSB clearing (`(rs1 + imm) & ~1`), `jalr` with `rd == rs1` and non-zero offset, and negative `auipc`/`lui` immediates at non-zero PC (`test_jump`).
- **Sub-Word Memory Access:** Little-endian byte/halfword lane alignment, partial word overwrites (`sh`/`sb`), masked `mem_data` reporting in retire logs, and `lb`/`lh` sign extension vs. `lbu`/`lhu` zero extension (`test_load_store`).
- **CSR Write Suppression (`rs1 = x0`):** `csrrs` and `csrrc` with `rs1 = x0` perform pure reads without modifying the target CSR, while `csrrw` with `rs1 = x0` still writes `0` (`test_csr_ops`).
- **CSR Immediate Boundaries (`uimm = 0` and `0x1F`):** `csrrsi`/`csrrci` with `uimm = 0` suppress writes (whereas `csrrwi` with `uimm = 0` clears the CSR), and `uimm = 0x1F` zero-extends to `0x0000001F` without reading `regs[rs1]` or sign-extending (`test_csr_ops`).
- **Read-Only, Read-as-Zero & Unlisted CSRs:** Writes/sets/clears to read-only CSRs (`mhartid = 0`, `misa = 0x40000100`), read-as-zero CSRs (`satp` at `0x180`), and unlisted CSR addresses (`0x999`) are ignored and return their fixed values (`test_csr_ops`).
- **Trap Entry & Return:** `ecall` latches `mepc = pc` and `mcause = 11` and redirects `next_pc` to `mtvec` (entering a handler when `mtvec != 0` and halting when `mtvec == 0`), and `mret` resumes execution at `mepc` (`test_csr_trap`).

### Coverage Summary
- **Python ISS (`test_iss.py`):** 45 / 45 implemented instructions verified (`38` RV32I base + `6` Zicsr + `mret`, plus `NotImplementedError` guards for `ebreak` and `fence`; `fence` becomes an implemented NOP in 6b).
- **RTL Lockstep (`compare_retire.py`):** 45 / 45 implemented instructions (including post-reset cycle-0 retirement, odd-target `jalr` `& ~1`, `rd == rs1`, CSR `rs1 = x0` no-write, `uimm = 0` / `0x1F`, read-as-zero `satp`, unlisted `0x999`, and `ecall`/`mret` trap round-trip) verified end-to-end across 11 `.mem` regression programs.