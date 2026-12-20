"""Tiny Tapeout pin-level test (run by the template's CI, RTL and gate level).

Drives only the chip pins through test/tb.v, so it also works on the
gate-level netlist, where internal signals are not visible.

  ui_in      input byte          uo_out     output byte
  uio_in[0]  in_valid            uio_out[2] in_ready
  uio_in[1]  out_ready           uio_out[3] out_valid
                                 uio_out[4] busy
                                 uio_out[5] done
"""

import random

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from model import AW, N, from_bytes, matmul_ref, to_bytes

IN_VALID, OUT_READY = 0, 1          # uio_in bits
IN_READY, OUT_VALID, BUSY, DONE = 2, 3, 4, 5  # uio_out bits
STEPS = 3 * N - 2
N_OUT = N * N * AW // 8
TIMEOUT = 1000


def bit(sig, n):
    return (int(sig.value) >> n) & 1


def set_ctrl(dut, in_valid=0, out_ready=0):
    dut.uio_in.value = (in_valid << IN_VALID) | (out_ready << OUT_READY)


async def reset(dut):
    dut._log.info("Start")
    cocotb.start_soon(Clock(dut.clk, 25, unit="ns").start())  # 40 MHz
    dut.ena.value = 1
    dut.ui_in.value = 0
    set_ctrl(dut)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)


async def matmul(dut, a, b, rng=None, stall_prob=0.0):
    """Load A and B, wait for the result, read C. Returns (C, latency in cycles)."""
    data = to_bytes(a, b)
    i = 0
    while i < len(data):
        assert bit(dut.uio_out, IN_READY) == 1, f"in_ready low at byte {i}"
        if rng is not None and rng.random() < stall_prob:
            set_ctrl(dut)
        else:
            dut.ui_in.value = data[i]
            set_ctrl(dut, in_valid=1)
            i += 1
        await FallingEdge(dut.clk)
    set_ctrl(dut)

    for latency in range(TIMEOUT):
        if bit(dut.uio_out, OUT_VALID):
            break
        assert bit(dut.uio_out, IN_READY) == 0, "in_ready high during compute"
        assert bit(dut.uio_out, BUSY) == 1, "busy low during compute"
        await FallingEdge(dut.clk)
    else:
        raise AssertionError("timeout waiting for out_valid")
    assert bit(dut.uio_out, DONE) == 1, "done low while results are ready"

    out = []
    while len(out) < N_OUT:
        assert bit(dut.uio_out, OUT_VALID) == 1, f"out_valid low at byte {len(out)}"
        if rng is not None and rng.random() < stall_prob:
            set_ctrl(dut)
        else:
            out.append(int(dut.uo_out.value))
            set_ctrl(dut, out_ready=1)
        await FallingEdge(dut.clk)
    set_ctrl(dut)
    assert bit(dut.uio_out, IN_READY) == 1, "not ready for new input after reading"
    return from_bytes(out, N, AW), latency


def check(a, b, got):
    want = matmul_ref(a, b)
    assert np.array_equal(got, want), f"\nA=\n{a}\nB=\n{b}\ngot=\n{got}\nwant=\n{want}"


@cocotb.test()
async def test_project(dut):
    await reset(dut)

    assert int(dut.uio_oe.value) == 0b0011_1100, "uio_oe: bits 2-5 outputs, rest inputs"

    dut._log.info("Identity and latency")
    a = (np.arange(N * N) - N * N // 2).astype(np.int8).reshape(N, N)
    got, latency = await matmul(dut, a, np.eye(N, dtype=np.int8))
    check(a, np.eye(N, dtype=np.int8), got)
    assert latency == STEPS + 2, f"latency {latency}, expected {STEPS + 2}"  # clear + input register + 3N-2 steps

    dut._log.info("Extremes")
    lo = np.full((N, N), -128, dtype=np.int8)
    hi = np.full((N, N), 127, dtype=np.int8)
    for x, y in [(lo, lo), (hi, lo)]:
        got, _ = await matmul(dut, x, y)
        check(x, y, got)

    dut._log.info("Random, with input gaps and output stalls")
    rng = np.random.default_rng(5)
    prng = random.Random(5)
    for _ in range(20):
        x = rng.integers(-128, 128, size=(N, N), dtype=np.int8)
        y = rng.integers(-128, 128, size=(N, N), dtype=np.int8)
        got, _ = await matmul(dut, x, y, prng, stall_prob=0.25)
        check(x, y, got)
