module alu_rv32i (
    input  wire [31:0] a,
    input  wire [31:0] b,
    input  wire [3:0]  alu_op,
    output reg  [31:0] result
);

    // 4-bit ALU operation codes: {funct7[5], funct3[2:0]}
    localparam [3:0] ALU_ADD  = 4'h0,
                     ALU_SUB  = 4'h8,
                     ALU_SLL  = 4'h1,
                     ALU_SLT  = 4'h2,
                     ALU_SLTU = 4'h3,
                     ALU_XOR  = 4'h4,
                     ALU_SRL  = 4'h5,
                     ALU_SRA  = 4'hD,
                     ALU_OR   = 4'h6,
                     ALU_AND  = 4'h7;

    always @* begin
        case (alu_op)
            ALU_ADD:  result = a + b;
            ALU_SUB:  result = a - b;
            
            ALU_SLL:  result = a << b[4:0]; // Real one
            //ALU_SLL:  result = a << b; // Deliberate bug
            
            ALU_SLT:  result = ($signed(a) < $signed(b)) ? 32'd1 : 32'd0;   // Real one
            //ALU_SLT:  result = (a < b) ? 32'd1 : 32'd0;   // Deliberate bug
            
            ALU_SLTU: result = (a < b) ? 32'd1 : 32'd0;
            ALU_XOR:  result = a ^ b;
            
            ALU_SRL:  result = a >> b[4:0]; // Real one
            //ALU_SRL:  result = $signed(a) >>> b[4:0]; // Deliberate bug
            
            ALU_SRA:  result = $signed(a) >>> b[4:0]; // Real one
            //ALU_SRA:  result = a >>> b[4:0];   // Deliberate bug
            // ALU_SRA:  result = a >>> b[4:0];   // Deliberate bug
            
            ALU_OR:   result = a | b;
            ALU_AND:  result = a & b;
            default:  result = 32'b0;
        endcase
    end

endmodule