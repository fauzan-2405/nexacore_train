# Testbench Validation & Fault-Injection Report (`docs/tb_validation.md`)

This document records fault-injection (mutation testing) experiments conducted against `tb_reg_file.v` and `reg_file_rv32i.v`. By selectively disabling individual architectural guards in the RTL, we verify that our self-checking testbench actively catches hardware bugs—and understand how redundant ("belt-and-suspenders") protections interact in simulation versus synthesis.

---

## 1. Baseline `reg_file_rv32i.v` Protections

The baseline register file employs three distinct mechanisms to enforce RISC-V architectural invariants and clean simulation startup:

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
   ```verilog
   `ifndef SYNTHESIS
       integer idx;
       initial begin
           for (idx = 0; idx < 32; idx = idx + 1) begin
               regs[idx] = 32'b0;
           end
       end
   `endif
   ```

---

## 2. Experiment Matrix & Observed Results

### Summary Table

| Run | RTL Modification Applied | Observed Simulation Output | Root-Cause Analysis |
| :--- | :--- | :--- | :--- |
| **Run 1** | Removed `(rd_addr != 5'd0)` write guard:<br>`if (we) regs[rd_addr] <= rd_data;` | **0 errors** (Pass) | `regs[0]` was physically overwritten with `32'hDEADBEEF`, **but** the read-port muxes `(rsX_addr == 5'd0) ? 32'b0 : ...` masked `regs[0]` and still returned `0`. |
| **Run 2** | Removed read-port zero muxes:<br>`assign rs1_data = regs[rs1_addr];`<br>`assign rs2_data = regs[rs2_addr];` | **0 errors** (Pass) | The `initial` block pre-filled `regs[0] = 32'b0` at `t=0`, and the write guard `(rd_addr != 5'd0)` prevented `regs[0]` from ever changing away from `0`. |
| **Run 3a** *(Reported)* / **Run 1 + Run 2 combined** | Both `x0` guards removed simultaneously (`if (we)` + direct `regs[rsX_addr]` reads), with `initial` intact | **2 errors:**<br>• `x0 post-clock write attempt rs1: got=deadbeef exp=00000000`<br>• `x0 post-clock write attempt rs2: got=deadbeef exp=00000000` | `t=0` and pre-clock checks passed because `initial` set `regs[0] = 0`, so the bug only became visible after `posedge clk` wrote `32'hDEADBEEF` into `regs[0]`. |
| **Run 3b** *(Reported)* / **Only `ifndef SYNTHESIS` commented out** | Commented out `ifndef SYNTHESIS ... endif` (`regs[0:31]` left uninitialized as `32'hxxxxxxxx`), while keeping `x0` guards intact | **2 errors:**<br>• `x1 old value before posedge: got=xxxxxxxx exp=00000000`<br>• `x2 old value before posedge: got=xxxxxxxx exp=00000000` | Read-port muxes kept `x0 == 0` even without `initial`, so all `x0` tests passed! However, `x1` and `x2` started at `X` (`32'hxxxxxxxx`) instead of `0` prior to their first `posedge clk` write. |
| **All 3 Removed** *(Full Triple Fault)* | Removed write guard + removed read muxes + commented out `ifndef SYNTHESIS` | **7 errors total:**<br>• `t=0 x0` (`rs1`/`rs2` = `xxxxxxxx`)<br>• `x0 pre-clock` (`xxxxxxxx`)<br>• `x0 post-clock` (`rs1`/`rs2` = `deadbeef`)<br>• `x1`/`x2` old value before posedge (`xxxxxxxx`) | With all three mechanisms disabled, `x0` starts as `X` at `t=0`, accepts `DEADBEEF` at the clock edge, and `x1`/`x2` also start at `X`. |

> **Note on Run 3a vs. Run 3b Log Labels:**
> Look closely at the two error sets you recorded for **3a** and **3b**:
> * Getting **only** `x1` and `x2` `got=xxxxxxxx` (with zero `x0` errors!) happens when **only `ifndef SYNTHESIS` is commented out** while at least the read-port `x0` mux remains active.
> * Getting **only** `x0 post-clock got=deadbeef` (with zero `xxxxxxxx` errors!) happens when **Run 1 + Run 2 are combined** while `ifndef SYNTHESIS` is still active (`regs` initialized to `0`).
> * If all three changes are active at the exact same time, both sets of errors trigger together (plus `t=0 x0: got=xxxxxxxx`, totaling 7 errors).

---

## 3. Architectural & Hardware Takeaways

1. **Why Keep Both the Write Guard AND Read Mux ("Belt-and-Suspenders")?**
   * **Run 1** and **Run 2** prove that each `x0` protection independently masks the removal of the other during simulation when `initial` is present.
   * However, in **real silicon / ASIC synthesis** (where `initial` is ignored and `SYNTHESIS` is defined):
     * **Without the Read Mux (Run 2 alone in hardware):** `regs[0]` powers up to random `0`/`1` bits (or `X` in gate-level sim) and **stays stuck at that random garbage value forever** because the write guard blocks writes to `regs[0]`!
     * **Without the Write Guard (Run 1 alone in hardware):** Every instruction with `rd = x0` (such as `nop` = `addi x0, x0, 0`, `slt` discarded results, or `jalr x0, ra, 0`) needlessly toggles 32 bit-cells or flip-flops on `regs[0]`, wasting dynamic power.
   * Keeping **both** guarantees `x0 == 0` from power-on (`t=0`) in every ASIC/FPGA technology while preventing wasted switching activity on `x0` writes.

2. **What Commenting Out `ifndef SYNTHESIS` Teaches Us About Real Boot Code:**
   * Notice that when `initial` is disabled, `tb_reg_file` flags `x1 old value before posedge: got=xxxxxxxx`.
   * In physical hardware without a register-file reset pin, general-purpose registers `x1`–`x31` genuinely power up to unknown values! Software must **write** a register (e.g., `lui sp, ...`) before **reading** it.
   * Our testbench check (`x1 == 0` before its first write) and bare-metal `test_vector_top.mem` (`addi sp, sp, -32` at PC `0x00` without prior `sp` init) specifically test agreement with `ISS.__init__`, which initializes `regs[1..31] = 0` for deterministic lockstep simulation.