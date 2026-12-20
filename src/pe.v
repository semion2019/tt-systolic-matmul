// pe.v - one processing element (PE) of an output-stationary systolic array.
//
// Every enabled clock cycle the PE:
//   * multiplies the signed A and B values arriving from its left and top neighbours,
//   * adds the product to its own accumulator (this PE's element of C),
//   * passes A to the right and B downward through registers.
//
// `clear` zeroes the accumulator and the pass-through registers, so a new
// matrix multiplication starts from a clean array.

`default_nettype none

module pe #(
    parameter DW = 8,   // input width (signed int8)
    parameter AW = 32   // accumulator width
) (
    input  wire                 clk,
    input  wire                 rst_n,   // active-low synchronous reset
    input  wire                 clear,   // zero accumulator and pipeline registers
    input  wire                 en,      // advance one step
    input  wire signed [DW-1:0] a_in,    // from the left neighbour
    input  wire signed [DW-1:0] b_in,    // from the neighbour above
    output reg  signed [DW-1:0] a_out,   // to the right neighbour
    output reg  signed [DW-1:0] b_out,   // to the neighbour below
    output reg  signed [AW-1:0] acc      // this PE's result
);

    wire signed [2*DW-1:0] product = a_in * b_in;

    always @(posedge clk) begin
        if (!rst_n || clear) begin
            a_out <= {DW{1'b0}};
            b_out <= {DW{1'b0}};
            acc   <= {AW{1'b0}};
        end else if (en) begin
            a_out <= a_in;
            b_out <= b_in;
            // Sign-extend the product to the accumulator width before adding.
            acc   <= acc + {{(AW-2*DW){product[2*DW-1]}}, product};
        end
    end

endmodule

`default_nettype wire
