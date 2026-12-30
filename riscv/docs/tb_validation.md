# Testbench Validation & Fault-Injection Report (`docs/tb_validation.md`)

This document records fault-injection (mutation testing) experiments conducted against our RV32I RTL modules and their self-checking testbenches. By selectively introducing hardware bugs or disabling architectural guards, we verify that our testbenches actively catch design defects and document how redundant ("belt-and-suspenders") protections behave in simulation versus synthesis.

---

## 1. `reg_file_rv32i.v` & `tb_reg_file.v`

### Baseline Protections
1. **Write-Port `x0` Guard:**
   ```verilog
   if (we && (rd_addr != 5'd0)) begin
       regs[rd_addr] <= rd_data;
   end
   ```
2. **Read-Port `x0` Hardwire Muxes:**
   ```verilog
   assign rs1_data = (rs1_addr == 5'd0) ? 32'b0 : regs[rs1_addr];
   assign rs2_data = (rs2_addr == 5'd0) ? 32'b0 : regs[rs2_addr];
   ```
3. **Simulation Zero-Initialization (`ifndef SYNTHESIS`):**
   Zeros `regs[0:31]` at `t = 0` so bare-metal programs (such as `test_vector_top.mem`) start from deterministic `0` values matching `ISS.__init__`, without adding a hardware reset pin that would block FPGA LUT-RAM inference.

### Fault-Injection Summary

| Run | Mutation Applied | Result | Explanation |
| :--- | :--- | :--- | :--- |
| **Run 1** | Remove write-port `rd_addr != 5'd0` guard (`if (we) regs[rd_addr] <= rd_data;`) | **0 failures** | `0xDEADBEEF` is written into `regs[0]`, **but** the read-port muxes still intercept `rs1_addr == 0` and `rs2_addr == 0` and return `32'b0`. |
| **Run 2** | Remove read-port `x0` muxes (`assign rs1_data = regs[rs1_addr];` and `rs2_data`) | **0 failures** | `initial` sets `regs[0] = 0` at `t = 0`, and the write-port guard prevents `regs[0]` from ever being overwritten. |
| **Run 3 (Write + Read `x0` guards removed)** | Both `x0` write guard and `x0` read muxes removed (`initial` active) | **2+ failures (`got=deadbeef exp=00000000`)** | With both layers of `x0` protection removed, writing to `x0` mutates `regs[0]` and leaks directly onto `rs1_data` and `rs2_data`. |
| **Run 4 (`ifndef SYNTHESIS` commented out)** | Zero-init loop disabled (`x0` guards active) | **2 failures (`got=xxxxxxxx exp=00000000`)** | `x0` stays `0` via read muxes, but `x1` and `x2` start at `32'hxxxxxxxx`, failing the pre-`posedge` read-old-before-write checks. |

---

## 2. `imem_rv32i.v` & `tb_imem_rv32i.v`

### Baseline Addressing & Initialization
* **Word Index Slice:** `wire [ADDR_BITS-1:0] word_index = imem_addr[ADDR_BITS+1 : 2];` (drops byte-offset bits `[1:0]` to convert byte addresses into 32-bit word indices).
* **High-Address Bounds Check:** `wire in_range = (imem_addr[31 : ADDR_BITS+2] == 0);` (returns `32'h0000_0000` and logs a simulation warning instead of aliasing out-of-range PCs back to word `0`).
* **Pre-Zeroed Memory Array (`ifndef SYNTHESIS`):** Loops across `0 .. DEPTH_WORDS-1` setting `mem[i] = 32'h0000_0000` before calling `$readmemh(INIT_FILE, mem)` so unwritten words return the defined RISC-V illegal instruction `0x00000000` rather than `32'hxxxxxxxx`.

### Note on Missing-File Behaviour
Because `mem[]` is filled with `32'h0000_0000` *before* `$readmemh(INIT_FILE, mem)` runs, a missing or misnamed `.mem` file (or running the simulator from the wrong working directory) no longer leaves `mem[0]` as `32'hxxxxxxxx`. Without an explicit guard, Check 1 would simply fail on all 10 words with `got=0x00000000`—which still fails loudly, but obscures the root cause.

To keep missing-file diagnostics immediate and unambiguous, `tb_imem_rv32i.v` inspects `imem_rdata` at `imem_addr = 32'h0000_0000` right at startup:
```verilog
imem_addr = 32'h0000_0000;
#1;
if (imem_rdata === 32'h0000_0000 || ^imem_rdata === 1'bx) begin
    $display("FATAL: program file not loaded (word 0 is %h). Check working directory and INIT_FILE.", imem_rdata);
    $finish;
end
```

### Wrong-Slice Fault-Injection Experiment (`imem_addr[ADDR_BITS-1 : 0]`)

* **Injected Bug:** Replace `imem_addr[ADDR_BITS+1 : 2]` with `imem_addr[ADDR_BITS-1 : 0]` (`ADDR_BITS = 10`, `DEPTH_WORDS = 1024`), forgetting to skip the two byte-offset bits `imem_addr[1:0]`.
* **Effect on Indexing:** Byte address `A` indexes `mem[A % 1024]` instead of `mem[A >> 2]`. Every word increment (`+4` bytes) jumps by **4 words** in `mem[]`, and byte offsets `+1, +2, +3` step across adjacent instruction words!

#### Pass / Fail Table Across All Testbench Checks

| Check | Test Case / Address | Expected (`[11:2]`) | Actual with Bug (`[9:0]`) | Pass / Fail | Why |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **Startup Guard** | `0x0000_0000` (`k=0`) | `0x0010_0293` (`mem[0]`) | `0x0010_0293` (`mem[0]`) | **PASS** | `0 >> 2` and `0 & 0x3FF` both evaluate to index `0`. |
| **1. Word Index (`k=0`)** | `0x0000_0000` | `0x0010_0293` (`mem[0]`) | `0x0010_0293` (`mem[0]`) | **PASS** | Address `0` is invariant to missing right-shift. |
| **1. Word Index (`k=1`)** | `0x0000_0004` | `0x0000_0313` (`mem[1]`) | `0x0000_0013` (`mem[4]`) | **FAIL** | Reads `mem[4]` (`nop`) instead of `mem[1]`. |
| **1. Word Index (`k=2`)** | `0x0000_0008` | `0x00B0_0393` (`mem[2]`) | `0x00A0_0513` (`mem[8]`) | **FAIL** | Reads `mem[8]` instead of `mem[2]`. |
| **1. Word Index (`k=3..9`)** | `0x0000_000C` .. `0x0000_0024` | `mem[3]` .. `mem[9]` (all non-zero) | `0x0000_0000` (`mem[12]` .. `mem[36]`) | **FAIL (7x)** | Indices `12, 16, ..., 36` land past the 10-word program in zero-filled memory. |
| **2. Byte Offsets (`k=0`)** | `0x01, 0x02, 0x03` (`4k+1..3`) | `0x0010_0293` (`mem[0]`) | `mem[1]`, `mem[2]`, `mem[3]` | **FAIL (3x)** | Low bits `[1:0]` step across three different instructions instead of being ignored. |
| **2. Byte Offsets (`k=1`)** | `0x05, 0x06, 0x07` | `0x0000_0313` (`mem[1]`) | `mem[5]`, `mem[6]`, `mem[7]` | **FAIL (3x)** | Steps across `mem[5..7]`. |
| **2. Byte Offsets (`k=2`)** | `0x09, 0x0A, 0x0B` | `0x00B0_0393` (`mem[2]`) | `mem[9]`, `0x0`, `0x0` | **FAIL (3x)** | `0x09` reads `mem[9]`; `0x0A` and `0x0B` read unwritten `mem[10..11] = 0`. |
| **2. Byte Offsets (`k=3..9`)** | `4k+1..3` (`0x0D..0x27`) | `mem[3]` .. `mem[9]` (all non-zero) | `0x0000_0000` (`mem[13..39]`) | **FAIL (21x)** | All land in unwritten zero-filled slots (`index >= 13`), mismatching non-zero `expected_prog[3..9]`. |
| **3a. Async Hop (word 7)** | `0x0000_001C` | `0xFE72_C8E3` (`mem[7]`) | `0x0000_0000` (`mem[28]`) | **FAIL** | Combinational `#1` timing works, but `mem[28]` is `0`. |
| **3b. Async Hop (word 0)** | `0x0000_0000` | `0x0010_0293` (`mem[0]`) | `0x0010_0293` (`mem[0]`) | **PASS** | Address `0` maps to `mem[0]`. |
| **3c. Async Hop (word 9)** | `0x0000_0024` | `0x0000_0073` (`mem[9]`) | `0x0000_0000` (`mem[36]`) | **FAIL** | Reads `mem[36] = 0`. |
| **4a. Unwritten Word 10** | `0x0000_0028` | `0x0000_0000` (`mem[10]`) | `0x0000_0000` (`mem[40]`) | **PASS** | Both `mem[10]` and `mem[40]` are unwritten (`0`). |
| **4b. Unwritten Word 256** | `0x0000_0400` | `0x0000_0000` (`mem[256]`) | `0x0010_0293` (`mem[0]`) | **FAIL** | `0x400` (`11'b100_0000_0000`) has `[9:0] == 0`, so the wrong slice wraps in-range byte address `0x400` back to `mem[0]`! |
| **4c. Unwritten Word 1023** | `0x0000_0FFC` | `0x0000_0000` (`mem[1023]`) | `0x0000_0000` (`mem[1020]`) | **PASS** | `0xFFC & 0x3FF = 1020`, which is also unwritten (`0`). |
| **5a–5c. Out-of-Range** | `0x1000`, `0x1014`, `0xFFFF_FFFC` | `0x0000_0000` + `WARNING` | `0x0000_0000` + `WARNING` | **PASS (3x)** | `in_range` checks `imem_addr[31:12] == 0` independently of `word_index` and forces `0`. |
| **5d. In-Range Recovery** | `0x0000_0014` (word 5) | `0x0053_0333` (`mem[5]`) | `0x0000_0000` (`mem[20]`) | **FAIL** | Reads `mem[20] = 0` instead of `mem[5]`. |

**Total Fault-Injection Result:** **43 failures** caught across Checks 1, 2, 3, 4b, and 5d (`0` failures on baseline `[ADDR_BITS+1:2]`).

---

## 3. `ctrl_unit_rv32i.v` & `tb_ctrl_unit_rv32i.v`

### Baseline Decoding Protections
1. **Guarded `instr30` Check on `OPC_OP_IMM` (`0010011`):**
   ```verilog
   if (funct3 == 3'b101) begin
       alu_op = {instr30, funct3}; // SRLI (0101) vs SRAI (1101)
   end else begin
       alu_op = {1'b0, funct3};    // Force bit 3 = 0 for ADDI..ANDI
   end
   ```
   In I-type instructions (`ADDI`, `SLTI`, `SLTIU`, `XORI`, `ORI`, `ANDI`), `instr[30]` is simply bit 10 of the 12-bit immediate (`imm[10]`), *not* a `funct7` modifier. Only right-shifts (`funct3 == 3'b101`) use `instr[30]` to distinguish `SRLI` from `SRAI`.
2. **Constant-Zero ALU Operand A Select for `LUI` (`0110111`):**
   `LUI` sets `alu_a_sel = ALU_A_ZERO` (`2'b10`) so the shared main ALU computes `0 + imm_u = imm_u`, distinctly separated from `AUIPC`, which sets `alu_a_sel = ALU_A_PC` (`2'b01`) to compute `PC + imm_u`.

### Deliberate-Bug Predictions vs. Measured Results (54 Cases Checked)

| Experiment / Mutation | Pre-Run Prediction | Measured Simulation Result | Match? |
| :--- | :--- | :--- | :---: |
| **Bug 1:** `OPC_OP_IMM` always assigns `alu_op = {instr30, funct3};` (removing the `funct3 == 3'b101` guard) | **6 errors**, all on `alu_op`: `ADDI`, `SLTI`, `SLTIU`, `XORI`, `ORI`, and `ANDI` when `instr30 = 1`. `SRLI` and `SRAI` stay clean, as does `SLLI` (tested only with valid `instr30 = 0`). | **6 errors** out of 54 cases checked (exact match on all 6 `i30=1` I-type ALU cases). | **100% Match** |
| **Bug 2:** `OPC_LUI` assigns `alu_a_sel = ALU_A_PC` (`2'b01`) instead of `ALU_A_ZERO` (`2'b10`) | **2 errors**, both on `alu_a_sel`: the baseline `LUI` case and the `Ignored i30=1 on LUI` case. All other 52 cases remain clean. | **2 errors** out of 54 cases checked (exact match on both `LUI` cases). | **100% Match** |

### Raw Simulation Error Logs

#### Experiment 1: Unconditional `{instr30, funct3}` in `OPC_OP_IMM`
```text
Error: I-type ADDI (i30=1): alu_op mismatch: got=1000 exp=0000
Error: I-type SLTI (i30=1): alu_op mismatch: got=1010 exp=0010
Error: I-type SLTIU (i30=1): alu_op mismatch: got=1011 exp=0011
Error: I-type XORI (i30=1): alu_op mismatch: got=1100 exp=0100
Error: I-type ORI (i30=1): alu_op mismatch: got=1110 exp=0110
Error: I-type ANDI (i30=1): alu_op mismatch: got=1111 exp=0111
Control unit test finished: 54 cases checked, 6 errors.
```
* **Architectural Impact:** Without this guard, an instruction like `addi x1, x0, 1024` (`imm = 12'h400`, which sets `instr[30] = 1`) emits `alu_op = 4'b1000` (`SUB`), computing `0 - 1024 = -1024` instead of `+1024`! Similarly, `SLTI`..`ANDI` emit undefined `4'b1xxx` ALU opcodes whenever `imm[10] == 1`.

#### Experiment 2: `LUI` Uses `alu_a_sel = 2'b01` (`PC`) Instead of `2'b10` (`0`)
```text
Error: LUI: alu_a_sel mismatch: got=01 exp=10
Error: Ignored i30=1 on LUI: alu_a_sel mismatch: got=01 exp=10
Control unit test finished: 54 cases checked, 2 errors.
```
* **Architectural Impact:** Setting `alu_a_sel = 2'b01` turns `LUI` into `AUIPC` (`PC + imm_u`), silently passing any test where `LUI` happens to execute at `PC = 0x0000_0000` while corrupting `rd` at every non-zero `PC` (such as `lui s0, 0x1` at `PC = 0x0000_0014` in `test_vector_top`).


## 4. Regression Suite Under Test

- **Original / baseline programs:** `imemory_rv32i` (loop sum with `blt`), `test_loop_asm` (loop sum with `bge` + `jal x0`), `x0_and_signed_blt`, `test_load_store`, `test_vector_top_rtl`
- **Full-coverage programs:** `test_alu`, `test_branch`, `test_jump_upper` (`test_jump`)

---

### Fault-Injection Summary Table

| # | RTL Mutation | Failing Program(s) | Passing Programs | First Mismatch in `compare_retire.py` |
| :---: | :--- | :--- | :--- | :--- |
| **1** | `jump_target = ex_alu_out` (remove `& ~1` bit-0 clear on `JALR`) | **`test_jump_upper`** *(0 of the old programs fail)* | All old programs (`imemory_rv32i`, `test_loop_asm`, `x0_and_signed_blt`, `test_load_store`, `test_vector_top_rtl`), `test_alu`, `test_branch` | **`test_jump_upper` — Retired Row 8** (`PC = 0x00000020`, `jalr x0, x8, 0` with `x8 = 0x29`): `next_pc` logs `0x00000029` instead of `0x00000028` |
| **2** | `load_extend` treats `LB` as `LBU` (zero-extends instead of sign-extending) | **`test_load_store`** | `imemory_rv32i`, `test_loop_asm`, `x0_and_signed_blt`, `test_vector_top_rtl`, `test_alu`, `test_branch`, `test_jump_upper` | **`test_load_store` — Retired Row 6** (`PC = 0x00000014`, `lb x4, -4(x1)` on byte `0xEF`): `rd_value` logs `0x000000EF` instead of `0xFFFFFFEF` |
| **3** | `wb_mux` sends `ex_alu_out` instead of `pc_4_add` for `JAL` and `JALR` | **`test_vector_top_rtl`** *(old)*, **`test_jump_upper`** *(new)* | `imemory_rv32i`, **`test_loop_asm`**, `x0_and_signed_blt`, `test_load_store`, `test_alu`, `test_branch` | **`test_vector_top_rtl` — Retired Row 12** (`PC = 0x0000002C`, `jal ra, division`): `rd_value` logs `0x000000AC` instead of `0x00000030` (and `jalr zero, ra, 0` loops forever in `division`) |
| **4** | Remove `$signed` from `SRA` in the ALU (`>>>` behaves as logical `>>`) | **`test_alu`** | All old programs (`imemory_rv32i`, `test_loop_asm`, `x0_and_signed_blt`, `test_load_store`, `test_vector_top_rtl`), `test_branch`, `test_jump_upper` | **`test_alu` — Retired Row 61** (`PC = 0x000000F0`, `sra x3, x1, x2` with `0x80000000 >>> 1`): `rd_value` logs `0x40000000` instead of `0xC0000000` |
| **5** | Remove `$signed` from `BLT` in `branch_cmp` (`<` compares unsigned) | **`test_branch`**, **`x0_and_signed_blt`** | `imemory_rv32i`, `test_loop_asm`, `test_load_store`, `test_vector_top_rtl`, `test_alu`, `test_jump_upper` | **`test_branch` — Retired Row 25** (`PC = 0x00000068`, `blt x1, x2, +8` with `-1 < 1`): `next_pc` logs `0x0000006C` (not taken) instead of `0x00000070` (taken) |

---

### Detailed Mutation Analysis

#### 1. Remove Bit-0 Clear on `jump_target` (`jump_target = ex_alu_out`)
- **Old programs:** None fail. `JAL` and B-type branches encode even offsets (`imm[0] = 0`) added to 4-byte-aligned PCs. In `test_vector_top_rtl`, `jalr zero, ra, 0` only ever jumps to `ra` values produced by `jal ra, ...` (`PC + 4`, a multiple of 4) or reset (`0x0`), so `(rs1 + imm)` already has bit 0 equal to `0`.
- **Gap closed by `test_jump_upper`:** At `0x1C`, `addi x8, x6, 25` constructs the odd target address `0x00000029`. At **Retired Row 8 (`PC = 0x20`, `jalr x0, x8, 0`)**, the ISS clears bit 0 and expects `next_pc = 0x00000028`, whereas the mutated RTL outputs `next_pc = 0x00000029`, triggering an immediate `next_pc` mismatch in `compare_retire.py`.

#### 2. `load_extend` Treats `LB` as `LBU`
- **Failing program:** `test_load_store` (the only program executing byte loads).
- **Exact failure point:** After storing `0xDEADBEEF` to `0x100`, **Retired Row 6 (`PC = 0x14`, `ffc08203`: `lb x4, -4(x1)`)** loads byte lane 0 (`0xEF`, MSB = `1`). Without sign extension, RTL writes `0x000000EF` instead of `0xFFFFFFEF` and fails `compare_retire.py` on `rd_value` (as do subsequent negative `lb` rows at `0x1C`, `0x80`, and `0x84`).

#### 3. `wb_mux` Sends `ex_alu_out` Instead of `pc_4_add` for `JAL` and `JALR`
- **Why `test_loop_asm` still passes:** Although `test_loop_asm` executes `jal x0, -12` ten times, its destination register is `x0` (`rd = 0`). Writes to `x0` are discarded by the register file and masked to `0x00000000` in the retire log, hiding the corrupted writeback mux output.
- **Old program that uses and reads a real link value:** **`test_vector_top_rtl`** (and the archived 56-word `test_vector_top`). `main` executes `jal ra, division`, writing to `ra` (`x1 != 0`), and `division` reads `ra` back via `jalr zero, ra, 0` to return.
  - **Lockstep failure:** Caught immediately at **Retired Row 12 (`PC = 0x2C`, `080000ef`)** in 57-word `test_vector_top_rtl` (or Row 11 at `PC = 0x28` in 56-word `test_vector_top`), where `rd_value` logs the jump target `0x000000AC` (`division`) instead of `PC + 4` (`0x00000030`).
  - **Runtime failure:** When `division` executes `jalr zero, ra, 0`, it jumps back to `division` (`0xAC`) instead of returning to `main`, causing an infinite loop until `MAX_CYCLES` times out.
- **New program:** **`test_jump_upper`** also fails at **Retired Row 6 (`PC = 0x14`, `jalr x7, x6, 12`)**, logging `rd_value = 0x0000001C` instead of `0x00000018` (and again at `0x30` and `0x38`).

#### 4. Remove `$signed` from `SRA` in the ALU
- **Failing program:** `test_alu` (covers both `SRA` and `SRAI`; none of the older programs use arithmetic right shift).
- **Exact failure point:** In the 128-word `test_alu` program, Case 20 (`"sra 0x80000000 by 1"`) retires at **Retired Row 61 (`PC = 0x0F0`, `4020d1b3`: `sra x3, x1, x2`)**. Without `$signed`, `0x80000000 >>> 1` zero-fills bit 31 and produces `rd_value = 0x40000000` instead of `0xC0000000` (and subsequently fails `"sra 0xFFFFFFFF by 31"` at Row 64 / `PC = 0x0FC` and `"srai 0x80000000 by 31"` at Row 124 / `PC = 0x1EC` if shared shift logic is used).

#### 5. Remove `$signed` from `BLT` in `branch_cmp`
- **Failing programs:** `test_branch` and `x0_and_signed_blt`.
  - **`test_branch`:** Fails at **Retired Row 25 (`PC = 0x68`, `0020c463`: `blt x1, x2, +8`)** on Case 5 (`"blt taken (-1 < 1 signed)"`, `x1 = 0xFFFFFFFF`, `x2 = 0x00000001`). Unsigned comparison evaluates `0xFFFFFFFF < 1` as false, logging `next_pc = 0x0000006C` instead of `0x00000070` and executing the fall-through marker `addi x3, x0, 5`.
  - **`x0_and_signed_blt`:** Also fails at **Retired Row 4 (`PC = 0x0C`, `blt x5, x6, +8` with `-1` vs. `1`)**, falling through to `0x10` instead of branching to `0x14`.
- **Why `imemory_rv32i` and `test_vector_top_rtl` still pass:** Both execute `blt` exclusively on non-negative operands (`1..11` in `imemory_rv32i`, and `0..2325` vs. `71` in `division` / `remainder` of `test_vector_top_rtl`), where MSB = `0` and signed `<` agrees with unsigned `<`[cite: 2, 4, 5].


---

## 5. CSR Unit-Testbench Fault-Injection Validation (`tb_csr_file` & `tb_csr_alu`)

This section records module-level fault-injection tests on `csr_file` and `csr_alu` (`csr_alu_rv32i`) using their table-driven unit testbenches (`tb_csr_file.v`, 48 vectors; `tb_csr_alu.v`, 19 vectors, with `csr_wdata` checked only when `expected_we === 1'b1`).

### CSR Fault-Injection Summary Table

| # | RTL Mutation | Target Testbench | Failing Row(s) | Mismatch Count & First Failure |
| :---: | :--- | :--- | :--- | :--- |
| **1** | `csr_file`: make `misa` (`0x301`) a writable `reg` resetting to `0x40000100` | **`tb_csr_file`** | Row `22` (`4a`) | **`1` mismatch** — Row `22`: `csr_rdata` logs `0xffffffff` instead of `0x40000100` |
| **2** | `csr_file`: swap synchronous `else if` priority so `csr_we` precedes `trap_en` | **`tb_csr_file`** | Rows `45` (`9b`), `46` (`9c`), `47` (`9d`) | **`7` mismatches** — first at Row `45`: `csr_rdata` and `mepc_out` log `0xbad0bad0` instead of `0x00000140` |
| **3** | `csr_alu`: swap `\|` and `& ~` between Set (`010`/`110`) and Clear (`011`/`111`) | **`tb_csr_alu`** | Rows `5`, `8`, `10`, `11`, `13` *(plus Row `7` if `& src` / `\| ~src`)* | **`5` mismatches** *(or `6` with `& src` / `\| ~src`)* — first at Row `5`: `csr_wdata` logs `0x00001800` instead of `0x00001888` |

---

### Detailed CSR Mutation Analysis

#### 1. `csr_file`: `misa` Implemented as a Writable Register Resetting to `0x40000100`
- **Failing vector:** **Row `22` (`4a. Write to misa ignored; reads 0x40000100`)** (`1` mismatch across 48 vectors).
- **Behavior:** Post-reset **Row `5` (`1f`)** and the pre-clock read on **Row `22`** still read `0x40000100` from reset. On Row `22`'s rising clock edge (`csr_we = 1`, `csr_wdata = 32'hFFFF_FFFF`), the mutated `misa` register latches `0xFFFFFFFF` and fails the post-clock check (`got 0xffffffff, expected 0x40000100`).
- **Why Row `43` (`8f`) still passes:** **Row `38` (`8a`)** asserts a mid-run reset (`rst_n = 0`), restoring the mutated `misa` register to `0x40000100` prior to Row `43`.

#### 2. `csr_file`: `csr_we` Evaluated Before `trap_en`
- **Failing vectors:** **Rows `45`–`47` (`9b`, `9c`, `9d`)** (`7` mismatches across 48 vectors).
- **Behavior:** Rows `0`–`44` pass (including **Row `38` / `8a`**, where `!rst_n` still overrides both `csr_we` and `trap_en`). When `trap_en` and `csr_we` assert together on Rows `45`–`47`, `csr_we` takes the `else if` branch first—committing `0xBAD0BAD0` to the addressed CSR and blocking `trap_en` from updating `mepc` and `mcause`:
  - **Row `45` (`9b`, `csr_addr = mepc`):** `csr_rdata` and `mepc_out` log `0xbad0bad0` instead of `0x00000140` (`2` mismatches; `mcause` also fails to latch `11`, staying `0`).
  - **Row `46` (`9c`, `csr_addr = mcause`):** `pre_csr_rdata` logs `0x00000000` instead of `0x0000000b` (cascaded from Row `45`), `csr_rdata` logs `0xbad0bad0` instead of `0x0000000b`, and `mepc_out` stays `0xbad0bad0` instead of `0x00000144` (`3` mismatches).
  - **Row `47` (`9d`, `csr_addr = mscratch`):** `csr_rdata` logs `0xbad0bad0` instead of `0x5555aaaa`, and `mepc_out` stays `0xbad0bad0` instead of `0x00000148` (`2` mismatches).
- **Why unit testing matters here:** In the single-cycle core, `ECALL` (`trap_en = 1`, `csr_we = 0`) and Zicsr instructions (`trap_en = 0`) are mutually exclusive, so full-core `.mem` programs do not drive `trap_en && csr_we` simultaneously; `tb_csr_file` directly guards this priority rule.

#### 3. `csr_alu`: Swap Set (`|`) and Clear (`& ~`) Operations
- **Full operator swap (`csr_rdata & ~src` on Set, `csr_rdata | src` on Clear):** Fails **5 rows** across 19 vectors—all on `csr_wdata`:
  - **Row `5` (`CSRRS`):** `0x00001800 & ~0x00000088` -> logs `0x00001800`, expected `0x00001888`.
  - **Row `8` (`CSRRSI`):** `0x00000015 & ~0x0000000A` -> logs `0x00000015`, expected `0x0000001f`.
  - **Row `10` (`CSRRC`):** `0x00001888 | 0x00001008` -> logs `0x00001888`, expected `0x00000880`.
  - **Row `11` (`CSRRC` asymmetric mask):** `0xF0F0AA55 | 0x00FF00FF` -> logs `0xf0ffaaff`, expected `0xf000aa00`.
  - **Row `13` (`CSRRCI`):** `0x0000001F | 0x00000013` -> logs `0x0000001f`, expected `0x0000000c`.
- **Passing Set/Clear vectors:** Suppressed-write rows (`6`, `9`, `12`, `14`) and disabled/non-CSR guard rows (`15`–`18`) have `expected_we = 0`, so `check_row` skips `csr_wdata` don't-cares. **Row `7` (`CSRRS` with `rs1 != x0` and `rs1_data = 0`)** passes under `& ~src` because `old & ~0` equals `old | 0` (`0x00001888`). *(Swapping `&` and `|` without moving `~`—giving `csr_rdata & src` on Set and `csr_rdata | ~src` on Clear—also zeroes `csr_wdata` on Row `7` for `6` total mismatches.)*

## 6. Batch Lockstep Regression Fault-Injection (`scripts/run_rv32ui.py`)

This section records full-suite fault-injection experiments across the unified 52-program batch regression (`scripts/run_rv32ui.py --include-custom`), combining both `tohost` self-checks from `riscv-tests` and 8-column instruction-by-instruction lockstep verification (`compare_retire.py`) against the Python golden model (`iss.py`).

### Regression Suite Configuration
- **Custom `.mem` programs (`11`):** `imemory_rv32i`, `test_loop_asm`, `x0_and_signed_blt`, `test_load_store`, `test_vector_top_rtl`, `test_alu`, `test_branch`, `test_jump`, `test_csr_ops`, `test_csr_trap`, `reset_first_instr` (executed without `+TOHOST`, halting on `retire_next_pc == 0x0000_0000`).
- **`riscv-tests/isa/rv32ui` programs (`41` runnable, `2` skipped):** `add`, `addi`, `and`, `andi`, `auipc`, `beq`, `bge`, `bgeu`, `blt`, `bltu`, `bne`, `fence`, `jal`, `jalr`, `lb`, `lbu`, `ld_st`, `lh`, `lhu`, `lui`, `lw`, `or`, `ori`, `sb`, `sh`, `simple`, `sll`, `slli`, `slt`, `slti`, `sltiu`, `sltu`, `sra`, `srai`, `srl`, `srli`, `st_ld`, `sub`, `sw`, `xor`, `xori` (halting on a retiring store to each ELF's `tohost` symbol; `fence_i` and `ma_data` skipped).
- **Hardware & simulation parameters:** `IMEM_ADDR_BITS = 12`, `DMEM_ADDR_BITS = 12` (4,096 words / 16 KB unified preload via `prog.mem`), `MAX_CYCLES = 5000`.

### Batch Fault-Injection Summary Table

| Mutant | RTL Mutation | Measured Suite Result | Failing Program(s) | Passing Program(s) | RTL Status & Lockstep Failure Mechanism |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **A** | `alu_rv32i.v`: remove `$signed(...)` from `SRA` (`result = a >>> b[4:0];`) | **`48 / 52` passed, `4` failed** | **`test_alu`**, **`lui`**, **`sra`**, **`srai`** | All other `10` custom programs and `38` `rv32ui` programs (`48` total) | `ISS = PASS` on all `52`; `sra` (`98` rows), `srai` (`96` rows), and `lui` (`95` rows) report `RTL = FAIL(test 3)` and `Compare = FAIL`; non-self-checking `test_alu` (`128` rows) reports `RTL = PASS` and is caught by `Compare = FAIL` on `rd_value` |
| **B** | `core_single_cycle.v`: PC mux ignores `trap_en` on `pc_next` (keeps `trap_en` connected to `csr_file_rv32i`) | **`1 / 52` passed, `51` failed** | **`10` custom programs + all `41` `rv32ui` programs** (`51` total) | **`test_vector_top_rtl`** (`401` rows) | `ISS = PASS` on all `52`; `50` failing tests hit `RTL = TIMEOUT` (`5000` rows) and `sb` halts early with `RTL = UNKNOWN` (`3369` rows); all `51` fail `Compare = FAIL` on `next_pc` at their first retiring `ecall` (`pc + 4` instead of `mtvec`) |

---

### Detailed Batch Mutation Analysis

#### Mutant A: Remove `$signed` from the ALU's `SRA` (`alu_rv32i.v`)
- **Injected Bug:** Changing `result = $signed(a) >>> b[4:0];` to `result = a >>> b[4:0];` causes Verilog's `>>>` operator on unsigned `[31:0] a` to zero-fill upper bits like logical right shift (`>>`) whenever `a[31] == 1` and `b[4:0] != 0`. Both R-type `sra` and I-type `srai` share this ALU operation.
- **Measured Failures (`4 / 52`):**
  - **`sra` (`TOHOST = 0x780`) & `srai` (`TOHOST = 0x480`):** Both abort early at **Test 3** (`RTL = FAIL(test 3)`, retiring `98` and `96` instructions versus full runs of `549` and `293` on `srl`/`srli`) as soon as the first negative dividend is shifted right by a non-zero amount. Both also fail `Compare = FAIL` on `rd_value` at that retiring shift instruction.
  - **`lui` (`TOHOST = 0x240`):** Reports `RTL = FAIL(test 3)` (`95` retired instructions) and `Compare = FAIL`. Test 3 of `lui.S` loads a negative upper immediate (`lui x1, 0xfffff` -> `0xFFFFF000`) and executes `srai x1, x1, 1` so the expected result (`0xFFFFF800`, `-2048`) fits in a 12-bit signed comparison immediate; without `$signed`, `srai` produces `0x7FFFF800` and branches to `fail`.
  - **`test_alu` (`TOHOST = -`):** Retires all `128` straight-line instructions and reports `RTL = PASS` (since `test_alu` has no self-checking branches before its final `ecall`), while `compare_retire.py` flags `Compare = FAIL` at Row 61 (`PC = 0x0000_00F0`, `0x80000000 >>> 1` producing `rd_value = 0x4000_0000` instead of `0xC000_0000`). This demonstrates why lockstep comparison is required alongside `RTL` exit status for straight-line directed tests.

#### Mutant B: PC Mux Ignores `trap_en` (`core_single_cycle.v`)
- **Injected Bug:** Masking `trap_en` out of the `pc_next` selection logic while keeping `trap_en` wired to `u_csr_file` leaves CSR trap state (`mepc`, `mcause`) intact, isolating the fault strictly to next-PC redirection on `ecall`.
- **Why `rv32ui` Startup and Test Bodies Still Execute:** In `riscv_test.h`, `reset_vector` enters the test body via `mret` (`0x180 -> 0x184`), which uses the `mret -> csr_mepc` mux leg rather than `trap_en` (the RV64-only `ecall` in `reset_vector` is skipped by `bltz` on RV32). Every `rv32ui` program therefore executes normally until its final `RVTEST_PASS` `ecall`.
- **Measured Failures (`51 / 52`) and the Sole Passing Program (`1 / 52`):**
  - **`test_vector_top_rtl` (`PASS / PASS / 401 / PASS`):** Passes completely because `main` returns to `0x0000_0000` via `jalr zero, ra, 0` (using `pc_sel` and `jump_target`) without executing `ecall`.
  - **`50` Timeout Failures (`10` custom + `40` `rv32ui`):** On the first retiring `ecall`, `pc_next` advances to `pc + 4` instead of `mtvec` (`0x0000_0004` in `rv32ui`, `0x0000_0000` in the `9` halt-on-`ecall` custom programs, or the handler address in `test_csr_trap`). Bypassing `trap_vector` skips `write_tohost` (or the `next_pc == 0` halt), so execution steps through trailing `unimp`/`nop`/zero-filled NOP words until hitting `MAX_CYCLES = 5000` (`RTL = TIMEOUT`, `Compare = FAIL` on `next_pc` at the `ecall` row).
  - **`sb` Early Non-`tohost` Halt (`TOHOST = 0x600`, `RTL = UNKNOWN`, `Retire = 3369`, `Compare = FAIL`):** Unlike the other `40` `rv32ui` programs whose post-`ecall` memory contains only harmless NOP/data patterns, falling through `ecall` in `sb` marches across `.tohost` (`0x600`) into `.data` (`tdat`), where preloaded `0xEF` test bytes (`0xEFEFEFEF`) decode as a backward `jal` (`opcode = 0x6F`). After wrapping through high out-of-range zero-NOP addresses, execution reaches `retire_next_pc == 0x0000_0000` at retired instruction `3369` without writing `tohost`. Because `TOHOST` was specified, `run_rv32ui.py` refuses to treat a non-`tohost` halt message (`"Single-cycle core finished"`) as `PASS`, marking `RTL = UNKNOWN` while `compare_retire.py` independently catches `Compare = FAIL` at the `ecall` row.

### Raw Batch Regression Output Tables

#### Mutant A: Remove `$signed` from ALU `SRA` (`48/52` Passed, `4` Failed)
```text
Test                 TOHOST  ISS   RTL           Retire  Compare
-------------------  ------  ----  ------------  ------  -------
imemory_rv32i             -  PASS  PASS              45  PASS   
test_loop_asm             -  PASS  PASS              46  PASS   
x0_and_signed_blt         -  PASS  PASS               5  PASS   
test_load_store           -  PASS  PASS              43  PASS   
test_vector_top_rtl       -  PASS  PASS             401  PASS   
test_alu                  -  PASS  PASS             128  FAIL   
test_branch               -  PASS  PASS              51  PASS   
test_jump                 -  PASS  PASS              13  PASS   
test_csr_ops              -  PASS  PASS              64  PASS   
test_csr_trap             -  PASS  PASS              13  PASS   
reset_first_instr         -  PASS  PASS               2  PASS   
add                   0x6c0  PASS  PASS             508  PASS   
addi                  0x480  PASS  PASS             285  PASS   
and                   0x680  PASS  PASS             528  PASS   
andi                  0x3c0  PASS  PASS             241  PASS   
auipc                 0x240  PASS  PASS             101  PASS   
beq                   0x4c0  PASS  PASS             334  PASS   
bge                   0x500  PASS  PASS             352  PASS   
bgeu                  0x540  PASS  PASS             377  PASS   
blt                   0x4c0  PASS  PASS             334  PASS   
bltu                  0x4c0  PASS  PASS             359  PASS   
bne                   0x4c0  PASS  PASS             334  PASS   
fence                 0x2c0  PASS  PASS             142  PASS   
jal                   0x240  PASS  PASS              98  PASS   
jalr                  0x2c0  PASS  PASS             158  PASS   
lb                    0x400  PASS  PASS             272  PASS   
lbu                   0x400  PASS  PASS             272  PASS   
ld_st                0x1040  PASS  PASS            1007  PASS   
lh                    0x440  PASS  PASS             288  PASS   
lhu                   0x440  PASS  PASS             297  PASS   
lui                   0x240  PASS  FAIL(test 3)      95  FAIL   
lw                    0x480  PASS  PASS             302  PASS   
or                    0x6c0  PASS  PASS             531  PASS   
ori                   0x3c0  PASS  PASS             248  PASS   
sb                    0x600  PASS  PASS             461  PASS   
sh                    0x680  PASS  PASS             514  PASS   
simple                0x1c0  PASS  PASS              84  PASS   
sll                   0x740  PASS  PASS             536  PASS   
slli                  0x480  PASS  PASS             284  PASS   
slt                   0x6c0  PASS  PASS             502  PASS   
slti                  0x440  PASS  PASS             280  PASS   
sltiu                 0x440  PASS  PASS             280  PASS   
sltu                  0x6c0  PASS  PASS             502  PASS   
sra                   0x780  PASS  FAIL(test 3)      98  FAIL   
srai                  0x480  PASS  FAIL(test 3)      96  FAIL   
srl                   0x780  PASS  PASS             549  PASS   
srli                  0x480  PASS  PASS             293  PASS   
st_ld                 0x8c0  PASS  PASS             527  PASS   
sub                   0x6c0  PASS  PASS             500  PASS   
sw                    0x6c0  PASS  PASS             522  PASS   
xor                   0x6c0  PASS  PASS             530  PASS   
xori                  0x3c0  PASS  PASS             250  PASS   
-------------------  ------  ----  ------------  ------  -------
Skipped (2): fence_i, ma_data
Result: 48/52 passed, 4 failed.
```

#### Mutant B: PC Mux Ignores `trap_en` (`1/52` Passed, `51` Failed)
```text
Test                 TOHOST  ISS   RTL      Retire  Compare
-------------------  ------  ----  -------  ------  -------
imemory_rv32i             -  PASS  TIMEOUT    5000  FAIL   
test_loop_asm             -  PASS  TIMEOUT    5000  FAIL   
x0_and_signed_blt         -  PASS  TIMEOUT    5000  FAIL   
test_load_store           -  PASS  TIMEOUT    5000  FAIL   
test_vector_top_rtl       -  PASS  PASS        401  PASS   
test_alu                  -  PASS  TIMEOUT    5000  FAIL   
test_branch               -  PASS  TIMEOUT    5000  FAIL   
test_jump                 -  PASS  TIMEOUT    5000  FAIL   
test_csr_ops              -  PASS  TIMEOUT    5000  FAIL   
test_csr_trap             -  PASS  TIMEOUT    5000  FAIL   
reset_first_instr         -  PASS  TIMEOUT    5000  FAIL   
add                   0x6c0  PASS  TIMEOUT    5000  FAIL   
addi                  0x480  PASS  TIMEOUT    5000  FAIL   
and                   0x680  PASS  TIMEOUT    5000  FAIL   
andi                  0x3c0  PASS  TIMEOUT    5000  FAIL   
auipc                 0x240  PASS  TIMEOUT    5000  FAIL   
beq                   0x4c0  PASS  TIMEOUT    5000  FAIL   
bge                   0x500  PASS  TIMEOUT    5000  FAIL   
bgeu                  0x540  PASS  TIMEOUT    5000  FAIL   
blt                   0x4c0  PASS  TIMEOUT    5000  FAIL   
bltu                  0x4c0  PASS  TIMEOUT    5000  FAIL   
bne                   0x4c0  PASS  TIMEOUT    5000  FAIL   
fence                 0x2c0  PASS  TIMEOUT    5000  FAIL   
jal                   0x240  PASS  TIMEOUT    5000  FAIL   
jalr                  0x2c0  PASS  TIMEOUT    5000  FAIL   
lb                    0x400  PASS  TIMEOUT    5000  FAIL   
lbu                   0x400  PASS  TIMEOUT    5000  FAIL   
ld_st                0x1040  PASS  TIMEOUT    5000  FAIL   
lh                    0x440  PASS  TIMEOUT    5000  FAIL   
lhu                   0x440  PASS  TIMEOUT    5000  FAIL   
lui                   0x240  PASS  TIMEOUT    5000  FAIL   
lw                    0x480  PASS  TIMEOUT    5000  FAIL   
or                    0x6c0  PASS  TIMEOUT    5000  FAIL   
ori                   0x3c0  PASS  TIMEOUT    5000  FAIL   
sb                    0x600  PASS  UNKNOWN    3369  FAIL   
sh                    0x680  PASS  TIMEOUT    5000  FAIL   
simple                0x1c0  PASS  TIMEOUT    5000  FAIL   
sll                   0x740  PASS  TIMEOUT    5000  FAIL   
slli                  0x480  PASS  TIMEOUT    5000  FAIL   
slt                   0x6c0  PASS  TIMEOUT    5000  FAIL   
slti                  0x440  PASS  TIMEOUT    5000  FAIL   
sltiu                 0x440  PASS  TIMEOUT    5000  FAIL   
sltu                  0x6c0  PASS  TIMEOUT    5000  FAIL   
sra                   0x780  PASS  TIMEOUT    5000  FAIL   
srai                  0x480  PASS  TIMEOUT    5000  FAIL   
srl                   0x780  PASS  TIMEOUT    5000  FAIL   
srli                  0x480  PASS  TIMEOUT    5000  FAIL   
st_ld                 0x8c0  PASS  TIMEOUT    5000  FAIL   
sub                   0x6c0  PASS  TIMEOUT    5000  FAIL   
sw                    0x6c0  PASS  TIMEOUT    5000  FAIL   
xor                   0x6c0  PASS  TIMEOUT    5000  FAIL   
xori                  0x3c0  PASS  TIMEOUT    5000  FAIL   
-------------------  ------  ----  -------  ------  -------
Skipped (2): fence_i, ma_data
Result: 1/52 passed, 51 failed.
```