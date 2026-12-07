`timescale 1ns / 1ps

module tb_branch;

    // Must match the vector count printed by model/gen_branch_vectors.py (1608)
    localparam integer NUM_VECTORS = 1608;
    localparam integer MEM_WORDS   = NUM_VECTORS * 5;

    reg  [31:0] rs1;
    reg  [31:0] rs2;
    reg  [2:0]  funct3;
    reg         branch_en;
    wire        taken;

    reg         expected;
    reg  [31:0] vec [0:MEM_WORDS-1];

    integer i;
    integer errors;

    branch_cmp_rv32i dut (
        .rs1       (rs1),
        .rs2       (rs2),
        .funct3    (funct3),
        .branch_en (branch_en),
        .taken     (taken)
    );

    initial begin
        errors = 0;

        // Relative to the simulator's working directory (run from tb/)
        $readmemh("branch_vectors.mem", vec);

        // Guard against missing/empty branch_vectors.mem or mismatched NUM_VECTORS
        if (^vec[0] === 1'bx || ^vec[MEM_WORDS-1] === 1'bx) begin
            $display("FATAL: Failed to load %0d vectors from branch_vectors.mem (check working directory or NUM_VECTORS).", NUM_VECTORS);
            $finish;
        end

        for (i = 0; i < NUM_VECTORS; i = i + 1) begin
            branch_en = vec[i*5][0];
            funct3    = vec[i*5 + 1][2:0];
            rs1       = vec[i*5 + 2];
            rs2       = vec[i*5 + 3];
            expected  = vec[i*5 + 4][0];

            #1;

            if (taken !== expected) begin
                $error("Vector %0d failed: en=%b funct3=%b rs1=%h rs2=%h got=%b exp=%b",
                       i, branch_en, funct3, rs1, rs2, taken, expected);
                errors = errors + 1;
            end
        end

        $display("Branch comparator test finished: %0d vectors checked, %0d errors.", NUM_VECTORS, errors);
        $finish;
    end

endmodule