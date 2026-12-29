// -----------------------------------------------------------------------------
// Module: dmem_rv32i
// Description: Word-organized RV32I data RAM with asynchronous word read,
//   synchronous byte-enabled write (`we` & `be`), optional $readmemh preload,
//   and upper-bit bounds check. Out-of-range reads return 32'h0000_0000 and
//   out-of-range writes are ignored.
// -----------------------------------------------------------------------------

module dmem_rv32i #(
    parameter integer ADDR_BITS = 10,
    parameter         INIT_FILE = ""
) (
    input  wire        clk,
    input  wire        we,
    input  wire [3:0]  be,
    input  wire [31:0] dmem_addr,
    input  wire [31:0] dmem_wdata,
    output wire [31:0] dmem_rdata
);

    localparam integer DEPTH_WORDS = (1 << ADDR_BITS);

    reg [31:0] mem [0:DEPTH_WORDS-1];

    wire [ADDR_BITS-1:0] word_index = dmem_addr[ADDR_BITS+1 : 2];
    wire                 in_range   = (dmem_addr[31 : ADDR_BITS+2] == {(30 - ADDR_BITS){1'b0}});

    integer i;
    initial begin
        for (i = 0; i < DEPTH_WORDS; i = i + 1) begin
            mem[i] = 32'h0000_0000;
        end
        if (INIT_FILE != "") begin
            $readmemh(INIT_FILE, mem);
        end
    end

    // Asynchronous word read (bounds-checked)
    assign dmem_rdata = in_range ? mem[word_index] : 32'h0000_0000;

    // Synchronous byte-enabled write (loads have we=0, misaligned stores have be=0000)
    always @(posedge clk) begin
        if (we && in_range) begin
            if (be[0]) mem[word_index][ 7: 0] <= dmem_wdata[ 7: 0];
            if (be[1]) mem[word_index][15: 8] <= dmem_wdata[15: 8];
            if (be[2]) mem[word_index][23:16] <= dmem_wdata[23:16];
            if (be[3]) mem[word_index][31:24] <= dmem_wdata[31:24];
        end
    end

`ifndef SYNTHESIS
    always @(posedge clk) begin
        if (we && (|be) && !in_range) begin
            $display("WARNING: [dmem_rv32i] Ignored out-of-range store at time %0t: addr=0x%08h (valid: 0x00000000..0x%08h)",
                     $time, dmem_addr, (DEPTH_WORDS * 4) - 1);
        end
    end
`endif

endmodule