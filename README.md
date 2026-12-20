# 2×2 int8 systolic-array matrix multiplier (Tiny Tapeout ready)

A small TPU-style matrix-multiply block: C = A × B for 2×2 matrices of signed
8-bit integers, with 32-bit results. Matrices go in and come out one byte at a
time, to fit Tiny Tapeout's 24 pins.

This repo was created from the Tiny Tapeout
[`ttsky-verilog-template`](https://github.com/TinyTapeout/ttsky-verilog-template)
(SkyWater 130 nm). Its GitHub Actions test the design and build the layout (GDS).

## Files

| File | What it is |
|---|---|
| `src/project.v` | Tiny Tapeout top module `tt_um_semion2019_systolic`: pin mapping; sets N and AW |
| `src/matmul_top.v` | Input buffers, skewed feed, control state machine, byte I/O |
| `src/systolic_array.v` | N×N grid of PEs |
| `src/pe.v` | One processing element: multiply, accumulate, pass A right and B down |
| `src/config.json` | Tiny Tapeout layout settings (template defaults, clock set to 40 MHz) |
| `info.yaml` | Tiny Tapeout project info: pins, tile count, source list |
| `docs/info.md` | Datasheet text: how it works, how to test |
| `test/test.py` | Pin-level test, run by Tiny Tapeout CI (RTL and gate level) |
| `test/tb.v`, `test/Makefile` | Template testbench and make flow, set up for this design |
| `test/test_matmul.py`, `test/test_pe.py` | More detailed cocotb tests on internal modules |
| `test/model.py` | NumPy reference model; reads N and AW from `src/project.v` |
| `test/test_runner.py` | pytest entry point running all of the above |

## How it works

Each PE(i,j) owns one result element C[i][j]. Row i of A enters from the left
and column j of B from the top. The top level delays row i and column j by
i and j cycles (the "skew"), so A[i][k] and B[k][j] meet in PE(i,j) at step
k+i+j. After 3N−2 = 4 steps every PE holds its finished sum. A register stage
between the input selection and the array adds one cycle, which keeps the
selection logic out of the multiply-accumulate timing path. The array size N
is a parameter; the chip uses N = 2 to save tiles (the 4×4 version is drawn below).

```
          B col0  B col1  B col2  B col3
            ↓       ↓       ↓       ↓
A row0 → [PE00]→[PE01]→[PE02]→[PE03]
            ↓       ↓       ↓       ↓
A row1 → [PE10]→[PE11]→[PE12]→[PE13]
            ↓       ↓       ↓       ↓
A row2 → [PE20]→[PE21]→[PE22]→[PE23]
            ↓       ↓       ↓       ↓
A row3 → [PE30]→[PE31]→[PE32]→[PE33]
```

## Pins

| Pin | Dir | Signal | Meaning |
|---|---|---|---|
| `ui_in[7:0]` | in | IN_DATA | Input byte |
| `uo_out[7:0]` | out | OUT_DATA | Current output byte |
| `uio[0]` | in | IN_VALID | Input byte valid; taken on a rising edge when IN_READY is high |
| `uio[1]` | in | OUT_READY | High on a rising edge to advance to the next output byte |
| `uio[2]` | out | IN_READY | High while loading |
| `uio[3]` | out | OUT_VALID | Output byte valid |
| `uio[4]` | out | BUSY | Computing |
| `uio[5]` | out | DONE | Results ready (same as OUT_VALID) |
| `uio[7:6]` | – | – | Unused |

Sequence:

1. **Load** 2N² = 8 bytes: A row-major, then B row-major, as two's-complement int8.
2. **Compute** starts automatically: 1 clear cycle + 3N−1 = 5 compute cycles (6 cycles in total).
3. **Read** 4N² = 16 bytes: C row-major, 4 bytes per element, least significant byte first.
   After the last byte the block is ready to load again.

## Running the tests

One-time setup (already done on this machine):

```bash
brew install icarus-verilog verilator yosys
```

```bash
python3 -m venv .venv && .venv/bin/pip install -r test/requirements.txt
```

Run everything (PE, full multiplier, and the Tiny Tapeout pin-level test):

```bash
.venv/bin/pytest -s
```

Run only the Tiny Tapeout test the same way its CI does:

```bash
cd test && PATH=$PWD/../.venv/bin:$PATH make
```

Dump waveforms to `sim_build/matmul/matmul_top.fst` (GTKWave or Surfer):

```bash
WAVES=1 .venv/bin/pytest -k matmul
```

Lint like the Tiny Tapeout flow:

```bash
cd src && verilator --lint-only -Wall -Wno-DECLFILENAME --top-module tt_um_semion2019_systolic project.v matmul_top.v systolic_array.v pe.v
```

### What the tests check

- **PE:** 2,000 random cycles of inputs, enable and clear against a Python model;
  extreme values such as −128 × −128 for sign extension.
- **Multiplier:** identity; all −128 and all 127 matrices; 200 random multiplications
  back to back; 100 with random input gaps and output back-pressure; reset in the
  middle of loading; latency of 3N cycles.
- **Tiny Tapeout pins:** pin directions, identity and latency, extremes, and 20 random
  multiplications with stalls, using only the chip pins.

The PE, multiplier and pin tests run at the chip size (N = 2); the multiplier
tests also run on the core built at N = 4 (`matmul4`). All pass.

## Size and tile count

A generic Yosys synthesis (`synth`, no standard-cell library) gives:

| Config | Generic cells | Flip-flops | Rough Tiny Tapeout size |
|---|---|---|---|
| N = 2 (chip default) | ~3,200 | 236 | about 2x2 tiles |
| N = 4 | ~11,650 | 972 | about 6x2 tiles |

The tile estimates are rough: they assume typical SkyWater 130 nm cell sizes and
60% placement density. The Tiny Tapeout GDS action reports the real utilisation;
if it fails to fit, raise `tiles`.

Keep AW = 32: 24-bit results synthesise *larger*, because splitting a 3-byte
element into output bytes needs a divide-by-3.

To change the size, edit `.N(2)` in `src/project.v` and `tiles` in `info.yaml`.
The tests follow `project.v` automatically.

## Submitting to Tiny Tapeout

1. Check the [Actions](../../actions) tab: the `test`, `gds` and `docs` workflows
   should pass. The `gds` run reports utilisation and timing; raise `tiles` in
   `info.yaml` if the design does not fit.
2. The `gds` workflow's viewer step publishes to GitHub Pages, which must be
   enabled under Settings → Pages → Source: GitHub Actions
   ([Tiny Tapeout FAQ](https://tinytapeout.com/faq/#my-github-action-is-failing-on-the-pages-part)).
3. Submit the repo on the Tiny Tapeout website for the open SkyWater shuttle.

## Possible extensions

Larger N, a `bfloat16` datapath, accumulating over several input tiles for bigger
matrices, or reading results while the next inputs load.
