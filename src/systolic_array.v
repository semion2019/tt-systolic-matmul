// systolic_array.v - N x N grid of PEs (output stationary).
//
// Row i of A enters PE(i,0) from the left; column j of B enters PE(0,j) from
// the top. The caller must skew the inputs: element A[i][k] is presented on
// row i at step k+i, and B[k][j] on column j at step k+j. Then A[i][k] and
// B[k][j] meet in PE(i,j) at step k+i+j, and after 3N-2 steps PE(i,j) holds
// C[i][j] = sum_k A[i][k] * B[k][j].
//
// Ports are flattened buses (Verilog-2005 has no array ports):
//   a_left[i*DW +: DW]          value entering row i
//   b_top [j*DW +: DW]          value entering column j
//   c_flat[(i*N+j)*AW +: AW]    C[i][j]

`default_nettype none

module systolic_array #(
    parameter N  = 4,
    parameter DW = 8,
    parameter AW = 32
) (
    input  wire            clk,
    input  wire            rst_n,
    input  wire            clear,
    input  wire            en,
    input  wire [N*DW-1:0] a_left,
    input  wire [N*DW-1:0] b_top,
    output wire [N*N*AW-1:0] c_flat
);

    // a_h[i][j]: A value entering PE(i,j) from the left (j = N is the unused right edge).
    // b_v[i][j]: B value entering PE(i,j) from above  (i = N is the unused bottom edge).
    wire [DW-1:0] a_h [0:N-1][0:N];
    wire [DW-1:0] b_v [0:N][0:N-1];

    genvar i, j;
    generate
        for (i = 0; i < N; i = i + 1) begin : g_left
            assign a_h[i][0] = a_left[i*DW +: DW];
        end
        for (j = 0; j < N; j = j + 1) begin : g_top
            assign b_v[0][j] = b_top[j*DW +: DW];
        end

        for (i = 0; i < N; i = i + 1) begin : g_row
            for (j = 0; j < N; j = j + 1) begin : g_col
                pe #(.DW(DW), .AW(AW)) u_pe (
                    .clk   (clk),
                    .rst_n (rst_n),
                    .clear (clear),
                    .en    (en),
                    .a_in  (a_h[i][j]),
                    .b_in  (b_v[i][j]),
                    .a_out (a_h[i][j+1]),
                    .b_out (b_v[i+1][j]),
                    .acc   (c_flat[(i*N+j)*AW +: AW])
                );
            end
        end
    endgenerate

endmodule

`default_nettype wire
