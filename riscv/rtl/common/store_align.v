// -----------------------------------------------------------------------------
// Module: store_align
// Description: Purely combinational RV32I store data replicator and byte-enable
//   decoder. Replicates rs2[7:0] / rs2[15:0] across lanes and sets be = 4'b0000
//   for misaligned SH/SW or non-store funct3 codes.
// -----------------------------------------------------------------------------

module store_align (
    input  wire [2:0]  funct3,
    input  wire [1:0]  addr_lsb,
    input  wire [31:0] rs2,
    output reg  [31:0] wdata,
    output reg  [3:0]  be
);

    // Data replication depends only on size (funct3[1:0]), independent of addr_lsb
    always @* begin
        case (funct3[1:0])
            2'b00:   wdata = {4{rs2[7:0]}};   // SB
            2'b01:   wdata = {2{rs2[15:0]}};  // SH
            2'b10:   wdata = rs2;             // SW
            default: wdata = 32'h0000_0000;
        endcase
    end

    // Byte-enable decoder: misaligned SH/SW and invalid funct3 produce 4'b0000
    always @* begin
        case (funct3)
            3'b000: begin // SB
                case (addr_lsb)
                    2'b00:   be = 4'b0001;
                    2'b01:   be = 4'b0010;
                    2'b10:   be = 4'b0100;
                    2'b11:   be = 4'b1000;
                    default: be = 4'b0000;
                endcase
            end

            3'b001: begin // SH (even offsets only)
                case (addr_lsb)
                    2'b00:   be = 4'b0011;
                    2'b10:   be = 4'b1100;
                    default: be = 4'b0000; // Misaligned odd offsets 01 and 11
                endcase
            end

            3'b010: begin // SW (4-byte aligned offset 00 only)
                be = (addr_lsb == 2'b00) ? 4'b1111 : 4'b0000;
            end

            default: be = 4'b0000;
        endcase
    end

endmodule