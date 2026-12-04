// -----------------------------------------------------------------------------
// Module: imm_gen_rv32i
// Description: Purely combinational RV32I immediate generator.
//
// Interface Reasoning (Full 32-bit `instr` Input):
//   Although bits [6:0] always carry the opcode and are not part of any RV32I
//   immediate, `instr` is declared as a full [31:0] port rather than [31:7]:
//   1. Bit indices inside this module match the RISC-V specification 1-to-1
//      without risk of accidental [24:0] index shifting.
//   2. Top-level datapath and testbench instantiations wire `.instr(instr)`
//      cleanly without repetitive `[31:7]` bit-slicing clutter.
//   3. Synthesis tools automatically trim unconnected input bits [6:0] with
//      zero gate or wire overhead, while `_unused_ok` keeps strict linters
//      (such as `verilator --Wall`) completely warning-free.
//
// Pipeline Placement:
//   Lives in `rtl/common/` because it is stateless combinational logic; it sits
//   in the ID stage and feeds the ID/EX pipeline register unchanged.
// -----------------------------------------------------------------------------

module imm_gen_rv32i (
    input  wire [31:0] instr,
    input  wire [2:0]  imm_sel,
    output reg  [31:0] imm
);

    localparam [2:0] IMM_I = 3'b000,
                     IMM_S = 3'b001,
                     IMM_B = 3'b010,
                     IMM_U = 3'b011,
                     IMM_J = 3'b100;

    // Tie off unused opcode bits [6:0] to silence linter UNUSED warnings
    wire _unused_ok = &{1'b0, instr[6:0], 1'b0};

    always @* begin
        case (imm_sel)
            // 20 + 12 = 32 bits
            IMM_I:   imm = {{20{instr[31]}}, instr[31:20]};

            // 20 + 7 + 5 = 32 bits
            IMM_S:   imm = {{20{instr[31]}}, instr[31:25], instr[11:7]};

            // 19 + 1 + 1 + 6 + 4 + 1 = 32 bits
            IMM_B:   imm = {{19{instr[31]}}, instr[31], instr[7], instr[30:25], instr[11:8], 1'b0};

            // 20 + 12 = 32 bits
            IMM_U:   imm = {instr[31:12], 12'b0};

            // 11 + 1 + 8 + 1 + 10 + 1 = 32 bits
            IMM_J:   imm = {{11{instr[31]}}, instr[31], instr[19:12], instr[20], instr[30:21], 1'b0};

            // Unused codes (101, 110, 111) output 0 and prevent latch inference
            default: imm = 32'b0;
        endcase
    end

endmodule