`timescale 1ns / 1ps

module tb_dmem;

    localparam integer ADDR_BITS   = 10;
    localparam integer NUM_VECTORS = 257;
    localparam integer MEM_WORDS   = NUM_VECTORS * 5;

    reg         clk;
    reg         we;
    reg  [2:0]  funct3;
    reg  [31:0] addr;
    reg  [31:0] rs2;
    reg  [31:0] expected;

    wire [31:0] aligned_wdata;
    wire [3:0]  be;
    wire [31:0] raw_rdata;
    wire [31:0] load_rdata;

    reg  [31:0] vec [0:MEM_WORDS-1];

    integer i;
    integer errors;

    // 1. Store lane replicator & byte-enable generator
    store_align u_store_align (
        .funct3   (funct3),
        .addr_lsb (addr[1:0]),
        .rs2      (rs2),
        .wdata    (aligned_wdata),
        .be       (be)
    );

    // 2. Word-organized RAM (async read, sync byte-enabled write)
    dmem_rv32i #(
        .ADDR_BITS (ADDR_BITS)
    ) u_dmem (
        .clk        (clk),
        .we         (we),
        .be         (be),
        .dmem_addr  (addr),
        .dmem_wdata (aligned_wdata),
        .dmem_rdata (raw_rdata)
    );

    // 3. Load lane selector & sign/zero extender
    load_extend u_load_extend (
        .funct3    (funct3),
        .addr_lsb  (addr[1:0]),
        .rdata_in  (raw_rdata),
        .rdata_out (load_rdata)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    initial begin
        errors = 0;
        we     = 1'b0;
        funct3 = 3'b000;
        addr   = 32'h0;
        rs2    = 32'h0;

        $readmemh("dmem_vectors.mem", vec);

        if (^vec[0] === 1'bx || ^vec[MEM_WORDS-1] === 1'bx) begin
            $display("FATAL: Failed to load %0d vectors from dmem_vectors.mem.", NUM_VECTORS);
            $finish;
        end

        for (i = 0; i < NUM_VECTORS; i = i + 1) begin
            @(negedge clk);
            we       = vec[i*5][0];
            funct3   = vec[i*5 + 1][2:0];
            addr     = vec[i*5 + 2];
            rs2      = vec[i*5 + 3];
            expected = vec[i*5 + 4];

            #1;
            // On loads (we == 0), output must settle asynchronously BEFORE posedge clk
            if (!we && (load_rdata !== expected)) begin
                $error("Vector %0d async pre-clock load failed: funct3=%b addr=%h got=%h exp=%h",
                       i, funct3, addr, load_rdata, expected);
                errors = errors + 1;
            end

            @(posedge clk);
            #1;
            // On loads (we == 0), output must ALSO remain intact AFTER posedge clk (no accidental write)
            if (!we && (load_rdata !== expected)) begin
                $error("Vector %0d post-clock load failed (we=0 wrote RAM!): funct3=%b addr=%h got=%h exp=%h",
                       i, funct3, addr, load_rdata, expected);
                errors = errors + 1;
            end
        end

        $display("Data memory subsystem test finished: %0d vectors checked, %0d errors.", NUM_VECTORS, errors);
        $finish;
    end

endmodule