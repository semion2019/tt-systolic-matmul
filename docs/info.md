<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

A 2×2 grid of processing elements (a systolic array, as in Google's TPU) computes
C = A × B for two 2×2 matrices of signed 8-bit integers. Each processing element
multiplies the values flowing past it, adds the product to its own 32-bit
total, and passes its inputs on to its right and lower neighbours. The control logic delays row i
of A and column j of B by i and j cycles, so A[i][k] and B[k][j] meet in cell
(i, j). After 4 compute cycles every cell holds one element of C.

Because the chip has few pins, matrices move one byte at a time over an 8-bit
valid/ready stream.

## How to test

1. Reset the design (`rst_n` low for a few cycles).
2. **Load:** while `IN_READY` (uio[2]) is high, put a byte on `ui_in` and set
   `IN_VALID` (uio[0]) high for one clock per byte. Send 8 bytes: A row-major,
   then B row-major, as two's-complement int8.
3. **Wait:** `BUSY` (uio[4]) is high for 6 cycles while the array computes.
4. **Read:** when `OUT_VALID` (uio[3]) and `DONE` (uio[5]) go high, read
   `uo_out`, then hold `OUT_READY` (uio[1]) high for one clock to move to the next byte.
   Read 16 bytes: C row-major, 4 bytes per element, least significant byte first.
5. The design then returns to loading.

Example: with A = the identity matrix, C equals B.

## External hardware

None needed beyond the Tiny Tapeout demo board. A microcontroller (such as the
RP2040 on the demo board) can drive the stream pins and check the results.
