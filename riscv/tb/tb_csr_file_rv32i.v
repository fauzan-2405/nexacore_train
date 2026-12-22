`timescale 1ns / 1ps

module tb_csr_file_rv32i;

    localparam [11:0] CSR_SATP     = 12'h180;
    localparam [11:0] CSR_MSTATUS  = 12'h300;
    localparam [11:0] CSR_MISA     = 12'h301;
    localparam [11:0] CSR_MEDELEG  = 12'h302;
    localparam [11:0] CSR_MIDELEG  = 12'h303;
    localparam [11:0] CSR_MIE      = 12'h304;
    localparam [11:0] CSR_MTVEC    = 12'h305;
    localparam [11:0] CSR_MSCRATCH = 12'h340;
    localparam [11:0] CSR_MEPC     = 12'h341;
    localparam [11:0] CSR_MCAUSE   = 12'h342;
    localparam [11:0] CSR_PMPCFG0  = 12'h3A0;
    localparam [11:0] CSR_PMPADDR0 = 12'h3B0;
    localparam [11:0] CSR_MHARTID  = 12'hF14;

    localparam integer NUM_VECS  = 48;
    // {do_clk(1), chk_pre(1), rst_n(1), addr(12), we(1), wdata(32),
    //  trap_en(1), trap_pc(32), trap_cause(32),
    //  exp_pre_rdata(32), exp_post_rdata(32), exp_mtvec(32), exp_mepc(32)} = 241 bits
    localparam integer VEC_WIDTH = 241;

    reg         clk;
    reg         rst_n;
    reg  [11:0] csr_addr;
    wire [31:0] csr_rdata;
    reg         csr_we;
    reg  [31:0] csr_wdata;
    reg         trap_en;
    reg  [31:0] trap_pc;
    reg  [31:0] trap_cause;
    wire [31:0] mtvec_out;
    wire [31:0] mepc_out;

    csr_file_rv32i dut (
        .clk        (clk),
        .rst_n      (rst_n),
        .csr_addr   (csr_addr),
        .csr_rdata  (csr_rdata),
        .csr_we     (csr_we),
        .csr_wdata  (csr_wdata),
        .trap_en    (trap_en),
        .trap_pc    (trap_pc),
        .trap_cause (trap_cause),
        .mtvec_out  (mtvec_out),
        .mepc_out   (mepc_out)
    );

    reg [VEC_WIDTH-1:0] vectors [0:NUM_VECS-1];
    reg [8*64-1:0]      labels  [0:NUM_VECS-1];

    reg        do_clk;
    reg        chk_pre;
    reg [31:0] exp_pre_rdata;
    reg [31:0] exp_post_rdata;
    reg [31:0] exp_mtvec;
    reg [31:0] exp_mepc;

    integer i;
    integer fail_count;

    task check32;
        input [31:0]     actual;
        input [31:0]     expected;
        input [8*20-1:0] sig_name;
        input [8*64-1:0] label;
        input integer    vec_idx;
        begin
            if (actual !== expected) begin
                $display("FAIL [row %0d] %0s | %0s: got 0x%08h, expected 0x%08h",
                         vec_idx, label, sig_name, actual, expected);
                fail_count = fail_count + 1;
            end
        end
    endtask

    initial begin
        // ------------------------------------------------------------------
        // 1. After reset, every real CSR reads 0, and misa reads 0x40000100
        // ------------------------------------------------------------------
        vectors[0]  = {1'b1, 1'b0, 1'b0, CSR_MSTATUS,  1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[0]   = "1a. Reset clears CSRs; mstatus reads 0";
        vectors[1]  = {1'b0, 1'b1, 1'b1, CSR_MTVEC,    1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[1]   = "1b. Post-reset mtvec reads 0";
        vectors[2]  = {1'b0, 1'b1, 1'b1, CSR_MSCRATCH, 1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[2]   = "1c. Post-reset mscratch reads 0";
        vectors[3]  = {1'b0, 1'b1, 1'b1, CSR_MEPC,     1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[3]   = "1d. Post-reset mepc reads 0";
        vectors[4]  = {1'b0, 1'b1, 1'b1, CSR_MCAUSE,   1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[4]   = "1e. Post-reset mcause reads 0";
        vectors[5]  = {1'b0, 1'b1, 1'b1, CSR_MISA,     1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h4000_0100, 32'h4000_0100, 32'h0000_0000, 32'h0000_0000};
        labels[5]   = "1f. Post-reset misa reads 0x40000100";
        vectors[6]  = {1'b0, 1'b1, 1'b1, CSR_MHARTID,  1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[6]   = "1g. Post-reset mhartid reads 0";

        // ------------------------------------------------------------------
        // 2 & 7. Write distinct values to all 5 real CSRs + verify direct outs
        // ------------------------------------------------------------------
        vectors[7]  = {1'b1, 1'b1, 1'b1, CSR_MSTATUS,  1'b1, 32'h1111_1888, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h1111_1888, 32'h0000_0000, 32'h0000_0000};
        labels[7]   = "2a. Write mstatus=0x11111888 (pre-clk old=0)";
        vectors[8]  = {1'b1, 1'b1, 1'b1, CSR_MTVEC,    1'b1, 32'h2222_0100, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h2222_0100, 32'h0000_0000};
        labels[8]   = "2b/7a. Write mtvec=0x22220100; mtvec_out tracks";
        vectors[9]  = {1'b1, 1'b1, 1'b1, CSR_MSCRATCH, 1'b1, 32'h3333_C0DE, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h3333_C0DE, 32'h2222_0100, 32'h0000_0000};
        labels[9]   = "2c. Write mscratch=0x3333C0DE";
        vectors[10] = {1'b1, 1'b1, 1'b1, CSR_MEPC,     1'b1, 32'h4444_0204, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h4444_0204, 32'h2222_0100, 32'h4444_0204};
        labels[10]  = "2d/7b. Write mepc=0x44440204; mepc_out tracks";
        vectors[11] = {1'b1, 1'b1, 1'b1, CSR_MCAUSE,   1'b1, 32'h8000_0007, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h8000_0007, 32'h2222_0100, 32'h4444_0204};
        labels[11]  = "2e. Write mcause=0x80000007";
        vectors[12] = {1'b0, 1'b1, 1'b1, CSR_MSTATUS,  1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h1111_1888, 32'h1111_1888, 32'h2222_0100, 32'h4444_0204};
        labels[12]  = "2f. Async readback mstatus (no aliasing)";
        vectors[13] = {1'b0, 1'b1, 1'b1, CSR_MTVEC,    1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h2222_0100, 32'h2222_0100, 32'h4444_0204};
        labels[13]  = "2g. Async readback mtvec (no aliasing)";
        vectors[14] = {1'b0, 1'b1, 1'b1, CSR_MSCRATCH, 1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h3333_C0DE, 32'h3333_C0DE, 32'h2222_0100, 32'h4444_0204};
        labels[14]  = "2h. Async readback mscratch (no aliasing)";
        vectors[15] = {1'b0, 1'b1, 1'b1, CSR_MEPC,     1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h4444_0204, 32'h4444_0204, 32'h2222_0100, 32'h4444_0204};
        labels[15]  = "2i. Async readback mepc (no aliasing)";
        vectors[16] = {1'b0, 1'b1, 1'b1, CSR_MCAUSE,   1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h8000_0007, 32'h8000_0007, 32'h2222_0100, 32'h4444_0204};
        labels[16]  = "2j. Async readback mcause (no aliasing)";

        // ------------------------------------------------------------------
        // 3. csr_we = 0 leaves each real CSR unchanged
        // ------------------------------------------------------------------
        vectors[17] = {1'b1, 1'b1, 1'b1, CSR_MSTATUS,  1'b0, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h1111_1888, 32'h1111_1888, 32'h2222_0100, 32'h4444_0204};
        labels[17]  = "3a. csr_we=0 leaves mstatus unchanged";
        vectors[18] = {1'b1, 1'b1, 1'b1, CSR_MTVEC,    1'b0, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h2222_0100, 32'h2222_0100, 32'h4444_0204};
        labels[18]  = "3b. csr_we=0 leaves mtvec unchanged";
        vectors[19] = {1'b1, 1'b1, 1'b1, CSR_MSCRATCH, 1'b0, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h3333_C0DE, 32'h3333_C0DE, 32'h2222_0100, 32'h4444_0204};
        labels[19]  = "3c. csr_we=0 leaves mscratch unchanged";
        vectors[20] = {1'b1, 1'b1, 1'b1, CSR_MEPC,     1'b0, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h4444_0204, 32'h4444_0204, 32'h2222_0100, 32'h4444_0204};
        labels[20]  = "3d. csr_we=0 leaves mepc unchanged";
        vectors[21] = {1'b1, 1'b1, 1'b1, CSR_MCAUSE,   1'b0, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h8000_0007, 32'h8000_0007, 32'h2222_0100, 32'h4444_0204};
        labels[21]  = "3e. csr_we=0 leaves mcause unchanged";

        // ------------------------------------------------------------------
        // 4. Writes to misa, mhartid, and read-as-zero CSRs are ignored
        // ------------------------------------------------------------------
        vectors[22] = {1'b1, 1'b1, 1'b1, CSR_MISA,     1'b1, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h4000_0100, 32'h4000_0100, 32'h2222_0100, 32'h4444_0204};
        labels[22]  = "4a. Write to misa ignored; reads 0x40000100";
        vectors[23] = {1'b1, 1'b1, 1'b1, CSR_MHARTID,  1'b1, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[23]  = "4b. Write to mhartid ignored; reads 0";
        vectors[24] = {1'b1, 1'b1, 1'b1, CSR_SATP,     1'b1, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[24]  = "4c. Write to satp (0x180) ignored; reads 0";
        vectors[25] = {1'b1, 1'b1, 1'b1, CSR_MEDELEG,  1'b1, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[25]  = "4d. Write to medeleg (0x302) ignored; reads 0";
        vectors[26] = {1'b1, 1'b1, 1'b1, CSR_MIDELEG,  1'b1, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[26]  = "4e. Write to mideleg (0x303) ignored; reads 0";
        vectors[27] = {1'b1, 1'b1, 1'b1, CSR_MIE,      1'b1, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[27]  = "4f. Write to mie (0x304) ignored; reads 0";
        vectors[28] = {1'b1, 1'b1, 1'b1, CSR_PMPCFG0,  1'b1, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[28]  = "4g. Write to pmpcfg0 (0x3A0) ignored; reads 0";
        vectors[29] = {1'b1, 1'b1, 1'b1, CSR_PMPADDR0, 1'b1, 32'hFFFF_FFFF, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[29]  = "4h. Write to pmpaddr0 (0x3B0) ignored; reads 0";

        // ------------------------------------------------------------------
        // 5. Unlisted addresses (0x999, 0xFFF, and 0x000) read 0
        // ------------------------------------------------------------------
        vectors[30] = {1'b1, 1'b1, 1'b1, 12'h999,      1'b1, 32'hCAFE_BABE, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[30]  = "5a. Unlisted 0x999 reads 0 and ignores write";
        vectors[31] = {1'b1, 1'b1, 1'b1, 12'hFFF,      1'b1, 32'hCAFE_BABE, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[31]  = "5b. Unlisted 0xFFF reads 0 and ignores write";
        vectors[32] = {1'b1, 1'b1, 1'b1, 12'h000,      1'b1, 32'hCAFE_BABE, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h4444_0204};
        labels[32]  = "5c. Unlisted 0x000 reads 0 and ignores write";

        // ------------------------------------------------------------------
        // 6 & 7. trap_en sets mepc & mcause on clk edge; mtvec/mscratch stay
        // ------------------------------------------------------------------
        vectors[33] = {1'b1, 1'b1, 1'b1, CSR_MEPC,     1'b0, 32'h0000_0000, 1'b1, 32'h0000_008C, 32'd11,        32'h4444_0204, 32'h0000_008C, 32'h2222_0100, 32'h0000_008C};
        labels[33]  = "6a/7c. trap_en sets mepc & mepc_out=0x8C";
        vectors[34] = {1'b0, 1'b1, 1'b1, CSR_MCAUSE,   1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_000B, 32'h0000_000B, 32'h2222_0100, 32'h0000_008C};
        labels[34]  = "6b. trap_en set mcause=11";
        vectors[35] = {1'b0, 1'b1, 1'b1, CSR_MTVEC,    1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h2222_0100, 32'h2222_0100, 32'h2222_0100, 32'h0000_008C};
        labels[35]  = "6c. trap_en left mtvec unchanged";
        vectors[36] = {1'b0, 1'b1, 1'b1, CSR_MSCRATCH, 1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h3333_C0DE, 32'h3333_C0DE, 32'h2222_0100, 32'h0000_008C};
        labels[36]  = "6d. trap_en left mscratch unchanged";
        vectors[37] = {1'b0, 1'b1, 1'b1, CSR_MSTATUS,  1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h1111_1888, 32'h1111_1888, 32'h2222_0100, 32'h0000_008C};
        labels[37]  = "6e. trap_en left mstatus unchanged";

        // ------------------------------------------------------------------
        // 8. Mid-run reset clears real CSRs (even with trap_en & csr_we high)
        // ------------------------------------------------------------------
        vectors[38] = {1'b1, 1'b1, 1'b0, CSR_MSCRATCH, 1'b1, 32'hFFFF_FFFF, 1'b1, 32'h0000_099C, 32'd11,        32'h3333_C0DE, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[38]  = "8a. Mid-run reset beats trap_en/csr_we; clears mscratch";
        vectors[39] = {1'b0, 1'b1, 1'b1, CSR_MSTATUS,  1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[39]  = "8b. Mid-run reset cleared mstatus";
        vectors[40] = {1'b0, 1'b1, 1'b1, CSR_MTVEC,    1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[40]  = "8c. Mid-run reset cleared mtvec & mtvec_out";
        vectors[41] = {1'b0, 1'b1, 1'b1, CSR_MEPC,     1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[41]  = "8d. Mid-run reset cleared mepc & mepc_out";
        vectors[42] = {1'b0, 1'b1, 1'b1, CSR_MCAUSE,   1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000};
        labels[42]  = "8e. Mid-run reset cleared mcause";
        vectors[43] = {1'b0, 1'b1, 1'b1, CSR_MISA,     1'b0, 32'h0000_0000, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h4000_0100, 32'h4000_0100, 32'h0000_0000, 32'h0000_0000};
        labels[43]  = "8f. Mid-run reset preserved misa=0x40000100";

        // ------------------------------------------------------------------
        // 9. trap_en with csr_we in the same cycle: trap_en wins
        // ------------------------------------------------------------------
        vectors[44] = {1'b1, 1'b1, 1'b1, CSR_MSCRATCH, 1'b1, 32'h5555_AAAA, 1'b0, 32'h0000_0000, 32'h0000_0000, 32'h0000_0000, 32'h5555_AAAA, 32'h0000_0000, 32'h0000_0000};
        labels[44]  = "9a. Seed mscratch=0x5555AAAA before priority check";
        vectors[45] = {1'b1, 1'b1, 1'b1, CSR_MEPC,     1'b1, 32'hBAD0_BAD0, 1'b1, 32'h0000_0140, 32'd11,        32'h0000_0000, 32'h0000_0140, 32'h0000_0000, 32'h0000_0140};
        labels[45]  = "9b. trap_en + csr_we on mepc: trap_en wins";
        vectors[46] = {1'b1, 1'b1, 1'b1, CSR_MCAUSE,   1'b1, 32'hBAD0_BAD0, 1'b1, 32'h0000_0144, 32'd11,        32'h0000_000B, 32'h0000_000B, 32'h0000_0000, 32'h0000_0144};
        labels[46]  = "9c. trap_en + csr_we on mcause: trap_en wins";
        vectors[47] = {1'b1, 1'b1, 1'b1, CSR_MSCRATCH, 1'b1, 32'hBAD0_BAD0, 1'b1, 32'h0000_0148, 32'd11,        32'h5555_AAAA, 32'h5555_AAAA, 32'h0000_0000, 32'h0000_0148};
        labels[47]  = "9d. trap_en + csr_we on mscratch: trap blocks write";

        clk        = 1'b0;
        fail_count = 0;

        for (i = 0; i < NUM_VECS; i = i + 1) begin
            {do_clk, chk_pre, rst_n, csr_addr, csr_we, csr_wdata,
             trap_en, trap_pc, trap_cause,
             exp_pre_rdata, exp_post_rdata, exp_mtvec, exp_mepc} = vectors[i];

            #1;
            if (chk_pre) begin
                check32(csr_rdata, exp_pre_rdata, "pre_csr_rdata", labels[i], i);
            end

            if (do_clk) begin
                #4; clk = 1'b1; #5; clk = 1'b0; #1;
            end else begin
                #4;
            end

            check32(csr_rdata, exp_post_rdata, "csr_rdata", labels[i], i);
            check32(mtvec_out, exp_mtvec,      "mtvec_out", labels[i], i);
            check32(mepc_out,  exp_mepc,       "mepc_out",  labels[i], i);
        end

        if (fail_count == 0) begin
            $display("PASS: tb_csr_file passed all %0d table vectors.", NUM_VECS);
        end else begin
            $display("FAIL: tb_csr_file had %0d mismatches across %0d vectors.", fail_count, NUM_VECS);
        end
        $finish;
    end

endmodule