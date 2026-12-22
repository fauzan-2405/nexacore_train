`timescale 1ns / 1ps

module csr_file_rv32i (
    input  wire        clk,
    input  wire        rst_n,       // active-low synchronous reset
    input  wire [11:0] csr_addr,    // read and write CSR address
    output reg  [31:0] csr_rdata,   // asynchronous read (old value)
    input  wire        csr_we,      // write enable (pre-suppressed for rs1/uimm == 0 on set/clear)
    input  wire [31:0] csr_wdata,   // new CSR value computed externally
    input  wire        trap_en,     // ECALL: mepc <= trap_pc, mcause <= trap_cause
    input  wire [31:0] trap_pc,     // faulting PC
    input  wire [31:0] trap_cause,  // trap cause (32'd11 for M-mode ECALL)
    output wire [31:0] mtvec_out,   // direct mtvec output for PC mux
    output wire [31:0] mepc_out     // direct mepc output for PC mux
);

    // Privileged spec CSR addresses
    localparam [11:0] CSR_SATP     = 12'h180;
    localparam [11:0] CSR_MSTATUS  = 12'h300;
    localparam [11:0] CSR_MISA     = 12'h301;
    localparam [11:0] CSR_MEDELEG  = 12'h302;
    localparam [11:0] CSR_MIDELEG  = 12'h303;
    localparam [11:0] CSR_MIE      = 12'h304;
    localparam [11:0] CSR_MTVEC    = 12'h305;
    localparam [11:0] CSR_MSCRATCH = 12'h340;
    localparam [11:0] CSR_MEPC     = 12'h341;
    localparam [11:0] CSR_MCAUSE   = 12'h342;
    localparam [11:0] CSR_PMPCFG0  = 12'h3A0;
    localparam [11:0] CSR_PMPADDR0 = 12'h3B0;
    localparam [11:0] CSR_MHARTID  = 12'hF14;

    // RV32I misa: MXL=1 (bits [31:30] = 2'b01) | 'I' base ISA (bit 8)
    localparam [31:0] MISA_VAL     = 32'h4000_0100;

    reg [31:0] mstatus;
    reg [31:0] mtvec;
    reg [31:0] mscratch;
    reg [31:0] mepc;
    reg [31:0] mcause;

    assign mtvec_out = mtvec;
    assign mepc_out  = mepc;

    // Asynchronous read: outputs the pre-edge (old) CSR value
    always @(*) begin
        case (csr_addr)
            CSR_MSTATUS:  csr_rdata = mstatus;
            CSR_MISA:     csr_rdata = MISA_VAL;
            CSR_MTVEC:    csr_rdata = mtvec;
            CSR_MSCRATCH: csr_rdata = mscratch;
            CSR_MEPC:     csr_rdata = mepc;
            CSR_MCAUSE:   csr_rdata = mcause;
            CSR_MHARTID:  csr_rdata = 32'h0000_0000;
            default:      csr_rdata = 32'h0000_0000;
        endcase
    end

    // Synchronous state update with strict priority: reset > trap_en > csr_we
    always @(posedge clk) begin
        if (!rst_n) begin
            mstatus  <= 32'h0000_0000;
            mtvec    <= 32'h0000_0000;
            mscratch <= 32'h0000_0000;
            mepc     <= 32'h0000_0000;
            mcause   <= 32'h0000_0000;
        end else if (trap_en) begin
            mepc     <= trap_pc;
            mcause   <= trap_cause;
        end else if (csr_we) begin
            case (csr_addr)
                CSR_MSTATUS:  mstatus  <= csr_wdata;
                CSR_MTVEC:    mtvec    <= csr_wdata;
                CSR_MSCRATCH: mscratch <= csr_wdata;
                CSR_MEPC:     mepc     <= csr_wdata;
                CSR_MCAUSE:   mcause   <= csr_wdata;
                default:      ; // read-only, read-as-zero, and unlisted addresses ignore writes
            endcase
        end
    end

endmodule