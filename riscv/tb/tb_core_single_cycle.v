`timescale 1ns / 1ps

module tb_core_single_cycle #(
    parameter         INIT_FILE      = "prog.mem",
    parameter         DMEM_INIT_FILE = "prog.mem",
    parameter integer IMEM_ADDR_BITS = 12,
    parameter integer DMEM_ADDR_BITS = 12,
    parameter integer MAX_CYCLES     = 5000
);

    reg         clk;
    reg         rst_n;

    wire [31:0] retire_pc;
    wire [31:0] retire_instr;
    wire [4:0]  retire_rd;
    wire [31:0] retire_rd_value;
    wire [31:0] retire_next_pc;
    wire        retire_mem_we;
    wire [31:0] retire_mem_addr;
    wire [31:0] retire_mem_data;

    reg  [31:0]      tohost_addr;
    reg  [8*128-1:0] trace_path;

    integer     trace_fd;
    integer     cycles;
    reg         stopped;
    reg         tohost_hit;
    reg  [31:0] tohost_data;

    core_single_cycle #(
        .INIT_FILE      (INIT_FILE),
        .DMEM_INIT_FILE (DMEM_INIT_FILE),
        .IMEM_ADDR_BITS (IMEM_ADDR_BITS),
        .DMEM_ADDR_BITS (DMEM_ADDR_BITS),
        .RESET_PC       (32'h0000_0000)
    ) dut (
        .clk             (clk),
        .rst_n           (rst_n),
        .retire_pc       (retire_pc),
        .retire_instr    (retire_instr),
        .retire_rd       (retire_rd),
        .retire_rd_value (retire_rd_value),
        .retire_next_pc  (retire_next_pc),
        .retire_mem_we   (retire_mem_we),
        .retire_mem_addr (retire_mem_addr),
        .retire_mem_data (retire_mem_data)
    );

    // 10 ns clock period (posedge at 5, 15, 25...; negedge at 10, 20, 30...)
    initial clk = 1'b0;
    always #5 clk = ~clk;

    initial begin
        if (!$value$plusargs("TOHOST=%h", tohost_addr)) tohost_addr = 32'h0;
        if (!$value$plusargs("TRACE=%s",  trace_path))  trace_path  = "rtl_retire.log";

        trace_fd = $fopen(trace_path, "w");
        if (trace_fd == 0) begin
            $display("FATAL: Could not open trace output file '%0s' (ensure parent folder exists).", trace_path);
            $finish;
        end

        // Write aligned column headers (prefixed with '#' so compare_retire.py skips them)
        $fdisplay(trace_fd, "# pc     instr    rd rd_value next_pc  mem_we mem_addr mem_data");
        $fdisplay(trace_fd, "# ------ -------- -- -------- -------- ------ -------- --------");

        // Hold reset across 3 rising clock edges, then release synchronously
        rst_n       = 1'b0;
        cycles      = 0;
        stopped     = 1'b0;
        tohost_hit  = 1'b0;
        tohost_data = 32'h0000_0000;

        repeat (3) @(posedge clk);
        rst_n <= 1'b1;

        // Sample retire port on falling edge while rst_n is high
        while (!stopped && (cycles < MAX_CYCLES)) begin
            @(negedge clk);
            if (rst_n === 1'b1) begin
                if ((cycles == 0) && (retire_pc === 32'h0000_0000) && (retire_instr === 32'h0000_0000)) begin
                    $display("WARNING: [tb_core_single_cycle] First instruction at PC=0 is 0x00000000 (program file '%0s' may not be loaded).",
                             INIT_FILE);
                end

                $fdisplay(trace_fd, "%08h %08h %02h %08h %08h %01h      %08h %08h",
                          retire_pc,
                          retire_instr,
                          retire_rd,
                          retire_rd_value,
                          retire_next_pc,
                          retire_mem_we,
                          retire_mem_addr,
                          retire_mem_data);

                cycles = cycles + 1;

                if ((tohost_addr != 32'h0000_0000) &&
                    (retire_mem_we === 1'b1) &&
                    (retire_mem_addr === tohost_addr)) begin
                    tohost_hit  = 1'b1;
                    tohost_data = retire_mem_data;
                    stopped     = 1'b1;
                end else if (retire_next_pc === 32'h0000_0000) begin
                    stopped = 1'b1;
                end
            end
        end

        // Allow the final retired instruction to commit at posedge clk before exiting
        @(posedge clk);
        #1;
        $fclose(trace_fd);

        if (!stopped) begin
            $error("Core did not halt within MAX_CYCLES=%0d (last PC=0x%08h).", MAX_CYCLES, retire_pc);
        end else if (tohost_hit) begin
            if (tohost_data === 32'd1) begin
                $display("PASS: retired %0d instructions (tohost 0x%08h = 0x%08h) -> '%0s'.",
                         cycles, tohost_addr, tohost_data, trace_path);
            end else begin
                $display("FAIL (test %0d): retired %0d instructions (tohost 0x%08h = 0x%08h) -> '%0s'.",
                         (tohost_data >> 1), cycles, tohost_addr, tohost_data, trace_path);
            end
        end else begin
            $display("Single-cycle core finished: %0d instructions retired -> '%0s'.",
                     cycles, trace_path);
        end

        $finish;
    end

endmodule