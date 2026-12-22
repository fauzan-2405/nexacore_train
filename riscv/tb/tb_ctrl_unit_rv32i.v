`timescale 1ns / 1ps

module tb_ctrl_unit_rv32i;

    reg  [6:0]  opcode;
    reg  [2:0]  funct3;
    reg         instr30;
    reg  [11:0] funct12;

    wire [2:0]  imm_sel;
    wire [1:0]  alu_a_sel;
    wire        alu_b_sel;
    wire [3:0]  alu_op;
    wire [1:0]  wb_sel;
    wire        reg_write;
    wire        mem_write;
    wire        branch_en;
    wire        jump;
    wire        csr_en;
    wire        trap_en;
    wire        mret;

    integer cases_checked;
    integer errors;

    ctrl_unit_rv32i dut (
        .opcode    (opcode),
        .funct3    (funct3),
        .instr30   (instr30),
        .funct12   (funct12),
        .imm_sel   (imm_sel),
        .alu_a_sel (alu_a_sel),
        .alu_b_sel (alu_b_sel),
        .alu_op    (alu_op),
        .wb_sel    (wb_sel),
        .reg_write (reg_write),
        .mem_write (mem_write),
        .branch_en (branch_en),
        .jump      (jump),
        .csr_en    (csr_en),
        .trap_en   (trap_en),
        .mret      (mret)
    );

    task check(
        input [8*64-1:0] name,
        input [6:0]      in_opcode,
        input [2:0]      in_funct3,
        input            in_instr30,
        input [11:0]     in_funct12,
        input [2:0]      exp_imm_sel,
        input [1:0]      exp_alu_a_sel,
        input            exp_alu_b_sel,
        input [3:0]      exp_alu_op,
        input [1:0]      exp_wb_sel,
        input            exp_reg_write,
        input            exp_mem_write,
        input            exp_branch_en,
        input            exp_jump,
        input            exp_csr_en,
        input            exp_trap_en,
        input            exp_mret
    );
        begin
            opcode  = in_opcode;
            funct3  = in_funct3;
            instr30 = in_instr30;
            funct12 = in_funct12;
            #1;

            cases_checked = cases_checked + 1;

            if (imm_sel !== exp_imm_sel) begin
                $error("%0s: imm_sel mismatch: got=%b exp=%b", name, imm_sel, exp_imm_sel);
                errors = errors + 1;
            end
            if (alu_a_sel !== exp_alu_a_sel) begin
                $error("%0s: alu_a_sel mismatch: got=%b exp=%b", name, alu_a_sel, exp_alu_a_sel);
                errors = errors + 1;
            end
            if (alu_b_sel !== exp_alu_b_sel) begin
                $error("%0s: alu_b_sel mismatch: got=%b exp=%b", name, alu_b_sel, exp_alu_b_sel);
                errors = errors + 1;
            end
            if (alu_op !== exp_alu_op) begin
                $error("%0s: alu_op mismatch: got=%b exp=%b", name, alu_op, exp_alu_op);
                errors = errors + 1;
            end
            if (wb_sel !== exp_wb_sel) begin
                $error("%0s: wb_sel mismatch: got=%b exp=%b", name, wb_sel, exp_wb_sel);
                errors = errors + 1;
            end
            if (reg_write !== exp_reg_write) begin
                $error("%0s: reg_write mismatch: got=%b exp=%b", name, reg_write, exp_reg_write);
                errors = errors + 1;
            end
            if (mem_write !== exp_mem_write) begin
                $error("%0s: mem_write mismatch: got=%b exp=%b", name, mem_write, exp_mem_write);
                errors = errors + 1;
            end
            if (branch_en !== exp_branch_en) begin
                $error("%0s: branch_en mismatch: got=%b exp=%b", name, branch_en, exp_branch_en);
                errors = errors + 1;
            end
            if (jump !== exp_jump) begin
                $error("%0s: jump mismatch: got=%b exp=%b", name, jump, exp_jump);
                errors = errors + 1;
            end
            if (csr_en !== exp_csr_en) begin
                $error("%0s: csr_en mismatch: got=%b exp=%b", name, csr_en, exp_csr_en);
                errors = errors + 1;
            end
            if (trap_en !== exp_trap_en) begin
                $error("%0s: trap_en mismatch: got=%b exp=%b", name, trap_en, exp_trap_en);
                errors = errors + 1;
            end
            if (mret !== exp_mret) begin
                $error("%0s: mret mismatch: got=%b exp=%b", name, mret, exp_mret);
                errors = errors + 1;
            end
        end
    endtask

    initial begin
        cases_checked = 0;
        errors        = 0;

        // ---------------------------------------------------------------------
        // 1. R-type (opcode = 0110011): all 10 operations
        //      name                 opcode      f3      i30   f12      imm     alu_a  alu_b alu_op   wb     reg_w mem_w br_en jump  csr   trap  mret
        // ---------------------------------------------------------------------
        check("R-type ADD",          7'b0110011, 3'b000, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type SUB",          7'b0110011, 3'b000, 1'b1, 12'h400, 3'b000, 2'b00, 1'b0, 4'b1000, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type SLL",          7'b0110011, 3'b001, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0001, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type SLT",          7'b0110011, 3'b010, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0010, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type SLTU",         7'b0110011, 3'b011, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0011, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type XOR",          7'b0110011, 3'b100, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0100, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type SRL",          7'b0110011, 3'b101, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0101, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type SRA",          7'b0110011, 3'b101, 1'b1, 12'h400, 3'b000, 2'b00, 1'b0, 4'b1101, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type OR",           7'b0110011, 3'b110, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0110, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("R-type AND",          7'b0110011, 3'b111, 1'b0, 12'h000, 3'b000, 3'b00, 1'b0, 4'b0111, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);

        // ---------------------------------------------------------------------
        // 2. I-type ALU (opcode = 0010011): all 9 operations + instr30=1 checks
        // ---------------------------------------------------------------------
        check("I-type ADDI (i30=0)",  7'b0010011, 3'b000, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type ADDI (i30=1)",  7'b0010011, 3'b000, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type SLLI (i30=0)",  7'b0010011, 3'b001, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0001, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type SLTI (i30=0)",  7'b0010011, 3'b010, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0010, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type SLTI (i30=1)",  7'b0010011, 3'b010, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b0010, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type SLTIU (i30=0)", 7'b0010011, 3'b011, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0011, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type SLTIU (i30=1)", 7'b0010011, 3'b011, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b0011, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type XORI (i30=0)",  7'b0010011, 3'b100, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0100, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type XORI (i30=1)",  7'b0010011, 3'b100, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b0100, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type SRLI (i30=0)",  7'b0010011, 3'b101, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0101, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type SRAI (i30=1)",  7'b0010011, 3'b101, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b1101, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type ORI (i30=0)",   7'b0010011, 3'b110, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0110, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type ORI (i30=1)",   7'b0010011, 3'b110, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b0110, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type ANDI (i30=0)",  7'b0010011, 3'b111, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0111, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("I-type ANDI (i30=1)",  7'b0010011, 3'b111, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b0111, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);

        // ---------------------------------------------------------------------
        // 3. Loads (opcode = 0000011): all 5 funct3 values
        // ---------------------------------------------------------------------
        check("Load LB",             7'b0000011, 3'b000, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b01, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Load LH",             7'b0000011, 3'b001, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b01, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Load LW",             7'b0000011, 3'b010, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b01, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Load LBU",            7'b0000011, 3'b100, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b01, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Load LHU",            7'b0000011, 3'b101, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b01, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);

        // ---------------------------------------------------------------------
        // 4. Stores (opcode = 0100011): all 3 funct3 values
        // ---------------------------------------------------------------------
        check("Store SB",            7'b0100011, 3'b000, 1'b0, 12'h000, 3'b001, 2'b00, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Store SH",            7'b0100011, 3'b001, 1'b0, 12'h000, 3'b001, 2'b00, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Store SW",            7'b0100011, 3'b010, 1'b0, 12'h000, 3'b001, 2'b00, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);

        // ---------------------------------------------------------------------
        // 5. Branches (opcode = 1100011): all 6 funct3 values
        // ---------------------------------------------------------------------
        check("Branch BEQ",          7'b1100011, 3'b000, 1'b0, 12'h000, 3'b010, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Branch BNE",          7'b1100011, 3'b001, 1'b0, 12'h000, 3'b010, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Branch BLT",          7'b1100011, 3'b100, 1'b0, 12'h000, 3'b010, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Branch BGE",          7'b1100011, 3'b101, 1'b0, 12'h000, 3'b010, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Branch BLTU",         7'b1100011, 3'b110, 1'b0, 12'h000, 3'b010, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Branch BGEU",         7'b1100011, 3'b111, 1'b0, 12'h000, 3'b010, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0);

        // ---------------------------------------------------------------------
        // 6. JAL, JALR, LUI, AUIPC
        // ---------------------------------------------------------------------
        check("JAL",                 7'b1101111, 3'b000, 1'b0, 12'h000, 3'b100, 2'b01, 1'b1, 4'b0000, 2'b10, 1'b1, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0);
        check("JALR",                7'b1100111, 3'b000, 1'b0, 12'h000, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b10, 1'b1, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0);
        check("LUI",                 7'b0110111, 3'b000, 1'b0, 12'h000, 3'b011, 2'b10, 1'b1, 4'b0000, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("AUIPC",               7'b0010111, 3'b000, 1'b0, 12'h000, 3'b011, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);

        // ---------------------------------------------------------------------
        // 7. Unknown / unimplemented opcodes -> safe NOP default row
        // ---------------------------------------------------------------------
        check("Unknown 0000000 (empty ROM)",      7'b0000000, 3'b000, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Unknown SYSTEM (funct12=0x105)",   7'b1110011, 3'b000, 1'b0, 12'h105, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Unknown 0001111 (FENCE)",          7'b0001111, 3'b000, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Unknown 1111111 (all ones)",       7'b1111111, 3'b111, 1'b1, 12'hFFF, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);

        // ---------------------------------------------------------------------
        // 8. Ignored fields: instr30 = 1 and non-zero funct3 on U/J/Load/Store/Branch
        // ---------------------------------------------------------------------
        check("Ignored i30=1 on LW",              7'b0000011, 3'b010, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b01, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Ignored i30=1 on SW",              7'b0100011, 3'b010, 1'b1, 12'h400, 3'b001, 2'b00, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Ignored i30=1 on BEQ",             7'b1100011, 3'b000, 1'b1, 12'h400, 3'b010, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Ignored i30=1 on JAL",             7'b1101111, 3'b111, 1'b1, 12'h400, 3'b100, 2'b01, 1'b1, 4'b0000, 2'b10, 1'b1, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0);
        check("Ignored i30=1 on JALR",            7'b1100111, 3'b000, 1'b1, 12'h400, 3'b000, 2'b00, 1'b1, 4'b0000, 2'b10, 1'b1, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0);
        check("Ignored i30=1 on LUI",             7'b0110111, 3'b101, 1'b1, 12'h400, 3'b011, 2'b10, 1'b1, 4'b0000, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("Ignored i30=1 on AUIPC",           7'b0010111, 3'b101, 1'b1, 12'h400, 3'b011, 2'b01, 1'b1, 4'b0000, 2'b00, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);

        // ---------------------------------------------------------------------
        // 9. SYSTEM (opcode = 1110011): 6 CSR ops, ECALL, MRET, EBREAK, f3=100
        // ---------------------------------------------------------------------
        check("SYSTEM CSRRW  (f3=001)",           7'b1110011, 3'b001, 1'b0, 12'h340, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b11, 1'b1, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0);
        check("SYSTEM CSRRS  (f3=010)",           7'b1110011, 3'b010, 1'b0, 12'h300, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b11, 1'b1, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0);
        check("SYSTEM CSRRC  (f3=011, mhartid)",  7'b1110011, 3'b011, 1'b1, 12'hF14, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b11, 1'b1, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0);
        check("SYSTEM CSRRWI (f3=101)",           7'b1110011, 3'b101, 1'b0, 12'h305, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b11, 1'b1, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0);
        check("SYSTEM CSRRSI (f3=110)",           7'b1110011, 3'b110, 1'b0, 12'h341, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b11, 1'b1, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0);
        check("SYSTEM CSRRCI (f3=111)",           7'b1110011, 3'b111, 1'b0, 12'h342, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b11, 1'b1, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0);
        check("SYSTEM ECALL  (f3=000, f12=0x000)",7'b1110011, 3'b000, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0);
        check("SYSTEM MRET   (f3=000, f12=0x302)",7'b1110011, 3'b000, 1'b0, 12'h302, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1);
        check("SYSTEM EBREAK (f3=000, f12=0x001)",7'b1110011, 3'b000, 1'b0, 12'h001, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("SYSTEM reserved f3=100 (0x340)",   7'b1110011, 3'b100, 1'b0, 12'h340, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);
        check("SYSTEM reserved f3=100 (0x000)",   7'b1110011, 3'b100, 1'b0, 12'h000, 3'b000, 2'b00, 1'b0, 4'b0000, 2'b00, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0);

        $display("Control unit test finished: %0d cases checked, %0d errors.", cases_checked, errors);
        $finish;
    end

endmodule