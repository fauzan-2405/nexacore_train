`timescale 1ns / 1ps

module tb_imem_rv32i;

    localparam integer ADDR_BITS   = 10;               // 1024 words = 4096 bytes (0x000..0xFFF)
    localparam integer DEPTH_WORDS = (1 << ADDR_BITS);

    reg  [31:0] imem_addr;
    wire [31:0] imem_rdata;

    reg  [31:0] expected_prog [0:9];

    integer k;
    integer errors;

    imem_rv32i #(
        .ADDR_BITS (ADDR_BITS),
        .INIT_FILE ("imemory_rv32i.mem")
    ) dut (
        .imem_addr  (imem_addr),
        .imem_rdata (imem_rdata)
    );

    task check_word(
        input [31:0]  got,
        input [31:0]  exp,
        input [8*64-1:0] label
    );
        begin
            if (got !== exp) begin
                $error("%0s (addr=0x%08h): got=0x%08h exp=0x%08h",
                       label, imem_addr, got, exp);
                errors = errors + 1;
            end
        end
    endtask

    initial begin
        errors    = 0;
        imem_addr = 32'h0000_0000;

        // Reference table for the 10-word sum(1..10) program
        expected_prog[0] = 32'h0010_0293; // 0x00: addi x5, x0, 1
        expected_prog[1] = 32'h0000_0313; // 0x04: addi x6, x0, 0
        expected_prog[2] = 32'h00B0_0393; // 0x08: addi x7, x0, 11
        expected_prog[3] = 32'h0072_C463; // 0x0C: blt  x5, x7, +8
        expected_prog[4] = 32'h0000_0013; // 0x10: nop
        expected_prog[5] = 32'h0053_0333; // 0x14: add  x6, x6, x5
        expected_prog[6] = 32'h0012_8293; // 0x18: addi x5, x5, 1
        expected_prog[7] = 32'hFE72_C8E3; // 0x1C: blt  x5, x7, -16
        expected_prog[8] = 32'h00A0_0513; // 0x20: addi x10, x0, 10
        expected_prog[9] = 32'h0000_0073; // 0x24: ecall

        // ---------------------------------------------------------------------
        // 1. Each word index (0..9) returns the expected instruction
        // ---------------------------------------------------------------------
        for (k = 0; k < 10; k = k + 1) begin
            imem_addr = k * 4;
            #1;
            check_word(imem_rdata, expected_prog[k], "1. Word-aligned fetch");
        end

        // ---------------------------------------------------------------------
        // 2. Byte offsets: 4k+1, 4k+2, and 4k+3 return the same word as 4k
        // ---------------------------------------------------------------------
        for (k = 0; k < 10; k = k + 1) begin
            imem_addr = (k * 4) + 1;
            #1;
            check_word(imem_rdata, expected_prog[k], "2a. Byte offset 4k+1");

            imem_addr = (k * 4) + 2;
            #1;
            check_word(imem_rdata, expected_prog[k], "2b. Byte offset 4k+2");

            imem_addr = (k * 4) + 3;
            #1;
            check_word(imem_rdata, expected_prog[k], "2c. Byte offset 4k+3");
        end

        // ---------------------------------------------------------------------
        // 3. Asynchronous behaviour: back-to-back address hops settle in #1
        //    with zero clock edges anywhere in the testbench
        // ---------------------------------------------------------------------
        imem_addr = 32'h0000_001C; // word 7
        #1;
        check_word(imem_rdata, 32'hFE72_C8E3, "3a. Async jump to word 7");

        imem_addr = 32'h0000_0000; // word 0
        #1;
        check_word(imem_rdata, 32'h0010_0293, "3b. Async jump to word 0");

        imem_addr = 32'h0000_0024; // word 9
        #1;
        check_word(imem_rdata, 32'h0000_0073, "3c. Async jump to word 9");

        // ---------------------------------------------------------------------
        // 4. Unwritten in-range words return 32'h0000_0000 (not X)
        //    Tests first unwritten word (word 10 = 0x28), a high word (0x400,
        //    which ALSO catches the wrap-around bug if [ADDR_BITS-1:0] is used!),
        //    and the last valid word (word 1023 = 0xFFC).
        // ---------------------------------------------------------------------
        imem_addr = 32'h0000_0028; // word 10
        #1;
        check_word(imem_rdata, 32'h0000_0000, "4a. Unwritten word 10 (0x028)");

        imem_addr = 32'h0000_0400; // word 256 (low 10 bits are 0 -> catches [9:0] bug!)
        #1;
        check_word(imem_rdata, 32'h0000_0000, "4b. Unwritten word 256 (0x400)");

        imem_addr = (DEPTH_WORDS - 1) * 4; // word 1023 (0xFFC)
        #1;
        check_word(imem_rdata, 32'h0000_0000, "4c. Last in-range unwritten word (0xFFC)");

        // ---------------------------------------------------------------------
        // 5. Out-of-range addresses return 32'h0000_0000 (no aliasing to word 0)
        //    and emit simulation WARNINGs
        // ---------------------------------------------------------------------
        imem_addr = 32'h0000_1000; // First byte past 4 KB range (would alias to word 0!)
        #1;
        check_word(imem_rdata, 32'h0000_0000, "5a. Out-of-range 0x0000_1000 (no word-0 alias)");

        imem_addr = 32'h0000_1014; // Would alias to word 5 (0x0053_0333) without bounds check
        #1;
        check_word(imem_rdata, 32'h0000_0000, "5b. Out-of-range 0x0000_1014 (no word-5 alias)");

        imem_addr = 32'hFFFF_FFFC; // Top of 32-bit address space
        #1;
        check_word(imem_rdata, 32'h0000_0000, "5c. Out-of-range 0xFFFF_FFFC");

        // Return to valid range at the end to confirm clean recovery
        imem_addr = 32'h0000_0014; // word 5
        #1;
        check_word(imem_rdata, 32'h0053_0333, "5d. Recovery to in-range word 5");

        $display("Instruction memory test finished: %0d errors.", errors);
        $finish;
    end

endmodule