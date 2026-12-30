# RV32I + Zicsr Single-Cycle Processor & Lockstep Verification Suite

A 32-bit RISC-V (`RV32I` + `Zicsr`, Machine-mode) single-cycle processor implemented in Verilog with split instruction and data memories, paired with a Python golden reference model (`model/iss.py`), a bare-metal `riscv-tests` (`isa/rv32ui`) toolchain flow, and an automated Vivado `xsim` lockstep regression driver (`scripts/run_rv32ui.py`).

---

## Architecture & Block Diagram

![RV32I Single-Cycle Core Block Diagram](block_diagram.jpeg)

The datapath (`core_single_cycle`) executes one instruction per clock cycle across five logical stages driven by `clk` and active-low `rst_n`:

1. **Instruction Fetch (IF):**
   - `pc_rv32i` holds the current byte address (`if_pc`, reset to `32'h0000_0000`), advancing each rising clock edge when `pc_en = 1`.
   - `imem_rv32i` (word-indexed ROM, default 4,096 words / 16 KB via `IMEM_ADDR_BITS = 12`, `INIT_FILE = "prog.mem"`) outputs `id_instr[31:0]`.
   - `pc_next` selects between `mtvec_out` (`trap_en`), `mepc_out` (`mret`), `jump_target = {ex_alu_out[31:1], 1'b0}` (`pc_sel = taken | jump`), and sequential `pc_4_add` (`pc_4_adder_rv32i`).
2. **Instruction Decode & Control (ID):**
   - `reg_file_rv32i` provides two asynchronous read ports (`rs1_data`, `rs2_data`), one synchronous write port (`rd_addr`, `wb_data`, `we = reg_write`), and hardwires `x0` to `32'h0`.
   - `imm_gen_rv32i` sign-extends I-, S-, B-, U-, and J-type immediates (`id_imm[31:0]`) based on `imm_sel[2:0]`.
   - `ctrl_unit_rv32i` decodes `opcode[6:0]`, `funct3[2:0]`, and `instr[30]` (plus system encodings) into datapath mux selects, memory/register write enables, `csr_en`, `trap_en`, and `mret`.
3. **Execute, Branch Compare & CSRs (EX):**
   - `alu_a_sel[1:0]` selects ALU operand A from `rs1_data`, `if_pc` (`AUIPC`, `JAL`, B-type target), or `32'h0` (`LUI`).
   - `alu_b_sel` selects ALU operand B from `rs2_data` or `id_imm`.
   - `alu_rv32i` computes arithmetic, logical, shift, comparison, and effective memory/jump target results (`ex_alu_out[31:0]`).
   - `branch_cmp_rv32i` evaluates all six signed and unsigned RV32I branch conditions on `rs1_data` and `rs2_data` when `branch_en` is asserted.
   - `csr_alu_rv32i` and `csr_file_rv32i` execute the 6 Zicsr instructions (`csrrw`/`csrrs`/`csrrc` and immediate forms) and handle `ecall` trap entry (`mepc <= if_pc`, `mcause <= 11`) across `mstatus`, `misa`, `mtvec`, `mscratch`, `mepc`, `mcause`, and `mhartid` (with `satp`, `medeleg`, `mideleg`, `mie`, `pmpcfg0`, `pmpaddr0`, and unlisted CSRs reading as `0` and ignoring writes).
4. **Memory Access & Sub-Word Alignment (MEM):**
   - `store_align` replicates `rs2_data` byte/halfword lanes onto `st_wdata` (e.g., `0x7A7A7A7A` for `sb`, `0x12341234` for `sh`) and generates byte enables (`st_be[3:0]`) from `funct3` and `ex_alu_out[1:0]`.
   - `dmem_rv32i` (word-organized 16 KB RAM, `DMEM_ADDR_BITS = 12`, `DMEM_INIT_FILE = "prog.mem"`) performs range-checked synchronous byte-lane writes and asynchronous word reads; both memories preload the same unified `prog.mem` image so `.data` and `.tohost` start initialized.
   - `load_extend` extracts the addressed byte/halfword/word from `dmem_rdata` and performs sign- or zero-extension (`load_out[31:0]`).
5. **Writeback (WB):**
   - A 4:1 mux controlled by `wb_sel[1:0]` routes `ex_alu_out` (`00`), `load_out` (`01`), `pc_4_add` (`10`), or `csr_rdata` (`11`) to `wb_data`.

---

## Net Table (`core_single_cycle`)

Internal inter-module nets and top-level retire trace ports connecting the five stages:

| Stage / Group | Net Name | Width | Direction / Source -> Sink | Role |
| :--- | :--- | :---: | :--- | :--- |
| **IF / PC** | `pc_en` | 1 | constant `1'b1` -> `u_pc` | Enables PC advance every cycle |
| **IF / PC** | `if_pc` | 32 | `u_pc` -> `u_imem`, `u_pc_4_adder`, `u_alu_a_mux`, `u_csr_file`, `retire_pc` | Current instruction byte address |
| **IF / PC** | `pc_4_add` | 32 | `u_pc_4_adder` -> `pc_next` mux, `u_wb_mux` | Sequential PC (`if_pc + 4`) and link value for `JAL`/`JALR` |
| **IF / PC** | `jump_target` | 32 | `{ex_alu_out[31:1], 1'b0}` -> `pc_next` mux | Branch/jump target with LSB cleared (`& ~1`) |
| **IF / PC** | `pc_sel` | 1 | `taken \| jump` -> `pc_next` mux | Selects `jump_target` on taken branch or jump |
| **IF / PC** | `pc_next` | 32 | trap/`mret`/`pc_sel` mux -> `u_pc`, `retire_next_pc` | Next architectural PC (`mtvec`, `mepc`, `jump_target`, or `pc_4_add`) |
| **ID / Fields** | `id_instr` | 32 | `u_imem` -> field slices, `u_imm_gen`, `retire_instr` | Raw 32-bit fetched instruction word |
| **ID / Fields** | `id_opcode` | 7 | `id_instr[6:0]` -> `u_ctrl` | Primary instruction opcode |
| **ID / Fields** | `id_rd` | 5 | `id_instr[11:7]` -> `u_reg_file`, `rd_wen`, `retire_rd` | Destination register index |
| **ID / Fields** | `id_funct3` | 3 | `id_instr[14:12]` -> `u_ctrl`, `u_branch_cmp`, `u_store_align`, `u_load_extend`, `u_csr_alu` | Sub-operation selector |
| **ID / Fields** | `id_rs1` | 5 | `id_instr[19:15]` -> `u_reg_file`, `u_csr_alu` | Source register 1 index (also 5-bit `uimm` for CSR immediate ops) |
| **ID / Fields** | `id_rs2` | 5 | `id_instr[24:20]` -> `u_reg_file` | Source register 2 index |
| **ID / Fields** | `id_instr30` | 1 | `id_instr[30]` -> `u_ctrl` | `SUB`/`SRA`/`SRAI` modifier bit |
| **ID / Data** | `rs1_data` | 32 | `u_reg_file` -> `u_alu_a_mux`, `u_branch_cmp`, `u_csr_alu` | Register `rs1` value (`0` when `rs1 == x0`) |
| **ID / Data** | `rs2_data` | 32 | `u_reg_file` -> `u_alu_b_mux`, `u_branch_cmp`, `u_store_align`, `retire_mem_data` | Register `rs2` value (`0` when `rs2 == x0`) |
| **ID / Data** | `id_imm` | 32 | `u_imm_gen` -> `u_alu_b_mux` | Sign-extended immediate |
| **Control** | `imm_sel` | 3 | `u_ctrl` -> `u_imm_gen` | Immediate format selector (I/S/B/U/J) |
| **Control** | `alu_a_sel` | 2 | `u_ctrl` -> `u_alu_a_mux` | ALU operand A select (`00` `rs1`, `01` `if_pc`, `10` `0`) |
| **Control** | `alu_b_sel` | 1 | `u_ctrl` -> `u_alu_b_mux` | ALU operand B select (`0` `rs2`, `1` `id_imm`) |
| **Control** | `alu_op` | 4 | `u_ctrl` -> `u_alu` | ALU operation code |
| **Control** | `wb_sel` | 2 | `u_ctrl` -> `u_wb_mux` | Writeback select (`00` ALU, `01` load, `10` `pc_4_add`, `11` CSR) |
| **Control** | `reg_write` | 1 | `u_ctrl` -> `u_reg_file`, `rd_wen` | Register-file write enable |
| **Control** | `mem_write` | 1 | `u_ctrl` -> `u_dmem`, `retire_mem_we`, `retire_mem_addr`, `retire_mem_data` | Data-memory write enable |
| **Control** | `branch_en` | 1 | `u_ctrl` -> `u_branch_cmp` | Conditional branch enable |
| **Control** | `jump` | 1 | `u_ctrl` -> `pc_sel` | Unconditional jump (`JAL`/`JALR`) |
| **Control** | `csr_en` | 1 | `u_ctrl` -> `u_csr_alu` | Enables Zicsr ALU operation |
| **Control** | `trap_en` | 1 | `u_ctrl` -> `u_csr_file`, `pc_next` mux | `ECALL` trap trigger (latches `mepc`/`mcause`, jumps to `mtvec`) |
| **Control** | `mret` | 1 | `u_ctrl` -> `pc_next` mux | `MRET` return trigger (jumps to `mepc`) |
| **EX** | `ex_alu_a` | 32 | `u_alu_a_mux` -> `u_alu` | Selected ALU operand A |
| **EX** | `ex_alu_b` | 32 | `u_alu_b_mux` -> `u_alu` | Selected ALU operand B |
| **EX** | `ex_alu_out` | 32 | `u_alu` -> `jump_target`, `u_dmem`, `u_store_align`, `u_load_extend`, `u_wb_mux`, `retire_mem_addr` | ALU result / effective byte address |
| **EX** | `taken` | 1 | `u_branch_cmp` -> `pc_sel` | Branch condition outcome |
| **CSR / Trap** | `csr_addr`* | 12 | `id_instr[31:20]` -> `u_csr_file` | 12-bit CSR address |
| **CSR / Trap** | `csr_rdata`* | 32 | `u_csr_file` -> `u_csr_alu`, `u_wb_mux` | Current CSR value (written to `rd` on Zicsr ops) |
| **CSR / Trap** | `csr_wdata`* | 32 | `u_csr_alu` -> `u_csr_file` | Computed CSR write value |
| **CSR / Trap** | `csr_we`* | 1 | `u_csr_alu` -> `u_csr_file` | CSR write enable (suppressed when `rs1`/`uimm == 0` for set/clear) |
| **CSR / Trap** | `mtvec_out`* | 32 | `u_csr_file` -> `pc_next` mux | Trap vector target address on `ECALL` |
| **CSR / Trap** | `mepc_out`* | 32 | `u_csr_file` -> `pc_next` mux | Return PC target address on `MRET` |
| **MEM / WB** | `st_wdata` | 32 | `u_store_align` -> `u_dmem` | Lane-replicated store word (`0x7A7A7A7A` for `sb`, `0x12341234` for `sh`) |
| **MEM / WB** | `st_be` | 4 | `u_store_align` -> `u_dmem` | Byte-lane write enables (`0000` on misaligned stores) |
| **MEM / WB** | `dmem_rdata` | 32 | `u_dmem` -> `u_load_extend` | Raw 32-bit word read from data RAM |
| **MEM / WB** | `load_out` | 32 | `u_load_extend` -> `u_wb_mux` | Lane-selected, sign/zero-extended load value |
| **MEM / WB** | `wb_data` | 32 | `u_wb_mux` -> `u_reg_file`, `retire_rd_value` | Final writeback value committed to `rd` |
| **Retire** | `rd_wen` | 1 | `reg_write && (id_rd != 5'd0)` -> `retire_rd`, `retire_rd_value` | Masks `rd`/`rd_value` to `0` when non-writing or targeting `x0` |
| **Retire** | `store_mask` | 32 | `id_funct3[1:0]` decode -> `retire_mem_data` | Architectural mask (`0xFF` `sb`, `0xFFFF` `sh`, `0xFFFFFFFF` `sw`) |
| **Retire** | `retire_pc` | 32 | `core_single_cycle` output -> `tb_core_single_cycle` | Retiring instruction byte PC |
| **Retire** | `retire_instr` | 32 | `core_single_cycle` output -> `tb_core_single_cycle` | Retiring raw 32-bit instruction word |
| **Retire** | `retire_rd` | 5 | `core_single_cycle` output -> `tb_core_single_cycle` | Architectural destination register (`0` if none/`x0`) |
| **Retire** | `retire_rd_value` | 32 | `core_single_cycle` output -> `tb_core_single_cycle` | Committed value (`0` if `rd == 0`) |
| **Retire** | `retire_next_pc` | 32 | `core_single_cycle` output -> `tb_core_single_cycle` | Next architectural PC |
| **Retire** | `retire_mem_we` | 1 | `core_single_cycle` output -> `tb_core_single_cycle` | `1` for retiring stores, `0` otherwise |
| **Retire** | `retire_mem_addr` | 32 | `core_single_cycle` output -> `tb_core_single_cycle` | Full 32-bit byte address when `mem_we == 1`, else `0` |
| **Retire** | `retire_mem_data` | 32 | `core_single_cycle` output -> `tb_core_single_cycle` | Masked architectural store data (`rs2 & mask`), else `0` |

*\*CSR/trap net names follow the `tb_csr_file` / `specs.md` naming convention; double-check local identifiers (e.g., `csr_mtvec` vs. `mtvec_out`) inside `rtl/single_cycle/core_single_cycle.v` if renamed.*

---

## Supported Instructions (46 Implemented)

| Category | Count | Mnemonics |
| :--- | :---: | :--- |
| **U-Type Upper Immediate** | 2 | `lui`, `auipc` |
| **Unconditional Jumps** | 2 | `jal`, `jalr` *(with hardware LSB clear `& ~1`)* |
| **Conditional Branches** | 6 | `beq`, `bne`, `blt`, `bge`, `bltu`, `bgeu` |
| **Loads** | 5 | `lb`, `lh`, `lw`, `lbu`, `lhu` |
| **Stores** | 3 | `sb`, `sh`, `sw` |
| **I-Type ALU** | 9 | `addi`, `slti`, `sltiu`, `xori`, `ori`, `andi`, `slli`, `srli`, `srai` |
| **R-Type ALU** | 10 | `add`, `sub`, `sll`, `slt`, `sltu`, `xor`, `srl`, `sra`, `or`, `and` |
| **Zicsr** | 6 | `csrrw`, `csrrs`, `csrrc`, `csrrwi`, `csrrsi`, `csrrci` |
| **System** | 2 | `ecall` *(traps to `mtvec`; halts when `mtvec == 0`)*, `mret` *(returns to `mepc`)* |
| **Memory Ordering** | 1 | `fence` *(opcode `0x0F`, `funct3 = 000`; NOP, verified by `rv32ui-fence`)* |

> **Intentionally unsupported (`2`):** `ebreak` (`0x00100073`) and `fence.i` (`0x0F`, `funct3 = 001`) raise `NotImplementedError` in `model/iss.py`.

---

## How to Run Everything

Run all commands below from the repository root (`riscv/`).

### Prerequisites
- Python 3 with `pytest`
- xPack bare-metal RISC-V GCC toolchain (`riscv-none-elf-gcc`, `riscv-none-elf-objcopy`, `riscv-none-elf-nm`) on `PATH`
- Cloned `riscv-tests` repository at `sw/riscv-tests/` (`git clone --recursive https://github.com/riscv-software-src/riscv-tests.git`)
- Vivado command-line simulation tools (`xvlog`, `xelab`, `xsim`), either on `PATH` or passed via `--vivado-bin`

### 1. Python Reference Model & Unit Tests (`pytest`)

```powershell
pytest model/
```

### 2. Batch Regression Driver (`scripts/run_rv32ui.py`)

The driver compiles RTL once into `sim/xsim.dir/core_sim` (`xvlog -sv` + `xelab -debug off --relax -timescale 1ns/1ps`), builds each `rv32ui` `.S` file into `sim/build/<name>.mem`, extracts `tohost` with `riscv-none-elf-nm`, copies each image to `sim/prog.mem`, runs `xsim core_sim -runall -testplusarg TRACE=... -testplusarg TOHOST=...`, calls `model/compare_retire.py`, prints the summary table, and exits non-zero if any row's `ISS`, `RTL`, or `Compare` column is not `PASS`:

```powershell
# Full regression: 41 rv32ui tests + 11 custom tb/*.mem tests (explicit Vivado path)
python scripts/run_rv32ui.py --vivado-bin "C:/Xilinx/2025.1/Vivado/bin" --include-custom

# All 41 rv32ui tests only (omit --vivado-bin if Vivado bin is already on PATH)
python scripts/run_rv32ui.py

# Fast software + Python ISS check only (no Vivado needed)
python scripts/run_rv32ui.py --iss-only

# Subset of rv32ui tests (reusing the already-elaborated core_sim snapshot)
python scripts/run_rv32ui.py --vivado-bin "C:/Xilinx/2025.1/Vivado/bin" --tests simple add lui --no-compile-rtl
```

Useful optional flags: `--work-dir <dir>` (default `sim/`), `--gcc-prefix <prefix>` (default `riscv-none-elf-`), `--skip <names...>`, and `--max-steps <N>` (default `5000`).

### 3. Manual Single-Program Workflow

To compile, simulate, and compare one program manually without the driver:

```powershell
# Build ELF -> raw binary -> .mem and check tohost address
riscv-none-elf-gcc -march=rv32i_zicsr -mabi=ilp32 -static -mcmodel=medany `
  -fvisibility=hidden -nostdlib -nostartfiles -Wl,--no-warn-rwx-segments `
  -I sw/riscv-tests/env/p -I sw/riscv-tests/isa/macros/scalar `
  -T sw/link.ld sw/riscv-tests/isa/rv32ui/simple.S -o sim/build/simple.elf
riscv-none-elf-objcopy -O binary sim/build/simple.elf sim/build/simple.bin
python model/bin2mem.py sim/build/simple.bin -o sim/build/simple.mem
riscv-none-elf-nm sim/build/simple.elf | Select-String " tohost$"

# Run on the elaborated snapshot inside sim/ and compare lockstep
Copy-Item sim/build/simple.mem sim/prog.mem
Push-Location sim
& "C:/Xilinx/2025.1/Vivado/bin/xsim.bat" core_sim -runall -testplusarg "TOHOST=1c0" -testplusarg "TRACE=logs/simple.log"
Pop-Location
python model/compare_retire.py --mem sim/build/simple.mem --tohost 0x1c0 --rtl-log sim/logs/simple.log --imem-addr-bits 12
```

For custom `tb/*.mem` programs (generated by `python model/write_mem.py --program <name>`), omit `TOHOST` / `--tohost` so both the testbench and comparator halt on `next_pc == 0`.

---

## Lockstep Regression Results

### Net Summary

| Suite | Executed | Skipped | ISS | RTL | Compare |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Custom directed `.mem` (`tb/*.mem`) | `11` | `0` | `11/11` | `11/11` | `11/11` |
| Official `riscv-tests/isa/rv32ui` | `41` | `2` | `41/41` | `41/41` | `41/41` |
| **Total** | **`52`** | **`2`** | **`52/52`** | **`52/52`** | **`52/52`** |

### Skipped `rv32ui` Tests (`2`)

| Test | Reason Skipped |
| :--- | :--- |
| `fence_i` | Self-modifying code cannot work with separate instruction ROM (`imem_rv32i`) and data RAM (`dmem_rv32i`); `fence.i` (`funct3 = 001`) raises `NotImplementedError` in `model/iss.py`. |
| `ma_data` | Misaligned memory-access traps are not implemented in hardware (`store_align` clears `be` to `4'b0000` instead of trapping, and `iss.py` raises `ValueError`). |

### Per-Test Results Table (`scripts/run_rv32ui.py --include-custom`)

| Test | TOHOST | ISS | RTL | Retire | Compare |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `imemory_rv32i` | `-` | PASS | PASS | `45` | PASS |
| `test_loop_asm` | `-` | PASS | PASS | `46` | PASS |
| `x0_and_signed_blt` | `-` | PASS | PASS | `5` | PASS |
| `test_load_store` | `-` | PASS | PASS | `43` | PASS |
| `test_vector_top_rtl` | `-` | PASS | PASS | `401` | PASS |
| `test_alu` | `-` | PASS | PASS | `128` | PASS |
| `test_branch` | `-` | PASS | PASS | `51` | PASS |
| `test_jump` | `-` | PASS | PASS | `13` | PASS |
| `test_csr_ops` | `-` | PASS | PASS | `64` | PASS |
| `test_csr_trap` | `-` | PASS | PASS | `13` | PASS |
| `reset_first_instr` | `-` | PASS | PASS | `2` | PASS |
| `add` | `0x6c0` | PASS | PASS | `508` | PASS |
| `addi` | `0x480` | PASS | PASS | `285` | PASS |
| `and` | `0x680` | PASS | PASS | `528` | PASS |
| `andi` | `0x3c0` | PASS | PASS | `241` | PASS |
| `auipc` | `0x240` | PASS | PASS | `101` | PASS |
| `beq` | `0x4c0` | PASS | PASS | `334` | PASS |
| `bge` | `0x500` | PASS | PASS | `352` | PASS |
| `bgeu` | `0x540` | PASS | PASS | `377` | PASS |
| `blt` | `0x4c0` | PASS | PASS | `334` | PASS |
| `bltu` | `0x4c0` | PASS | PASS | `359` | PASS |
| `bne` | `0x4c0` | PASS | PASS | `334` | PASS |
| `fence` | `0x2c0` | PASS | PASS | `142` | PASS |
| `jal` | `0x240` | PASS | PASS | `98` | PASS |
| `jalr` | `0x2c0` | PASS | PASS | `158` | PASS |
| `lb` | `0x400` | PASS | PASS | `272` | PASS |
| `lbu` | `0x400` | PASS | PASS | `272` | PASS |
| `ld_st` | `0x1040` | PASS | PASS | `1007` | PASS |
| `lh` | `0x440` | PASS | PASS | `288` | PASS |
| `lhu` | `0x440` | PASS | PASS | `297` | PASS |
| `lui` | `0x240` | PASS | PASS | *—* | PASS |
| `lw` | `0x480` | PASS | PASS | `302` | PASS |
| `or` | `0x6c0` | PASS | PASS | `531` | PASS |
| `ori` | `0x3c0` | PASS | PASS | `248` | PASS |
| `sb` | `0x600` | PASS | PASS | `461` | PASS |
| `sh` | `0x680` | PASS | PASS | `514` | PASS |
| `simple` | `0x1c0` | PASS | PASS | `84` | PASS |
| `sll` | `0x740` | PASS | PASS | `536` | PASS |
| `slli` | `0x480` | PASS | PASS | `284` | PASS |
| `slt` | `0x6c0` | PASS | PASS | `502` | PASS |
| `slti` | `0x440` | PASS | PASS | `280` | PASS |
| `sltiu` | `0x440` | PASS | PASS | `280` | PASS |
| `sltu` | `0x6c0` | PASS | PASS | `502` | PASS |
| `sra` | `0x780` | PASS | PASS | *—* | PASS |
| `srai` | `0x480` | PASS | PASS | *—* | PASS |
| `srl` | `0x780` | PASS | PASS | `549` | PASS |
| `srli` | `0x480` | PASS | PASS | `293` | PASS |
| `st_ld` | `0x8c0` | PASS | PASS | `527` | PASS |
| `sub` | `0x6c0` | PASS | PASS | `500` | PASS |
| `sw` | `0x6c0` | PASS | PASS | `522` | PASS |
| `xor` | `0x6c0` | PASS | PASS | `530` | PASS |
| `xori` | `0x3c0` | PASS | PASS | `250` | PASS |

*Skipped (`2`): `fence_i`, `ma_data`. Result: `52/52` passed (`rv32ui 41/41 on ISS and RTL`).*
*Note: Passing retire counts for `lui`, `sra`, and `srai` are marked `—` because only their Mutant A early-abort logs (`95`, `98`, and `96`) were recorded earlier; fill those three cells from your clean `scripts/run_rv32ui.py --include-custom` run. Fault-injection results are documented in `docs/tb_validation.md`.*

---

## Limitations

* **No misaligned-access traps:** `ma_data` is skipped; RTL ignores `imem_addr[1:0]` on instruction fetches and suppresses misaligned stores (`be = 4'b0000`) instead of trapping, while `model/iss.py` raises `ValueError` on misaligned halfword/word accesses.
* **No self-modifying code (`fence.i`):** `fence_i` is skipped because instruction ROM (`imem_rv32i`) and data RAM (`dmem_rv32i`) are separate behavioral arrays with no coherence/refetch path; `fence.i` (`0x0F`, `funct3 = 001`) raises `NotImplementedError` in `iss.py`, whereas `fence` (`funct3 = 000`) retires as a NOP.
* **No `ebreak` or illegal-instruction exceptions:** `ebreak` raises `NotImplementedError` in `iss.py` and retires as a NOP in RTL; partial instruction decoding in `ctrl_unit_rv32i` does not check every reserved bit field, so unsupported encodings (such as `MUL`) decode as existing RV32I ops rather than raising an illegal-instruction trap.
* **All-zero word (`0x00000000`) mismatch:** Executes as a `NOP` in RTL, whereas `iss.py` raises `NotImplementedError`.
* **Machine-mode only with minimal CSRs and no interrupts:** Only `mstatus`, `misa`, `mtvec`, `mscratch`, `mepc`, `mcause`, and `mhartid` are backed by registers/constants (`satp`, `medeleg`, `mideleg`, `mie`, `pmpcfg0`, `pmpaddr0`, and unlisted CSRs such as `mnstatus` read as `0` and ignore writes); privilege modes (S/U), MMU/virtual memory, PMP, `mstatus` interrupt-stack fields, and external/timer interrupts are not implemented.
* **Base integer ISA only:** No `M` (multiply/divide), `A` (atomics), `C` (compressed), or floating-point (`F`/`D`) extensions.
* **Simulation-only unified memory preload (16 KB):** `imem_rv32i` and `dmem_rv32i` are behavioral arrays sized to `ADDR_BITS = 12` (4,096 words / 16 KB) that both load `prog.mem` via `$readmemh` at time `0`; this is intended for simulation rather than direct ASIC/FPGA BRAM partitioning.
* **Simulation halt & timeout conventions:** Runs stop on a retiring store to `TOHOST` when `+TOHOST` is non-zero, or on `retire_next_pc == 0x0000_0000` when `TOHOST` is omitted (so non-`tohost` programs cannot branch/jump to address `0x0` without halting). `MAX_CYCLES = 5000` guards against infinite loops.
* **Mixed Verilog timescale directives:** `tb_core_single_cycle.v` specifies `` `timescale 1ns / 1ps `` while RTL modules omit it, so batch `xelab` runs require `--relax -timescale 1ns/1ps`.