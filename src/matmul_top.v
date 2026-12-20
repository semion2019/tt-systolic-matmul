// matmul_top.v - NxN int8 matrix multiplier (default 4x4) with a byte-wide stream interface.
//
// Narrow I/O on purpose: a shuttle such as Tiny Tapeout gives only ~24 pins,
// so matrices go in and out one byte at a time.
//
// Protocol
//   1. LOAD:    send 2*N*N bytes with in_valid=1, one per cycle when in_ready=1:
//               A row-major (A[0][0], A[0][1], ...), then B row-major.
//               Values are signed int8 (two's complement).
//   2. COMPUTE: starts automatically after the last byte; takes one clear
//               cycle plus 3N-1 compute cycles (3N-2 array steps plus one for
//               the input register stage). in_ready is low meanwhile.
//   3. READ:    out_valid=1; out_data is the current byte. Pulse out_ready
//               to advance. C is sent row-major, each element as AW/8 bytes,
//               least significant byte first. After the last byte the block
//               returns to LOAD. `done` is high throughout READ.

`default_nettype none

module matmul_top #(
    parameter N  = 4,
    parameter DW = 8,
    parameter AW = 32
) (
    input  wire       clk,
    input  wire       rst_n,
    // input byte stream
    input  wire [7:0] in_data,
    input  wire       in_valid,
    output wire       in_ready,
    // output byte stream
    output wire [7:0] out_data,
    output wire       out_valid,
    input  wire       out_ready,
    // status
    output wire       busy,
    output wire       done
);

    localparam NN        = N * N;
    localparam N_IN      = 2 * NN;          // bytes to load
    localparam BPE       = AW / 8;          // bytes per result element
    localparam N_OUT     = NN * BPE;        // bytes to read
    localparam STEPS     = 3 * N - 2;       // array steps
    localparam CYCLES    = STEPS + 1;       // compute cycles, incl. input register stage
    localparam IW        = (NN > 1) ? $clog2(NN) : 1;  // matrix memory index width

    localparam S_LOAD    = 2'd0;
    localparam S_CLEAR   = 2'd1;
    localparam S_COMPUTE = 2'd2;
    localparam S_READ    = 2'd3;

    reg [1:0] state;
    reg [7:0] cnt;                          // byte / step counter

    reg [DW-1:0] a_mem [0:NN-1];
    reg [DW-1:0] b_mem [0:NN-1];

    // ------------------------------------------------------------------
    // Skewed feed into the array.
    // At step t, row i gets A[i][t-i] and column j gets B[t-j][j];
    // out-of-range positions get zero, which adds nothing to the sums.
    //
    // The selected values pass through a register stage (a_left_q, b_top_q)
    // before entering the array, so the selection logic and the PE
    // multiply-accumulate sit in different clock cycles. Every row and
    // column is delayed by the same one cycle, so the skew is unchanged.
    // ------------------------------------------------------------------
    reg [N*DW-1:0] a_left;                  // selected this cycle (combinational)
    reg [N*DW-1:0] b_top;
    reg [N*DW-1:0] a_left_q;                // registered, feeds the array
    reg [N*DW-1:0] b_top_q;
    wire [31:0] step = {24'd0, cnt};        // cnt widened for comparisons
    integer r, k;

    always @* begin
        a_left = {N*DW{1'b0}};
        b_top  = {N*DW{1'b0}};
        if (state == S_COMPUTE) begin
            // Row/column r takes element k when step == r + k.
            for (r = 0; r < N; r = r + 1) begin
                for (k = 0; k < N; k = k + 1) begin
                    if (step == r + k) begin
                        a_left[r*DW +: DW] = a_mem[r*N + k];  // A[r][k]
                        b_top [r*DW +: DW] = b_mem[k*N + r];  // B[k][r]  (r = column here)
                    end
                end
            end
        end
    end

    wire [NN*AW-1:0] c_flat;

    systolic_array #(.N(N), .DW(DW), .AW(AW)) u_array (
        .clk    (clk),
        .rst_n  (rst_n),
        .clear  (state == S_CLEAR),
        .en     (state == S_COMPUTE),
        .a_left (a_left_q),
        .b_top  (b_top_q),
        .c_flat (c_flat)
    );

    // ------------------------------------------------------------------
    // Control
    // ------------------------------------------------------------------
    assign in_ready  = (state == S_LOAD);
    assign out_valid = (state == S_READ);
    assign done      = (state == S_READ);
    assign busy      = (state == S_CLEAR) || (state == S_COMPUTE);

    // Output byte: element cnt/BPE, byte cnt%BPE (little endian).
    wire [AW-1:0] c_elem = c_flat[(cnt / BPE) * AW +: AW];
    assign out_data = c_elem[(cnt % BPE) * 8 +: 8];

    // B position while loading; only the low IW bits are used.
    /* verilator lint_off UNUSEDSIGNAL */
    wire [31:0] b_idx = step - NN;
    /* verilator lint_on UNUSEDSIGNAL */

    // Input register stage. Zeroed in CLEAR, so the array's first compute
    // cycle sees zeros; a_left/b_top are zero outside COMPUTE anyway.
    always @(posedge clk) begin
        if (!rst_n || state == S_CLEAR) begin
            a_left_q <= {N*DW{1'b0}};
            b_top_q  <= {N*DW{1'b0}};
        end else begin
            a_left_q <= a_left;
            b_top_q  <= b_top;
        end
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            state <= S_LOAD;
            cnt   <= 8'd0;
        end else begin
            case (state)
                S_LOAD: if (in_valid) begin
                    if (step < NN) a_mem[cnt[IW-1:0]]   <= in_data[DW-1:0];
                    else          b_mem[b_idx[IW-1:0]] <= in_data[DW-1:0];
                    if (step == N_IN - 1) begin
                        cnt   <= 8'd0;
                        state <= S_CLEAR;
                    end else begin
                        cnt <= cnt + 8'd1;
                    end
                end

                S_CLEAR: state <= S_COMPUTE;

                S_COMPUTE: begin
                    if (step == CYCLES - 1) begin
                        cnt   <= 8'd0;
                        state <= S_READ;
                    end else begin
                        cnt <= cnt + 8'd1;
                    end
                end

                S_READ: if (out_ready) begin
                    if (step == N_OUT - 1) begin
                        cnt   <= 8'd0;
                        state <= S_LOAD;
                    end else begin
                        cnt <= cnt + 8'd1;
                    end
                end
            endcase
        end
    end

endmodule

`default_nettype wire
