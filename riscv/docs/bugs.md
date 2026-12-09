# Bug Journal

One entry per bug: symptom, root cause, how it was found, how to prevent it.
Bugs made by the author, by the reviewer (Claude), or in the original code all count. The point is the prevention habit.

| # | Week | Area | Short name |
|---|------|------|------------|
| 1 | 1 | Encoding | `sw` operand roles swapped |
| 2 | 1 | Encoding | `sw` rs2 field shifted (01010 instead of 00101) |
| 3 | 1 | Decoding | B-type offset: forgot the implicit zero bit |
| 4 | 1 | Review | Wrong claim that `test_vector.asm` has a bug |
| 5 | 1 | Trace | x6 copied wrongly on a branch row |
| 6 | 1 | Test | Wrong comment on the infinite-loop test |
| 7 | 2 | Prediction | ADD result written with 33 bits |

---

## Week 1

### 1. `sw` operand roles swapped
- **Symptom:** Encoding `sw x5, 12(x2)` gave `0x0022A623`, which decodes to `sw x2, 12(x5)`.
- **Root cause:** In `sw rs2, imm(rs1)` the data register comes first and the base register is in parentheses. rs1 and rs2 were put the other way round.
- **How found:** Review. Decoding the answer back showed rs1 = x5 and rs2 = x2.
- **Prevention:** Always decode your own encoding back to assembly. For S-type, remember: data = rs2, base = rs1. Cross-check against a real word (`00A12623` in `test_vector_top.mem` is `sw a0, 12(sp)`).

### 2. `sw` rs2 field shifted
- **Symptom:** The second attempt gave `0x00A12623`. The roles were right, but the rs2 field was `01010` (x10) instead of `00101` (x5).
- **Root cause:** The bit pattern was shifted left by one place, and the word was likely copied from the `.mem` file instead of being encoded from scratch.
- **How found:** Review. Splitting the hex into fields showed rs2 = x10.
- **Prevention:** Write each register number in binary separately (x5 = `00101`) and count the five bits. Decode the final hex field by field before sending it. Final correct value: `0x00512623`.

### 3. B-type offset: forgot the implicit zero bit
- **Symptom:** Decoding `0x0072C463` gave an offset of 4. The correct offset is 8.
- **Root cause:** The stored field `imm[4:1]` starts at bit 1. Bit 0 of a branch offset is always 0 and is not stored, so the value must be rebuilt as `{imm[12], imm[11], imm[10:5], imm[4:1], 1'b0}`.
- **How found:** Review. The target (12 + 4 = 16) did not match the label in the assembly (20).
- **Prevention:** After building any B or J immediate, ask "did I append the zero bit?" and check that the target is the address of a sensible instruction. The same rule is in `imm_select_rv32i` (`1'b0`) and in `imm_b` and `imm_j` in Python.

### 4. Wrong claim that `test_vector.asm` has a bug (reviewer's error)
- **Symptom:** The review said the program computes 66 instead of 55 because the NOP falls into `body`.
- **Root cause:** The claim was made without tracing the program. With x5 = 1 and x7 = 11 the first `blt` is always taken, so the NOP at address 16 never runs.
- **How found:** Hand trace of all 45 instructions, confirmed by Venus and later by the ISS (x6 = 55).
- **Prevention:** Do not trust any claim about program behaviour, including the reviewer's, until it has been traced or simulated. The NOP is only dead code. It would become a real latent bug if the loop were entered with x5 >= x7.

### 5. x6 copied wrongly on a branch row
- **Symptom:** The PC trace table showed x6 = 1 on the `blt` row where x6 was 3.
- **Root cause:** Copy slip. A branch writes no register, so x6 keeps its previous value.
- **How found:** Review of the trace table.
- **Prevention:** On a non-writing instruction, copy the whole previous row's registers. The ISS retire log (`rd = 0, rd_value = 0` for non-writing instructions) makes this explicit.

### 6. Wrong comment on the infinite-loop test
- **Symptom:** The comment said `blt x5, x6, 0`, but the word `0x0002C063` is `blt x5, x0, 0`.
- **Root cause:** The comment was written from intent, not decoded from the hex word.
- **How found:** Review.
- **Prevention:** Decode the word again before writing the comment. A wrong comment is worse than none.

---

## Week 2

### 7. ADD result written with 33 bits
- **Symptom:** The prediction for `0xFFFFFFFF + 0x1F` was `0x10000001E`.
- **Root cause:** The carry out was kept. A 32-bit register holds only the low 32 bits, so the correct result is `0x0000001E`.
- **How found:** Review of the Session 1 prediction table.
- **Prevention:** Mask every result with `& 0xFFFFFFFF` in the ISS, and in Verilog keep result wires 32 bits wide so the carry is dropped. Add overflow and wrap-around cases to every ALU test table.

## Week 3
### 8. Memory misdiagnosed
- **Prediction**: the memory word at 0xFFFFFFEC was predicted as 52 and is 53.
- **Root cause**: a guess, and it contradicted your own x5 = 53.
- **Prevention**: derive each predicted value from one stated rule, here 71 × 32 + rem = 2325.

### 9. Test: error labels truncated to their last 32 characters.
- **Root cause**: a [255:0] task argument holds only 32 characters.
- Found by reading the failure output.
- **Prevention**: size string arguments for the longest label, and check that a failure message reads correctly before trusting a testbench.
