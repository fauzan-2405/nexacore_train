`timescale 1ns / 1ps

module tb_store_align;

    reg  [2:0]  funct3;
    reg  [1:0]  addr_lsb;
    reg  [31:0] rs2;
    wire [31:0] wdata;
    wire [3:0]  be;

    integer fn, off, errors;
    reg [3:0]  exp_be;
    reg [31:0] exp_wdata;

    store_align dut (
        .funct3   (funct3),
        .addr_lsb (addr_lsb),
        .rs2      (rs2),
        .wdata    (wdata),
        .be       (be)
    );

    initial begin
        errors = 0;
        rs2    = 32'h1234_567A;

        for (fn = 0; fn < 8; fn = fn + 1) begin
            for (off = 0; off < 4; off = off + 1) begin
                funct3   = fn[2:0];
                addr_lsb = off[1:0];
                #1;

                // Expected replicated wdata
                case (fn[1:0])
                    2'b00:   exp_wdata = 32'h7A7A_7A7A;
                    2'b01:   exp_wdata = 32'h567A_567A;
                    2'b10:   exp_wdata = 32'h1234_567A;
                    default: exp_wdata = 32'h0000_0000;
                endcase

                // Expected 4-bit byte enable
                case (fn[2:0])
                    3'b000:  exp_be = (4'b0001 << off);
                    3'b001:  exp_be = (off == 0) ? 4'b0011 : ((off == 2) ? 4'b1100 : 4'b0000);
                    3'b010:  exp_be = (off == 0) ? 4'b1111 : 4'b0000;
                    default: exp_be = 4'b0000;
                endcase

                if (be !== exp_be || wdata !== exp_wdata) begin
                    $error("funct3=%b addr_lsb=%b: got (be=%b, wdata=%h), exp (be=%b, wdata=%h)",
                           funct3, addr_lsb, be, wdata, exp_be, exp_wdata);
                    errors = errors + 1;
                end
            end
        end

        $display("store_align test finished: 32 combinations checked, %0d errors.", errors);
        $finish;
    end

endmodule