# RV32I Single-Cycle Processor & Lockstep Verification Suite

A 32-bit RISC-V (`RV32I`) single-cycle processor implemented in Verilog with separate instruction and data memories, paired with a cycle-accurate instruction-level Python reference simulator (`model/iss.py`) for instruction-by-instruction lockstep retire verification.

---

## Architecture & Block Diagram

![RV32I Single-Cycle Core Block Diagram](block_diagram.jpeg)

The datapath (`core_single_cycle`) executes one instruction per clock cycle across five logical stages driven by `GLOBAL CLOCK` and active-low `GLOBAL RESET_N`:

1. **Instruction Fetch (IF):**
   - `pc_rv32i` holds the current byte address (`if_pc`), advancing on each rising clock edge when `en = 1`.
   - `imem_rv32i` (word-indexed ROM, default 1024 words / 4 KB via `ADDR_BITS = 10`) outputs `id_instr[31:0]`.
   - `pc_mux` selects `pc_next` between sequential `pc_4_add` (`pc_4_adder_rv32i`) and `jump_target = {ex_alu_out[31:1], 1'b0}` whenever `pc_sel = jump | branch_taken` is asserted.
2. **Instruction Decode & Control (ID):**
   - `reg_file_rv32i` provides two asynchronous read ports (`rs1_data`, `rs2_data`), one synchronous write port (`rd_addr`, `wb_data`, `we = reg_write`), and hardwires `x0` to `32'h0`.
   - `imm_gen_rv32i` sign-extends I-, S-, B-, U-, and J-type immediates (`id_imm[31:0]`) based on `imm_sel[2:0]`.
   - `ctrl_unit_rv32i` decodes `opcode[6:0]`, `funct3[2:0]`, and `instr[30]` into datapath mux selects and memory/register write enables.
3. **Execute & Branch Compare (EX):**
   - `alu_a_sel[1:0]` selects ALU input A from `rs1_data`, `if_pc` (for `AUIPC`, `JAL`, and B-type target calculation), or `32'h0` (for `LUI`).
   - `alu_b_sel` selects ALU input B from `rs2_data` or `id_imm`.
   - The 4-bit `alu_op` ALU computes arithmetic, logical, shift, comparison, and effective memory/jump target results (`ex_alu_out[31:0]`).
   - `branch_cmp_rv32i` evaluates all six signed and unsigned RV32I branch conditions directly on `rs1` and `rs2` when `branch_en` is active.
4. **Memory Access & Sub-Word Alignment (MEM):**
   - `store_align` shifts `rs2` data and generates byte-enable Strobes (`be[3:0]`) from `funct3` and `ex_alu_out[1:0]`.
   - `dmem_rv32i` (byte-addressed 4 KB SRAM, `1024 x 32-bit` words, `ADDR_BITS = 10`) performs range-checked (`in_range`) synchronous byte-lane writes and combinational word reads.
   - `load_extend` extracts the addressed byte/halfword/word from `dmem_rdata` and performs sign- or zero-extension (`load_out[31:0]`).
5. **Writeback (WB):**
   - A 4:1 writeback mux controlled by `wb_sel[1:0]` routes `ex_alu_out`, `load_out`, or `pc_4_add` (link address for `JAL`/`JALR`) back to `wb_data`.

---

## Supported RV32I Instructions (38 / 40 Base Instructions)

| Category | Count | Mnemonics |
| :--- | :---: | :--- |
| **U-Type Upper Immediate** | 2 | `lui`, `auipc` |
| **Unconditional Jumps** | 2 | `jal`, `jalr` *(with hardware LSB clear `& ~1`)* |
| **Conditional Branches** | 6 | `beq`, `bne`, `blt`, `bge`, `bltu`, `bgeu` |
| **Loads** | 5 | `lb`, `lh`, `lw`, `lbu`, `lhu` |
| **Stores** | 3 | `sb`, `sh`, `sw` |
| **I-Type ALU** | 9 | `addi`, `slti`, `sltiu`, `xori`, `ori`, `andi`, `slli`, `srli`, `srai` |
| **R-Type ALU** | 10 | `add`, `sub`, `sll`, `slt`, `sltu`, `xor`, `srl`, `sra`, `or`, `and` |
| **System** | 1 | `ecall` *(halts simulation cleanly)* |

> **Intentionally omitted (`2`):** `fence` (`0x0F`) and `ebreak` (`0x00100073`) are outside the single-core scope and raise `NotImplementedError` in the Python ISS.

---

## How to Run the Tests

Run all commands below from the repository root (`riscv/`).

### 1. Python Reference Model & Unit Tests (`pytest`)

Run the full encoder, decoder, ALU/DMEM cross-check, and bootable program test suite on the Python ISS:

```powershell
pytest model/
```

To generate or inspect `.mem` test images from `model/write_mem.py` (or disassemble any `.mem` / retire log):

```powershell
# List all registered test programs
python model/write_mem.py --list

# Export a specific program to tb/<program>.mem
python model/write_mem.py --program test_alu

# Or overwrite tb/imemory_rv32i.mem directly so Vivado runs it without editing INIT_FILE
python model/write_mem.py --program test_alu -o tb/imemory_rv32i.mem

# Disassemble a .mem file or retire trace
python model/disasm.py -f tb/test_alu.mem
```

### 2. Vivado RTL Simulation

1. Open the Vivado project and confirm the simulation top module is set to **`tb_core_single_cycle`** (`tb/tb_core_single_cycle.v`).
2. Select the program to simulate using either workflow:
   - **Parameter workflow:** Set `INIT_FILE` in `tb_core_single_cycle.v` to the target `.mem` filename (e.g., `"test_alu.mem"`) and ensure that `.mem` file is added under **Simulation Sources**.
   - **Overwrite workflow:** Keep `INIT_FILE = "imemory_rv32i.mem"` and export the desired program with `-o tb/imemory_rv32i.mem`.
3. Click **Run Simulation** (or **Relaunch Simulation**) and then **Run All**.
4. Upon hitting `ecall` (or `next_pc == 0` in `test_vector_top_rtl.mem`), the testbench closes and writes the retired instruction trace (`pc`, `instr`, `rd`, `rd_value`, `next_pc`, `mem_we`, `mem_addr`, `mem_data`) to **`sw/rtl_retire.log`**.

### 3. Lockstep Retire-Log Comparison

Compare the Vivado RTL trace (`sw/rtl_retire.log`) instruction-by-instruction against a fresh Python ISS run on the exact same `.mem` image:

```powershell
# When tb_core_single_cycle ran a specific tb/<program>.mem file:
python model/compare_retire.py --mem tb/test_alu.mem

# When tb_core_single_cycle ran the default tb/imemory_rv32i.mem:
python model/compare_retire.py
```

A clean match prints the total verified row count and exits with status `0`; any divergence prints the exact 1-based retired row number and mismatching fields.

---

## Lockstep Regression Results

Every program below has been verified both in `pytest model/` and in Vivado RTL lockstep via `compare_retire.py` (covering **38 / 38** implemented RV32I instructions plus fault-injection validation in `docs/tb_validation.md`):

| `.mem` File | Expected Retired Rows | Lockstep Result | Coverage Focus |
| :--- | :---: | :---: | :--- |
| `tb/imemory_rv32i.mem` | `45` | **PASS** | Baseline loop sum (`1..10` -> `x6 = 55`) with forward/backward `blt` |
| `tb/test_loop_asm.mem` | `46` | **PASS** | Loop sum (`1..10` -> `x6 = 55`) with `bge` and unconditional `jal x0` |
| `tb/x0_and_signed_blt.mem` | `5` | **PASS** | `x0` write-ignore convention and signed `blt` (`-1 < 1`) |
| `tb/test_load_store.mem` | `43` | **PASS** | Little-endian `sw`/`sh`/`sb`, `lw`/`lh`/`lhu`/`lb`/`lbu`, lane masking, and 12-row extension table |
| `tb/test_vector_top_rtl.mem` | `401` | **PASS** | 4 KB stack frame (`sp = 0x1000`), `division`/`remainder`/`multiply` calls (`a0 = 1`), register restore |
| `tb/test_alu.mem` | `128` | **PASS** | All 41 `ALU_CASES` corner vectors across all 10 R-type and 9 I-type ALU ops |
| `tb/test_branch.mem` | `51` | **PASS** | All 12 `BRANCH_CASES` taken/not-taken vectors across `beq`, `bne`, `blt`, `bge`, `bltu`, `bgeu` |
| `tb/test_jump.mem` | `13` | **PASS** | `auipc` (`+/-` offsets), negative `lui`, `jal`, and `jalr` corners (odd target `& ~1`, `rd == rs1`, `imm != 0`) |

---

## Known Limitations & Design Notes

* **No Misalignment Traps:** Misaligned loads, stores, and instruction fetches are not trapped in hardware.
* **Partial Instruction Decoding:** Illegal and unsupported encodings decode as valid instructions rather than raising an illegal-instruction exception (for example, `MUL` decodes and executes as `ADD` because `ctrl_unit_rv32i` inspects `opcode`, `funct3`, and `instr[30]`).
* **All-Zero Word (`0x00000000`) Handling:** A zero instruction word retires as a `NOP` in the RTL, whereas it raises an error in the Python ISS (`iss.py`).
* **System & Memory-Ordering Instructions:** `ecall` and `ebreak` retire as `NOP`s until Week 6 (with `ecall` used as the simulation halt trigger), and `fence` retires as a `NOP`.
* **Simulation-Only Memory Models:** Instruction and data memories (`imem_rv32i`, `dmem_rv32i`) are behavioral Verilog arrays, and `$readmemh` initialization is for simulation rather than ASIC/FPGA synthesis as-is.
* **Address-Zero Halt Convention:** Any jump or taken branch targeting byte address `0x00000000` (`next_pc == 0`, such as `jalr zero, ra, 0` returning from `main` with `ra = 0`) terminates the run in both the RTL testbench and the ISS lockstep harness.