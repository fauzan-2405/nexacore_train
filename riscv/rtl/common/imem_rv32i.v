// -----------------------------------------------------------------------------
// Module: imem_rv32i
// Description: Combinational (asynchronous-read) RV32I instruction memory.
//   - Byte-addressed via `imem_addr[31:0]`; word-indexed via
//     `imem_addr[ADDR_BITS+1:2]` (ignoring byte offset bits [1:0]).
//   - Bounds-checked via `imem_addr[31:ADDR_BITS+2] == 0` so out-of-range PCs
//     do not alias back into low memory.
//   - Both unwritten in-range slots and out-of-range addresses return
//     `32'h0000_0000` (defined illegal instruction in RISC-V; safe zero-control
//     NOP in RTL and raises NotImplementedError in ISS).
// -----------------------------------------------------------------------------

module imem_rv32i #(
    parameter integer ADDR_BITS = 10,
    parameter         INIT_FILE = "imemory_rv32i.mem"
) (
    input  wire [31:0] imem_addr,
    output wire [31:0] imem_rdata
);

    localparam integer DEPTH_WORDS = (1 << ADDR_BITS);

    reg [31:0] mem [0:DEPTH_WORDS-1];

    wire [ADDR_BITS-1:0] word_index = imem_addr[ADDR_BITS+1 : 2];
    wire                 in_range   = (imem_addr[31 : ADDR_BITS+2] == { (30 - ADDR_BITS){1'b0} });

    assign imem_rdata = in_range ? mem[word_index] : 32'h0000_0000;

`ifndef SYNTHESIS
    integer i;
    initial begin
        for (i = 0; i < DEPTH_WORDS; i = i + 1) begin
            mem[i] = 32'h0000_0000;
        end
        if (INIT_FILE != "") begin
            $readmemh(INIT_FILE, mem);
        end
    end

    always @(imem_addr) begin
        if ($time > 0 && (^imem_addr !== 1'bx) && !in_range) begin
            $display("WARNING: [imem_rv32i] Out-of-range instruction fetch at time %0t: imem_addr=0x%08h (valid byte range: 0x00000000..0x%08h)",
                     $time, imem_addr, (DEPTH_WORDS * 4) - 1);
        end
    end
`endif

endmodule