// -----------------------------------------------------------------------------
// Module: branch_cmp_rv32i
// Description: Purely combinational RV32I branch comparator.
//   Evaluates the six RV32I branch conditions (BEQ, BNE, BLT, BGE, BLTU, BGEU)
//   gated by `branch_en`. Contains no PC target adder logic so it can be reused
//   cleanly across single-cycle and pipelined datapaths.
// -----------------------------------------------------------------------------

module branch_cmp_rv32i (
    input  wire [31:0] rs1,
    input  wire [31:0] rs2,
    input  wire [2:0]  funct3,
    input  wire        branch_en,
    output reg         taken
);

    localparam [2:0] BR_BEQ  = 3'b000,
                     BR_BNE  = 3'b001,
                     BR_BLT  = 3'b100,
                     BR_BGE  = 3'b101,
                     BR_BLTU = 3'b110,
                     BR_BGEU = 3'b111;

    reg cond;

    always @* begin
        case (funct3)
            BR_BEQ:  cond = (rs1 == rs2);
            BR_BNE:  cond = (rs1 != rs2);
            
            BR_BLT:  cond = ($signed(rs1) <  $signed(rs2)); // Real
            //BR_BLT:  cond = ((rs1) < (rs2)); // Deliberate bug
            
            BR_BGE:  cond = ($signed(rs1) >= $signed(rs2));
            BR_BLTU: cond = (rs1 <  rs2);
            BR_BGEU: cond = (rs1 >= rs2);
            default: cond = 1'b0;  // Unassigned funct3 codes 010 and 011
        endcase

        //taken = branch_en & cond;   // Real
        taken = cond;   // Deliberate bug
    end

endmodule