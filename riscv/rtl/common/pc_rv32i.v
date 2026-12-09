// -----------------------------------------------------------------------------
// Module: pc_rv32i
// Description: 32-bit Program Counter (PC) register with synchronous active-low
//   reset (`rst_n`) and stall/enable gating (`en`).
//   Contains no PC+4 adder or next-PC muxing so it can be shared unchanged
//   between single-cycle and pipelined (IF-stallable) cores.
// -----------------------------------------------------------------------------

module pc_rv32i #(
    parameter [31:0] RESET_PC = 32'h0000_0000
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        en,
    input  wire [31:0] pc_next,
    output reg  [31:0] pc
);

    always @(posedge clk) begin
        if (!rst_n) begin
            pc <= RESET_PC;
        end else if (en) begin    // Real
        //end else begin  // Deliberate bug
            pc <= pc_next;
        end
    end

endmodule