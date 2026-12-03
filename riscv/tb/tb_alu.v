`timescale 1ns / 1ps

module tb_alu;

    // Must match the vector count printed by model/gen_alu_vectors.py
    localparam integer NUM_VECTORS = 380;
    localparam integer MEM_WORDS   = NUM_VECTORS * 4;

    reg  [31:0] a;
    reg  [31:0] b;
    reg  [3:0]  alu_op;
    wire [31:0] result;

    reg  [31:0] expected;
    reg  [31:0] vec [0:MEM_WORDS-1];

    integer i;
    integer errors;

    alu_rv32i dut (
        .a      (a),
        .b      (b),
        .alu_op (alu_op),
        .result (result)
    );

    initial begin
        errors = 0;

        // Relative to the simulator's working directory (run from tb/)
        $readmemh("alu_vectors.mem", vec);

        // Guard against missing/empty alu_vectors.mem (or trailing uninitialized entries)
        if (^vec[0] === 1'bx || ^vec[MEM_WORDS-1] === 1'bx) begin
            $display("FATAL: Failed to load %0d vectors from alu_vectors.mem (check working directory or NUM_VECTORS).", NUM_VECTORS);
            $finish;
        end

        for (i = 0; i < NUM_VECTORS; i = i + 1) begin
            alu_op   = vec[i*4][3:0];
            a        = vec[i*4 + 1];
            b        = vec[i*4 + 2];
            expected = vec[i*4 + 3];

            #1;

            if (result !== expected) begin
                $error("Vector %0d failed: op=%h a=%h b=%h got=%h exp=%h",
                       i, alu_op, a, b, result, expected);
                errors = errors + 1;
            end
        end

        $display("ALU test finished: %0d vectors checked, %0d errors.", NUM_VECTORS, errors);
        $finish;
    end

endmodule