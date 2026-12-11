// -----------------------------------------------------------------------------
// Module: ctrl_unit_rv32i
// Description: Purely combinational RV32I instruction decoder / control unit.
//   Stateless so it can be shared unchanged between the single-cycle core and
//   the ID stage of the 5-stage pipeline.
//
// Notes:
//   - Default assignments at the top of `always @*` force the safe NOP row
//     ("Anything else") on every unknown opcode (including 32'h0000_0000,
//     SYSTEM/ECALL, and FENCE until Week 6) and prevent latch inference.
//   - Only I-type ALU (`OPC_OP_IMM`) inspects `funct3 == 3'b101` before passing
//     `instr30` to `alu_op[3]`, ensuring immediates with bit 30 set (such as
//     `addi x1, x0, 1024`) stay ADD rather than turning into SUB.
//   - R-type (`OPC_OP`) inspects only `instr30` (ignoring `instr[31]` and
//     `instr[29:25]`), so unimplemented extensions like M-extension `MUL`
//     (`funct7 = 7'h01`) decode as ADD in RTL while raising
//     `NotImplementedError` in the Python ISS.
// -----------------------------------------------------------------------------

module ctrl_unit_rv32i (
    input  wire [6:0] opcode,
    input  wire [2:0] funct3,
    input  wire       instr30,
    output reg  [2:0] imm_sel,
    output reg  [1:0] alu_a_sel,
    output reg        alu_b_sel,
    output reg  [3:0] alu_op,
    output reg  [1:0] wb_sel,
    output reg        reg_write,
    output reg        mem_write,
    output reg        branch_en,
    output reg        jump
);

    // RV32I base opcodes (instr[6:0])
    localparam [6:0] OPC_OP     = 7'b0110011; // R-type ALU
    localparam [6:0] OPC_OP_IMM = 7'b0010011; // I-type ALU
    localparam [6:0] OPC_LOAD   = 7'b0000011; // LB, LH, LW, LBU, LHU
    localparam [6:0] OPC_STORE  = 7'b0100011; // SB, SH, SW
    localparam [6:0] OPC_BRANCH = 7'b1100011; // BEQ, BNE, BLT, BGE, BLTU, BGEU
    localparam [6:0] OPC_JAL    = 7'b1101111; // JAL
    localparam [6:0] OPC_JALR   = 7'b1100111; // JALR
    localparam [6:0] OPC_LUI    = 7'b0110111; // LUI
    localparam [6:0] OPC_AUIPC  = 7'b0010111; // AUIPC

    // Immediate format selector codes
    localparam [2:0] IMM_I = 3'b000;
    localparam [2:0] IMM_S = 3'b001;
    localparam [2:0] IMM_B = 3'b010;
    localparam [2:0] IMM_U = 3'b011;
    localparam [2:0] IMM_J = 3'b100;

    // ALU operand A mux selector codes
    localparam [1:0] ALU_A_RS1  = 2'b00;
    localparam [1:0] ALU_A_PC   = 2'b01;
    localparam [1:0] ALU_A_ZERO = 2'b10;

    // ALU operand B mux selector codes
    localparam       ALU_B_RS2 = 1'b0;
    localparam       ALU_B_IMM = 1'b1;

    // Default ALU operation (ADD) for address/target calculations
    localparam [3:0] ALU_OP_ADD = 4'b0000;

    // Writeback mux selector codes (2'b11 reserved for CSR in Week 6)
    localparam [1:0] WB_ALU  = 2'b00;
    localparam [1:0] WB_LOAD = 2'b01;
    localparam [1:0] WB_PC4  = 2'b10;

    always @* begin
        // Default ("Anything else" -> safe NOP)
        imm_sel   = IMM_I;
        alu_a_sel = ALU_A_RS1;
        alu_b_sel = ALU_B_RS2;
        alu_op    = ALU_OP_ADD;
        wb_sel    = WB_ALU;
        reg_write = 1'b0;
        mem_write = 1'b0;
        branch_en = 1'b0;
        jump      = 1'b0;

        case (opcode)
            OPC_OP: begin
                alu_op    = {instr30, funct3};
                reg_write = 1'b1;
            end

            OPC_OP_IMM: begin
                alu_b_sel = ALU_B_IMM;
                if (funct3 == 3'b101) begin
                    alu_op = {instr30, funct3}; // SRLI (0101) vs SRAI (1101)
                end 
                else begin
                    alu_op = {1'b0, funct3};    // Force bit 3 = 0 for ADDI..ANDI
                end
//                alu_op = {instr30, funct3}; // Deliberate bug
                reg_write = 1'b1;
            end

            OPC_LOAD: begin
                alu_b_sel = ALU_B_IMM;
                wb_sel    = WB_LOAD;
                reg_write = 1'b1;
            end

            OPC_STORE: begin
                imm_sel   = IMM_S;
                alu_b_sel = ALU_B_IMM;
                mem_write = 1'b1;
            end

            OPC_BRANCH: begin
                imm_sel   = IMM_B;
                alu_a_sel = ALU_A_PC;
                alu_b_sel = ALU_B_IMM;
                branch_en = 1'b1;
            end

            OPC_JAL: begin
                imm_sel   = IMM_J;
                alu_a_sel = ALU_A_PC;
                alu_b_sel = ALU_B_IMM;
                wb_sel    = WB_PC4;
                reg_write = 1'b1;
                jump      = 1'b1;
            end

            OPC_JALR: begin
                alu_b_sel = ALU_B_IMM;
                wb_sel    = WB_PC4;
                reg_write = 1'b1;
                jump      = 1'b1;
            end

            OPC_LUI: begin
                imm_sel   = IMM_U;
                alu_a_sel = ALU_A_ZERO; // Real
                //alu_a_sel = 01; // Deliberate bug
                alu_b_sel = ALU_B_IMM;
                reg_write = 1'b1;
            end

            OPC_AUIPC: begin
                imm_sel   = IMM_U;
                alu_a_sel = ALU_A_PC;
                alu_b_sel = ALU_B_IMM;
                reg_write = 1'b1;
            end

            default: begin
                // Keep default NOP assignments above
            end
        endcase
    end

endmodule