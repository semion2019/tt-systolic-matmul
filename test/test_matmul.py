"""cocotb tests for the full NxN matrix multiplier (matmul_top.v), checked against NumPy."""

import random

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge

from model import AW, N, from_bytes, matmul_ref, to_bytes

STEPS = 3 * N - 2
TIMEOUT = 1000


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    dut.in_data.value = 0
    dut.in_valid.value = 0
    dut.out_ready.value = 0
    for _ in range(2):
        await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)


async def send(dut, data, rng=None, gap_prob=0.0):
    """Drive the input stream on falling edges; optionally insert idle cycles."""
    i = 0
    while i < len(data):
        assert dut.in_ready.value == 1, f"in_ready low while loading byte {i}"
        if rng is not None and rng.random() < gap_prob:
            dut.in_valid.value = 0
        else:
            dut.in_data.value = data[i]
            dut.in_valid.value = 1
            i += 1
        await FallingEdge(dut.clk)
    dut.in_valid.value = 0


async def wait_done(dut):
    """Return the number of cycles from the end of loading until results are ready."""
    for cycles in range(TIMEOUT):
        if dut.out_valid.value == 1:
            return cycles
        assert dut.in_ready.value == 0, "in_ready high during compute"
        await FallingEdge(dut.clk)
    raise AssertionError("timeout waiting for done")


async def receive(dut, n_bytes, rng=None, stall_prob=0.0):
    """Read the output stream; optionally hold out_ready low to test back-pressure."""
    data = []
    while len(data) < n_bytes:
        assert dut.out_valid.value == 1, f"out_valid low at byte {len(data)}"
        if rng is not None and rng.random() < stall_prob:
            dut.out_ready.value = 0
        else:
            data.append(int(dut.out_data.value))
            dut.out_ready.value = 1
        await FallingEdge(dut.clk)
    dut.out_ready.value = 0
    return data


async def run_matmul(dut, a, b, rng=None, gap_prob=0.0, stall_prob=0.0):
    await send(dut, to_bytes(a, b), rng, gap_prob)
    cycles = await wait_done(dut)
    got = from_bytes(await receive(dut, N * N * AW // 8, rng, stall_prob))
    want = matmul_ref(a, b)
    assert np.array_equal(got, want), f"\nA=\n{a}\nB=\n{b}\ngot=\n{got}\nwant=\n{want}"
    assert dut.in_ready.value == 1, "did not return to LOAD after reading"
    return cycles


@cocotb.test()
async def test_identity(dut):
    """A @ I == A."""
    await setup(dut)
    a = (np.arange(N * N) - N * N // 2).astype(np.int8).reshape(N, N)
    cycles = await run_matmul(dut, a, np.eye(N, dtype=np.int8))
    # One clear cycle, one input-register cycle, then 3N-2 array steps.
    assert cycles == STEPS + 2, f"latency {cycles}, expected {STEPS + 2}"
    dut._log.info("latency from last input byte to results: %d cycles", cycles)


@cocotb.test()
async def test_extremes(dut):
    """All -128, all 127, and mixed: largest magnitudes and sign handling."""
    await setup(dut)
    lo = np.full((N, N), -128, dtype=np.int8)
    hi = np.full((N, N), 127, dtype=np.int8)
    for a, b in [(lo, lo), (hi, hi), (lo, hi), (hi, lo)]:
        await run_matmul(dut, a, b)


@cocotb.test()
async def test_random_back_to_back(dut):
    """200 random multiplications in a row, no idle cycles."""
    await setup(dut)
    rng = np.random.default_rng(2)
    for _ in range(200):
        a = rng.integers(-128, 128, size=(N, N), dtype=np.int8)
        b = rng.integers(-128, 128, size=(N, N), dtype=np.int8)
        await run_matmul(dut, a, b)


@cocotb.test()
async def test_random_with_stalls(dut):
    """Random input gaps and output back-pressure must not change results."""
    await setup(dut)
    rng = np.random.default_rng(3)
    prng = random.Random(3)
    for _ in range(100):
        a = rng.integers(-128, 128, size=(N, N), dtype=np.int8)
        b = rng.integers(-128, 128, size=(N, N), dtype=np.int8)
        await run_matmul(dut, a, b, prng, gap_prob=0.3, stall_prob=0.3)


@cocotb.test()
async def test_reset_mid_load(dut):
    """Reset during loading discards the partial input; the next run is still correct."""
    await setup(dut)
    rng = np.random.default_rng(4)
    a = rng.integers(-128, 128, size=(N, N), dtype=np.int8)
    b = rng.integers(-128, 128, size=(N, N), dtype=np.int8)
    await send(dut, to_bytes(a, b)[:10])
    dut.rst_n.value = 0
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)
    await run_matmul(dut, a, b)
