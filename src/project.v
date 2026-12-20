/*
 * Tiny Tapeout top level for the 2x2 int8 systolic-array matrix multiplier.
 * SPDX-License-Identifier: Apache-2.0
 *
 * Pin map
 *   ui_in[7:0]   in   in_data    input byte (A then B, row-major, int8)
 *   uo_out[7:0]  out  out_data   output byte (C row-major, 4 bytes/element, LSB first)
 *   uio[0]       in   in_valid   input byte valid
 *   uio[1]       in   out_ready  advance to next output byte
 *   uio[2]       out  in_ready   ready to accept input bytes
 *   uio[3]       out  out_valid  output byte valid
 *   uio[4]       out  busy       computing
 *   uio[5]       out  done       results ready (same as out_valid)
 *   uio[7:6]     -    unused (inputs)
 *
 * Top module name includes the GitHub username, as Tiny Tapeout requires.
 */

`default_nettype none

module tt_um_semion2019_systolic (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

    wire in_ready, out_valid, busy, done;

    matmul_top #(.N(2), .DW(8), .AW(32)) u_matmul (
        .clk       (clk),
        .rst_n     (rst_n),
        .in_data   (ui_in),
        .in_valid  (uio_in[0]),
        .in_ready  (in_ready),
        .out_data  (uo_out),
        .out_valid (out_valid),
        .out_ready (uio_in[1]),
        .busy      (busy),
        .done      (done)
    );

    // uio[5:2] are outputs; uio[1:0] and uio[7:6] are inputs.
    assign uio_out = {2'b00, done, busy, out_valid, in_ready, 2'b00};
    assign uio_oe  = 8'b0011_1100;

    // List unused inputs to prevent warnings.
    wire _unused = &{ena, uio_in[7:2], 1'b0};

endmodule

`default_nettype wire
