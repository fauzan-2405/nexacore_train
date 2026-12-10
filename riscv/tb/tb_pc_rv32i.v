`timescale 1ns / 1ps

module tb_pc_rv32i;

    reg         clk;
    reg         rst_n;
    reg         en;
    reg  [31:0] pc_next;
    wire [31:0] pc;
    wire [31:0] pc_alt;

    integer errors;

    // Default instance (RESET_PC = 32'h0000_0000)
    pc_rv32i dut (
        .clk     (clk),
        .rst_n   (rst_n),
        .en      (en),
        .pc_next (pc_next),
        .pc      (pc)
    );

    // Non-zero RESET_PC parameter check instance
    pc_rv32i #(
        .RESET_PC(32'h8000_0000)
    ) dut_alt (
        .clk     (clk),
        .rst_n   (rst_n),
        .en      (en),
        .pc_next (pc_next),
        .pc      (pc_alt)
    );

    // 10 ns clock period (posedge at 5, 15, 25, ...)
    initial clk = 1'b0;
    always #5 clk = ~clk;

    task check_pc(
        input [31:0]  got,
        input [31:0]  exp,
        input [8*64-1:0] label
    );
        begin
            if (got !== exp) begin
                $error("%0s: got=%h exp=%h", label, got, exp);
                errors = errors + 1;
            end
        end
    endtask

    initial begin
        errors  = 0;
        rst_n   = 1'b0;
        en      = 1'b0;
        pc_next = 32'hDEAD_BEEF;

        // ---------------------------------------------------------------------
        // 1. After reset, pc is 0 (and parameterized dut_alt is 0x8000_0000)
        // ---------------------------------------------------------------------
        @(posedge clk);
        #1;
        check_pc(pc,     32'h0000_0000, "1. Post-reset default PC");
        check_pc(pc_alt, 32'h8000_0000, "1b. Post-reset parameterized RESET_PC");

        // ---------------------------------------------------------------------
        // 2. Loads pc_next on each clock when en = 1 across several values
        // ---------------------------------------------------------------------
        @(negedge clk);
        rst_n   = 1'b1;
        en      = 1'b1;
        pc_next = 32'h0000_0004;
        @(posedge clk);
        #1;
        check_pc(pc, 32'h0000_0004, "2a. Load 0x0000_0004 when en=1");

        @(negedge clk);
        pc_next = 32'h0000_0008;
        @(posedge clk);
        #1;
        check_pc(pc, 32'h0000_0008, "2b. Load 0x0000_0008 when en=1");

        @(negedge clk);
        pc_next = 32'h0000_102C;
        @(posedge clk);
        #1;
        check_pc(pc, 32'h0000_102C, "2c. Load branch target 0x0000_102C when en=1");

        @(negedge clk);
        pc_next = 32'hFFFF_FFE0;
        @(posedge clk);
        #1;
        check_pc(pc, 32'hFFFF_FFE0, "2d. Load high address 0xFFFF_FFE0 when en=1");

        // ---------------------------------------------------------------------
        // 3. Holds when en = 0 for at least three cycles with pc_next changing
        // ---------------------------------------------------------------------
        @(negedge clk);
        en      = 1'b0;
        pc_next = 32'h1111_1110;
        @(posedge clk);
        #1;
        check_pc(pc, 32'hFFFF_FFE0, "3a. Hold cycle 1 (en=0, pc_next=0x1111_1110)");

        @(negedge clk);
        pc_next = 32'h2222_2220;
        @(posedge clk);
        #1;
        check_pc(pc, 32'hFFFF_FFE0, "3b. Hold cycle 2 (en=0, pc_next=0x2222_2220)");

        @(negedge clk);
        pc_next = 32'h3333_3330;
        @(posedge clk);
        #1;
        check_pc(pc, 32'hFFFF_FFE0, "3c. Hold cycle 3 (en=0, pc_next=0x3333_3330)");

        @(negedge clk);
        pc_next = 32'h4444_4440;
        @(posedge clk);
        #1;
        check_pc(pc, 32'hFFFF_FFE0, "3d. Hold cycle 4 (en=0, pc_next=0x4444_4440)");

        // ---------------------------------------------------------------------
        // 4. Reset wins when rst_n = 0 and en = 1 at the same time
        // ---------------------------------------------------------------------
        @(negedge clk);
        rst_n   = 1'b0;
        en      = 1'b1;
        pc_next = 32'hCAFE_BAB0;
        @(posedge clk);
        #1;
        check_pc(pc,     32'h0000_0000, "4a. Reset priority over en=1");
        check_pc(pc_alt, 32'h8000_0000, "4b. Reset priority on parameterized RESET_PC");

        // Release reset while testing en = 0 hold from 0, then test #5
        @(negedge clk);
        rst_n   = 1'b1;
        en      = 1'b0;
        pc_next = 32'hAAAA_AAA0;
        @(posedge clk);
        #1;
        check_pc(pc, 32'h0000_0000, "4c. Hold at 0 when rst_n released with en=0");

        // ---------------------------------------------------------------------
        // 5. en going back to 1 resumes normal loading
        // ---------------------------------------------------------------------
        @(negedge clk);
        en      = 1'b1;
        pc_next = 32'h0000_0040;
        @(posedge clk);
        #1;
        check_pc(pc, 32'h0000_0040, "5a. Resume loading 0x0000_0040 when en=1");

        @(negedge clk);
        pc_next = 32'h0000_0044;
        @(posedge clk);
        #1;
        check_pc(pc, 32'h0000_0044, "5b. Continue loading 0x0000_0044 when en=1");

        // ---------------------------------------------------------------------
        // 6. Reset in the middle of a run returns the PC to 0
        // ---------------------------------------------------------------------
        @(negedge clk);
        rst_n   = 1'b0;
        en      = 1'b0;
        pc_next = 32'h0000_0048;
        @(posedge clk);
        #1;
        check_pc(pc, 32'h0000_0000, "6. Mid-run reset returns PC to 0");

        $display("PC register test finished: %0d errors.", errors);
        $finish;
    end

endmodule