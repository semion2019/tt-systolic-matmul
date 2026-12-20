"""cocotb tests for a single processing element (pe.v)."""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge


def s8(x: int) -> int:
    return x & 0xFF


async def reset(dut):
    dut.rst_n.value = 0
    dut.clear.value = 0
    dut.en.value = 0
    dut.a_in.value = 0
    dut.b_in.value = 0
    for _ in range(2):
        await FallingEdge(dut.clk)
    dut.rst_n.value = 1


@cocotb.test()
async def test_pe_random(dut):
    """Random a/b/en/clear sequence; check accumulator and pass-through each cycle."""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset(dut)
    await FallingEdge(dut.clk)

    rng = random.Random(1)
    acc = a_out = b_out = 0
    for cycle in range(2000):
        # Drive on the falling edge; the rising edge in between captures it.
        a = rng.randint(-128, 127)
        b = rng.randint(-128, 127)
        en = rng.random() < 0.8
        clear = rng.random() < 0.05
        dut.a_in.value = s8(a)
        dut.b_in.value = s8(b)
        dut.en.value = int(en)
        dut.clear.value = int(clear)

        await FallingEdge(dut.clk)

        if clear:
            acc = a_out = b_out = 0
        elif en:
            acc += a * b
            a_out, b_out = a, b

        assert dut.acc.value.to_signed() == acc, f"cycle {cycle}: acc"
        assert dut.a_out.value.to_signed() == a_out, f"cycle {cycle}: a_out"
        assert dut.b_out.value.to_signed() == b_out, f"cycle {cycle}: b_out"


@cocotb.test()
async def test_pe_extremes(dut):
    """-128 * -128 repeatedly: largest positive product, checks sign extension."""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset(dut)
    await FallingEdge(dut.clk)

    for a, b in [(-128, -128), (-128, 127), (127, 127), (-1, 1)]:
        dut.clear.value = 1
        dut.en.value = 0
        await FallingEdge(dut.clk)
        dut.clear.value = 0
        dut.en.value = 1
        dut.a_in.value = s8(a)
        dut.b_in.value = s8(b)
        for _ in range(4):
            await FallingEdge(dut.clk)
        dut.en.value = 0
        assert dut.acc.value.to_signed() == 4 * a * b, f"{a}*{b} x4"
