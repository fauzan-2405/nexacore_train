`timescale 1ns / 1ps

module tb_reg_file;

    reg         clk;
    reg         we;
    reg  [4:0]  rs1_addr;
    reg  [4:0]  rs2_addr;
    reg  [4:0]  rd_addr;
    reg  [31:0] rd_data;
    wire [31:0] rs1_data;
    wire [31:0] rs2_data;

    integer i;
    integer errors;
    reg [31:0] expected;

    reg_file_rv32i dut (
        .clk      (clk),
        .we       (we),
        .rs1_addr (rs1_addr),
        .rs2_addr (rs2_addr),
        .rd_addr  (rd_addr),
        .rd_data  (rd_data),
        .rs1_data (rs1_data),
        .rs2_data (rs2_data)
    );

    // 10 ns clock period (posedge at 5, 15, 25, ...)
    initial clk = 1'b0;
    always #5 clk = ~clk;

    task check_val(
        input [31:0] got,
        input [31:0] exp,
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
        errors   = 0;
        we       = 1'b0;
        rs1_addr = 5'd0;
        rs2_addr = 5'd0;
        rd_addr  = 5'd0;
        rd_data  = 32'h0;

        // 1. Check x0 == 0 immediately before any posedge clk
        #1;
        check_val(rs1_data, 32'h00000000, "t=0 x0 on rs1");
        check_val(rs2_data, 32'h00000000, "t=0 x0 on rs2");

        // 2. Attempt to write non-zero data to x0 (must stay 0)
        @(negedge clk);
        we       = 1'b1;
        rd_addr  = 5'd0;
        rd_data  = 32'hDEADBEEF;
        rs1_addr = 5'd0;
        rs2_addr = 5'd0;
        #1;
        check_val(rs1_data, 32'h00000000, "x0 pre-clock write attempt");
        @(posedge clk);
        #1;
        check_val(rs1_data, 32'h00000000, "x0 post-clock write attempt rs1");
        check_val(rs2_data, 32'h00000000, "x0 post-clock write attempt rs2");

        // 3. Write two registers in consecutive cycles, plus same-cycle read-before-write check
        @(negedge clk);
        we       = 1'b1;
        rd_addr  = 5'd1;
        rd_data  = 32'h11112222;
        rs1_addr = 5'd1;
        #1;
        // Before posedge clk, rs1_data must still show old value (0), NOT 0x11112222
        check_val(rs1_data, 32'h00000000, "x1 old value before posedge");
        @(posedge clk);
        #1;
        check_val(rs1_data, 32'h11112222, "x1 new value after posedge");

        // Consecutive write to x2 while reading x1 on rs1 and x2 on rs2
        @(negedge clk);
        we       = 1'b1;
        rd_addr  = 5'd2;
        rd_data  = 32'h33334444;
        rs1_addr = 5'd1;
        rs2_addr = 5'd2;
        #1;
        check_val(rs1_data, 32'h11112222, "x1 intact during x2 setup");
        check_val(rs2_data, 32'h00000000, "x2 old value before posedge");
        @(posedge clk);
        #1;
        check_val(rs1_data, 32'h11112222, "dual read rs1=x1");
        check_val(rs2_data, 32'h33334444, "dual read rs2=x2");

        // 4. Same-register overwrite: verify rs1 sees 0x11112222 before posedge, new value after
        @(negedge clk);
        we       = 1'b1;
        rd_addr  = 5'd1;
        rd_data  = 32'hAAAA5555;
        rs1_addr = 5'd1;
        #1;
        check_val(rs1_data, 32'h11112222, "x1 overwrite sees old value pre-posedge");
        @(posedge clk);
        #1;
        check_val(rs1_data, 32'hAAAA5555, "x1 overwrite sees new value post-posedge");

        // 5. Write disabled (we = 0): x1 and x2 must NOT change across posedge clk
        @(negedge clk);
        we       = 1'b0;
        rd_addr  = 5'd1;
        rd_data  = 32'hFFFFFFFF;
        @(posedge clk);
        #1;
        rs1_addr = 5'd1;
        rs2_addr = 5'd2;
        #1;
        check_val(rs1_data, 32'hAAAA5555, "we=0 preserves x1");
        check_val(rs2_data, 32'h33334444, "we=0 preserves x2");

        // 6. Full sweep across all 32 registers (0..31)
        for (i = 0; i < 32; i = i + 1) begin
            @(negedge clk);
            we      = 1'b1;
            rd_addr = i[4:0];
            rd_data = 32'hA5A50000 | i;
            @(posedge clk);
        end

        @(negedge clk);
        we = 1'b0;

        for (i = 0; i < 32; i = i + 1) begin
            rs1_addr = i[4:0];
            rs2_addr = 5'd31 - i[4:0];
            #1;
            expected = (i == 0) ? 32'h00000000 : (32'hA5A50000 | i);
            check_val(rs1_data, expected, "sweep rs1");

            expected = ((31 - i) == 0) ? 32'h00000000 : (32'hA5A50000 | (31 - i));
            check_val(rs2_data, expected, "sweep rs2");
        end

        $display("Register file test finished: %0d errors.", errors);
        $finish;
    end

endmodule