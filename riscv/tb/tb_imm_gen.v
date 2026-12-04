`timescale 1ns / 1ps

module tb_imm_gen;

    // Must match the vector count printed by model/gen_imm_vectors.py (331)
    localparam integer NUM_VECTORS = 331;
    localparam integer MEM_WORDS   = NUM_VECTORS * 3;

    reg  [31:0] instr;
    reg  [2:0]  imm_sel;
    wire [31:0] imm;

    reg  [31:0] expected;
    reg  [31:0] vec [0:MEM_WORDS-1];

    integer i;
    integer errors;

    imm_gen_rv32i dut (
        .instr   (instr),
        .imm_sel (imm_sel),
        .imm     (imm)
    );

    initial begin
        errors = 0;

        // Relative to the simulator's working directory (run from tb/)
        $readmemh("imm_vectors.mem", vec);

        // Guard against missing/empty imm_vectors.mem or mismatched NUM_VECTORS
        if (^vec[0] === 1'bx || ^vec[MEM_WORDS-1] === 1'bx) begin
            $display("FATAL: Failed to load %0d vectors from imm_vectors.mem (check working directory or NUM_VECTORS).", NUM_VECTORS);
            $finish;
        end

        for (i = 0; i < NUM_VECTORS; i = i + 1) begin
            imm_sel  = vec[i*3][2:0];
            instr    = vec[i*3 + 1];
            expected = vec[i*3 + 2];

            #1;

            if (imm !== expected) begin
                $error("Vector %0d failed: imm_sel=%b instr=%h got=%h exp=%h",
                       i, imm_sel, instr, imm, expected);
                errors = errors + 1;
            end
        end

        $display("Immediate generator test finished: %0d vectors checked, %0d errors.", NUM_VECTORS, errors);
        $finish;
    end

endmodule