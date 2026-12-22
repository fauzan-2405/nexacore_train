`timescale 1ns / 1ps

module csr_alu_rv32i (
    input  wire        csr_en,     // 1 when instruction is a Zicsr operation
    input  wire [2:0]  funct3,     // instr[14:12]
    input  wire [4:0]  rs1_addr,   // instr[19:15] (rs1 index or 5-bit unsigned zimm)
    input  wire [31:0] rs1_data,   // register file rs1 read value
    input  wire [31:0] csr_rdata,  // current (old) CSR value from csr_file
    output reg         csr_we,     // write enable to csr_file
    output reg  [31:0] csr_wdata   // new value to write into csr_file
);

    wire [31:0] uimm_ext = {27'd0, rs1_addr};
    wire [31:0] src      = funct3[2] ? uimm_ext : rs1_data;

    always @(*) begin
        csr_we    = 1'b0;
        csr_wdata = 32'h0000_0000;

        case (funct3)
            3'b001, // CSRRW
            3'b101: // CSRRWI
            begin
                csr_we    = csr_en;
                csr_wdata = src;
            end

            3'b010, // CSRRS
            3'b110: // CSRRSI
            begin
                csr_we    = csr_en && (rs1_addr != 5'd0);
                csr_wdata = csr_rdata | src;
            end

            3'b011, // CSRRC
            3'b111: // CSRRCI
            begin
                csr_we    = csr_en && (rs1_addr != 5'd0);
                csr_wdata = csr_rdata & ~src;
            end

            default: begin
                csr_we    = 1'b0;
                csr_wdata = 32'h0000_0000;
            end
        endcase
    end

endmodule