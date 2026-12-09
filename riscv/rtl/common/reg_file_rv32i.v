// -----------------------------------------------------------------------------
// Module: reg_file_rv32i
// Description: 32x32-bit RV32I register file with 2 asynchronous (combinational)
//   read ports and 1 synchronous write port.
//
// Design Notes:
//   - x0 Hardwiring: Writes to address 0 are ignored, and reads from address 0
//     are combinationally muxed to 32'b0 (guaranteeing x0 == 0 even at t=0).
//   - No Internal Write-Through Bypass: During a cycle where `we == 1` and
//     `rd_addr == rs1_addr`, `rs1_data` outputs the OLD stored value until the
//     rising edge of `clk`. An internal combinational bypass would create a
//     combinational feedback loop through the ALU in a single-cycle datapath
//     (e.g., `addi x1, x1, 1`).
// -----------------------------------------------------------------------------

module reg_file_rv32i (
    input  wire        clk,
    input  wire        we,
    input  wire [4:0]  rs1_addr,
    input  wire [4:0]  rs2_addr,
    input  wire [4:0]  rd_addr,
    input  wire [31:0] rd_data,
    output wire [31:0] rs1_data,
    output wire [31:0] rs2_data
);

    reg [31:0] regs [0:31];

    // Initialize registers to 0 for clean simulation startup (matches ISS.__init__)
    // SIMULATION ONLY
    `ifndef SYNTHESIS
    integer idx;
    initial begin
        for (idx = 0; idx < 32; idx = idx + 1) begin
            regs[idx] = 32'b0;
        end
    end
    `endif

    // Synchronous write port (writes to x0 are discarded)
    always @(posedge clk) begin
        if (we && (rd_addr != 5'd0)) begin    // Real
        //if (we) begin      // Deliberate bug
            regs[rd_addr] <= rd_data;
        end
    end

    // Dual combinational read ports with hardwired x0 == 0
    assign rs1_data = (rs1_addr == 5'd0) ? 32'b0 : regs[rs1_addr];    // Real
    //assign rs1_data = regs[rs1_addr];      // Deliberate bug

    assign rs2_data = (rs2_addr == 5'd0) ? 32'b0 : regs[rs2_addr];      // Real
    //assign rs2_data = regs[rs2_addr];      // Deliberate bug

endmodule