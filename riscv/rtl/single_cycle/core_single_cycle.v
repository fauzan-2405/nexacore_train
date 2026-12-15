// -----------------------------------------------------------------------------
// Module: core_single_cycle
// Description: Top-level RV32I single-cycle processor core wiring all common
//   datapath, memory, and control blocks together with an 8-field retire trace
//   port matching Python ISS `RetireEntry`.
// -----------------------------------------------------------------------------

module core_single_cycle #(
    parameter         INIT_FILE      = "imemory_rv32i.mem",
    parameter integer IMEM_ADDR_BITS = 10,
    parameter integer DMEM_ADDR_BITS = 10,
    parameter [31:0]  RESET_PC       = 32'h0000_0000
) (
    input  wire        clk,
    input  wire        rst_n,

    // Retire trace outputs (matches ISS RetireEntry 8-tuple)
    output wire [31:0] retire_pc,
    output wire [31:0] retire_instr,
    output wire [4:0]  retire_rd,
    output wire [31:0] retire_rd_value,
    output wire [31:0] retire_next_pc,
    output wire        retire_mem_we,
    output wire [31:0] retire_mem_addr,
    output wire [31:0] retire_mem_data
);

    // -------------------------------------------------------------------------
    // Internal Net Declarations
    // -------------------------------------------------------------------------
    wire        pc_en;
    wire [31:0] pc_next;
    wire [31:0] if_pc;
    wire [31:0] pc_4_add;

    wire [31:0] id_instr;
    wire [6:0]  id_opcode;
    wire [4:0]  id_rd;
    wire [2:0]  id_funct3;
    wire [4:0]  id_rs1;
    wire [4:0]  id_rs2;
    wire        id_instr30;

    wire [2:0]  imm_sel;
    wire [1:0]  alu_a_sel;
    wire        alu_b_sel;
    wire [3:0]  alu_op;
    wire [1:0]  wb_sel;
    wire        reg_write;
    wire        mem_write;
    wire        branch_en;
    wire        jump;

    wire [31:0] rs1_data;
    wire [31:0] rs2_data;
    wire [31:0] id_imm;

    wire [31:0] ex_alu_a;
    wire [31:0] ex_alu_b;
    wire [31:0] ex_alu_out;
    wire [31:0] jump_target;
    wire        taken;
    wire        pc_sel;

    wire [31:0] st_wdata;
    wire [3:0]  st_be;
    wire [31:0] dmem_rdata;
    wire [31:0] load_out;
    wire [31:0] wb_data;
    wire [31:0] zero_const;

    wire        rd_wen;
    wire [31:0] store_mask;

    // -------------------------------------------------------------------------
    // Constant Ties, Instruction Field Slices & Next-PC Logic
    // -------------------------------------------------------------------------
    assign pc_en      = 1'b1;
    assign zero_const = 32'd0;

    assign id_opcode  = id_instr[6:0];
    assign id_rd      = id_instr[11:7];
    assign id_funct3  = id_instr[14:12];
    assign id_rs1     = id_instr[19:15];
    assign id_rs2     = id_instr[24:20];
    assign id_instr30 = id_instr[30];

    assign jump_target = {ex_alu_out[31:1], 1'b0};
    assign pc_sel      = taken | jump;
    assign pc_next     = pc_sel ? jump_target : pc_4_add;

    // -------------------------------------------------------------------------
    // IF Stage: Program Counter, PC+4 Adder & Instruction Memory
    // -------------------------------------------------------------------------
    pc_rv32i #(
        .RESET_PC (RESET_PC)
    ) u_pc (
        .clk     (clk),
        .rst_n   (rst_n),
        .en      (pc_en),
        .pc_next (pc_next),
        .pc      (if_pc)
    );

    pc_4_adder_rv32i u_pc_4_adder (
        .PC_old   (if_pc),
        .PC_4_add (pc_4_add)
    );

    imem_rv32i #(
        .ADDR_BITS (IMEM_ADDR_BITS),
        .INIT_FILE (INIT_FILE)
    ) u_imem (
        .imem_addr  (if_pc),
        .imem_rdata (id_instr)
    );

    // -------------------------------------------------------------------------
    // ID Stage: Control Unit, Register File & Immediate Generator
    // -------------------------------------------------------------------------
    ctrl_unit_rv32i u_ctrl (
        .opcode    (id_opcode),
        .funct3    (id_funct3),
        .instr30   (id_instr30),
        .imm_sel   (imm_sel),
        .alu_a_sel (alu_a_sel),
        .alu_b_sel (alu_b_sel),
        .alu_op    (alu_op),
        .wb_sel    (wb_sel),
        .reg_write (reg_write),
        .mem_write (mem_write),
        .branch_en (branch_en),
        .jump      (jump)
    );

    reg_file_rv32i u_reg_file (
        .clk      (clk),
        .we       (reg_write),
        .rs1_addr (id_rs1),
        .rs2_addr (id_rs2),
        .rd_addr  (id_rd),
        .rd_data  (wb_data),
        .rs1_data (rs1_data),
        .rs2_data (rs2_data)
    );

    imm_gen_rv32i u_imm_gen (
        .instr   (id_instr),
        .imm_sel (imm_sel),
        .imm     (id_imm)
    );

    // -------------------------------------------------------------------------
    // EX Stage: ALU Source Muxes, ALU & Branch Comparator
    // -------------------------------------------------------------------------
    mux4to1_32bit u_alu_a_mux (
        .W   (rs1_data),
        .X   (if_pc),
        .Y   (zero_const),
        .Z   (zero_const),
        .sel (alu_a_sel),
        .D   (ex_alu_a)
    );

    mux2to1_32bit u_alu_b_mux (
        .A   (rs2_data),
        .B   (id_imm),
        .sel (alu_b_sel),
        .D   (ex_alu_b)
    );

    alu_rv32i u_alu (
        .a      (ex_alu_a),
        .b      (ex_alu_b),
        .alu_op (alu_op),
        .result (ex_alu_out)
    );

    branch_cmp_rv32i u_branch_cmp (
        .rs1       (rs1_data),
        .rs2       (rs2_data),
        .funct3    (id_funct3),
        .branch_en (branch_en),
        .taken     (taken)
    );

    // -------------------------------------------------------------------------
    // MEM Stage: Store Aligner, Data Memory & Load Extender
    // -------------------------------------------------------------------------
    store_align u_store_align (
        .funct3   (id_funct3),
        .addr_lsb (ex_alu_out[1:0]),
        .rs2      (rs2_data),
        .wdata    (st_wdata),
        .be       (st_be)
    );

    dmem_rv32i #(
        .ADDR_BITS (DMEM_ADDR_BITS)
    ) u_dmem (
        .clk        (clk),
        .we         (mem_write),
        .be         (st_be),
        .dmem_addr  (ex_alu_out),
        .dmem_wdata (st_wdata),
        .dmem_rdata (dmem_rdata)
    );

    load_extend u_load_extend (
        .funct3    (id_funct3),
        .addr_lsb  (ex_alu_out[1:0]),
        .rdata_in  (dmem_rdata),
        .rdata_out (load_out)
    );

    // -------------------------------------------------------------------------
    // WB Stage: Writeback Mux
    // -------------------------------------------------------------------------
    mux4to1_32bit u_wb_mux (
        .W   (ex_alu_out),
        .X   (load_out),
        .Y   (pc_4_add),
        .Z   (zero_const),
        .sel (wb_sel),
        .D   (wb_data)
    );

    // -------------------------------------------------------------------------
    // Retire Trace Outputs
    // -------------------------------------------------------------------------
    assign rd_wen     = reg_write && (id_rd != 5'd0);
    assign store_mask = (id_funct3[1:0] == 2'b00) ? 32'h0000_00FF :
                        (id_funct3[1:0] == 2'b01) ? 32'h0000_FFFF :
                        (id_funct3[1:0] == 2'b10) ? 32'hFFFF_FFFF :
                                                    32'h0000_0000;

    assign retire_pc       = if_pc;
    assign retire_instr    = id_instr;
    assign retire_rd       = rd_wen ? id_rd : 5'd0;
    assign retire_rd_value = rd_wen ? wb_data : 32'd0;
    assign retire_next_pc  = pc_next;
    assign retire_mem_we   = mem_write;
    assign retire_mem_addr = mem_write ? ex_alu_out : 32'd0;
    assign retire_mem_data = mem_write ? (rs2_data & store_mask) : 32'd0;

endmodule