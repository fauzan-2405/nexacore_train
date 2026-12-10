// -----------------------------------------------------------------------------
// Module: load_extend
// Description: Purely combinational RV32I load lane selector and sign/zero
//   extender. Uses funct3[1:0] for size and funct3[2] as the unsigned flag.
//   Valid byte offsets (`addr_lsb = addr[1:0]`):
//     - LB / LBU (size=00): 00->[7:0], 01->[15:8], 10->[23:16], 11->[31:24]
//     - LH / LHU (size=01): 00->[15:0], 10->[31:16] (01, 11 misaligned -> 0)
//     - LW       (size=10): 00->[31:0]              (01, 10, 11 misaligned -> 0)
// -----------------------------------------------------------------------------

module load_extend (
    input  wire [2:0]  funct3,
    input  wire [1:0]  addr_lsb,
    input  wire [31:0] rdata_in,
    output reg  [31:0] rdata_out
);

    wire [1:0] size        = funct3[1:0];
    wire       is_unsigned = funct3[2];
    wire       misaligned  = ((size == 2'b01) && addr_lsb[0]) ||
                             ((size == 2'b10) && (addr_lsb != 2'b00));

    reg  [7:0]  sel_byte;
    wire [15:0] sel_half = addr_lsb[1] ? rdata_in[31:16] : rdata_in[15:0];

    wire byte_fill = is_unsigned ? 1'b0 : sel_byte[7];
    wire half_fill = is_unsigned ? 1'b0 : sel_half[15];

    always @* begin
        case (addr_lsb)
            2'b00:   sel_byte = rdata_in[ 7: 0];
            2'b01:   sel_byte = rdata_in[15: 8];
            2'b10:   sel_byte = rdata_in[23:16];
            2'b11:   sel_byte = rdata_in[31:24];
            default: sel_byte = 8'h00;
        endcase

        if (misaligned) begin
            rdata_out = 32'h0000_0000;
        end else begin
            case (size)
                2'b00:   rdata_out = {{24{byte_fill}}, sel_byte};          // LB / LBU
                2'b01:   rdata_out = {{16{half_fill}}, sel_half};          // LH / LHU
                2'b10:   rdata_out = is_unsigned ? 32'h0000_0000 : rdata_in; // LW (110 invalid in RV32I)
                default: rdata_out = 32'h0000_0000;
            endcase
        end
    end

endmodule