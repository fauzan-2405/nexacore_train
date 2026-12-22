`timescale 1ns / 1ps

module tb_csr_alu_rv32i;

    localparam integer NUM_VECS  = 19;
    // {csr_en(1), funct3(3), rs1_addr(5), rs1_data(32), csr_rdata(32), exp_we(1), exp_wdata(32)} = 106 bits
    localparam integer VEC_WIDTH = 106;

    reg         csr_en;
    reg  [2:0]  funct3;
    reg  [4:0]  rs1_addr;
    reg  [31:0] rs1_data;
    reg  [31:0] csr_rdata;
    wire        csr_we;
    wire [31:0] csr_wdata;

    csr_alu_rv32i dut (
        .csr_en    (csr_en),
        .funct3    (funct3),
        .rs1_addr  (rs1_addr),
        .rs1_data  (rs1_data),
        .csr_rdata (csr_rdata),
        .csr_we    (csr_we),
        .csr_wdata (csr_wdata)
    );

    reg [VEC_WIDTH-1:0] vectors [0:NUM_VECS-1];
    reg [8*64-1:0]      labels  [0:NUM_VECS-1];

    reg        exp_we;
    reg [31:0] exp_wdata;

    integer i;
    integer fail_count;

    task check_row;
        input            got_we;
        input            expected_we;
        input [31:0]     got_wdata;
        input [31:0]     expected_wdata;
        input [8*64-1:0] label;
        input integer    vec_idx;
        begin
            if (got_we !== expected_we) begin
                $display("FAIL [row %0d] %0s | csr_we: got %b, expected %b",
                         vec_idx, label, got_we, expected_we);
                fail_count = fail_count + 1;
            end
            if ((expected_we === 1'b1) && (got_wdata !== expected_wdata)) begin
                $display("FAIL [row %0d] %0s | csr_wdata: got 0x%08h, expected 0x%08h",
                         vec_idx, label, got_wdata, expected_wdata);
                fail_count = fail_count + 1;
            end
        end
    endtask

    initial begin
        // --- CSRRW / CSRRWI (Write) ---
        vectors[0]  = {1'b1, 3'b001, 5'd1,  32'hCAFE_BABE, 32'h1234_5678, 1'b1, 32'hCAFE_BABE};
        labels[0]   = "CSRRW normal write replaces old value";
        vectors[1]  = {1'b1, 3'b001, 5'd0,  32'h0000_0000, 32'hA5A5_00FF, 1'b1, 32'h0000_0000};
        labels[1]   = "CSRRW rs1=x0 still asserts csr_we and writes 0";
        vectors[2]  = {1'b1, 3'b101, 5'h15, 32'hDEAD_BEEF, 32'h1234_5678, 1'b1, 32'h0000_0015};
        labels[2]   = "CSRRWI uimm=0x15 ignores poisoned rs1_data";
        vectors[3]  = {1'b1, 3'b101, 5'h1F, 32'h8000_0000, 32'hFFFF_FFFF, 1'b1, 32'h0000_001F};
        labels[3]   = "CSRRWI uimm=0x1F zero-extends (no sign-ext)";
        vectors[4]  = {1'b1, 3'b101, 5'h00, 32'hFFFF_FFFF, 32'h1234_5678, 1'b1, 32'h0000_0000};
        labels[4]   = "CSRRWI uimm=0 still asserts csr_we and writes 0";

        // --- CSRRS / CSRRSI (Set) ---
        vectors[5]  = {1'b1, 3'b010, 5'd2,  32'h0000_0088, 32'h0000_1800, 1'b1, 32'h0000_1888};
        labels[5]   = "CSRRS sets mask bits without clearing others";
        vectors[6]  = {1'b1, 3'b010, 5'd0,  32'hFFFF_FFFF, 32'h0000_1888, 1'b0, 32'hFFFF_FFFF};
        labels[6]   = "CSRRS rs1=x0 suppresses csr_we";
        vectors[7]  = {1'b1, 3'b010, 5'd3,  32'h0000_0000, 32'h0000_1888, 1'b1, 32'h0000_1888};
        labels[7]   = "CSRRS rs1!=x0 with rs1_data=0 still asserts csr_we";
        vectors[8]  = {1'b1, 3'b110, 5'h0A, 32'hCAFE_BABE, 32'h0000_0015, 1'b1, 32'h0000_001F};
        labels[8]   = "CSRRSI uimm=0x0A sets low bits";
        vectors[9]  = {1'b1, 3'b110, 5'h00, 32'hCAFE_BABE, 32'h0000_001F, 1'b0, 32'h0000_001F};
        labels[9]   = "CSRRSI uimm=0 suppresses csr_we";

        // --- CSRRC / CSRRCI (Clear) ---
        vectors[10] = {1'b1, 3'b011, 5'd4,  32'h0000_1008, 32'h0000_1888, 1'b1, 32'h0000_0880};
        labels[10]  = "CSRRC clears mask bits (old & ~src)";
        vectors[11] = {1'b1, 3'b011, 5'd4,  32'h00FF_00FF, 32'hF0F0_AA55, 1'b1, 32'hF000_AA00};
        labels[11]  = "CSRRC distinguishes old & ~src from ~old & src";
        vectors[12] = {1'b1, 3'b011, 5'd0,  32'hFFFF_FFFF, 32'h0000_0880, 1'b0, 32'h0000_0000};
        labels[12]  = "CSRRC rs1=x0 suppresses csr_we";
        vectors[13] = {1'b1, 3'b111, 5'h13, 32'hFFFF_FFFF, 32'h0000_001F, 1'b1, 32'h0000_000C};
        labels[13]  = "CSRRCI uimm=0x13 clears bits 4, 1, and 0";
        vectors[14] = {1'b1, 3'b111, 5'h00, 32'hFFFF_FFFF, 32'h0000_000C, 1'b0, 32'h0000_000C};
        labels[14]  = "CSRRCI uimm=0 suppresses csr_we";

        // --- Disabled & Non-Zicsr funct3 Guards ---
        vectors[15] = {1'b0, 3'b001, 5'd1,  32'hCAFE_BABE, 32'h1234_5678, 1'b0, 32'hCAFE_BABE};
        labels[15]  = "csr_en=0 forces csr_we=0 on CSRRW funct3";
        vectors[16] = {1'b0, 3'b010, 5'd2,  32'h0000_0088, 32'h0000_1800, 1'b0, 32'h0000_1888};
        labels[16]  = "csr_en=0 forces csr_we=0 on CSRRS funct3";
        vectors[17] = {1'b1, 3'b000, 5'd5,  32'hFFFF_FFFF, 32'h1234_5678, 1'b0, 32'h0000_0000};
        labels[17]  = "funct3=000 (ECALL/MRET) forces csr_we=0";
        vectors[18] = {1'b1, 3'b100, 5'd5,  32'hFFFF_FFFF, 32'h1234_5678, 1'b0, 32'h0000_0000};
        labels[18]  = "funct3=100 (reserved) forces csr_we=0";

        fail_count = 0;

        for (i = 0; i < NUM_VECS; i = i + 1) begin
            {csr_en, funct3, rs1_addr, rs1_data, csr_rdata, exp_we, exp_wdata} = vectors[i];
            #1;
            check_row(csr_we, exp_we, csr_wdata, exp_wdata, labels[i], i);
        end

        if (fail_count == 0) begin
            $display("PASS: tb_csr_alu passed all %0d table vectors.", NUM_VECS);
        end else begin
            $display("FAIL: tb_csr_alu had %0d mismatches across %0d vectors.", fail_count, NUM_VECS);
        end
        $finish;
    end

endmodule