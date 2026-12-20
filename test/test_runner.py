"""pytest entry point: builds each design with Icarus Verilog and runs its cocotb tests.

Run all:      .venv/bin/pytest
Run one:      .venv/bin/pytest -k tt            (pe, matmul, matmul4, tt)
Waveforms:    WAVES=1 .venv/bin/pytest -k matmul   (writes sim_build/<name>/*.fst)

Tiny Tapeout's own CI instead runs `make` in test/, which runs only test.py
through tb.v; the "tt" case below does the same thing locally.
"""

import os
from pathlib import Path

import pytest
from cocotb_tools.runner import get_runner

from model import AW, N

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
TEST = ROOT / "test"

CORE = ["pe.v", "systolic_array.v", "matmul_top.v"]

# name: (sources, top module, cocotb test module, Verilog parameters, extra env)
DESIGNS = {
    "pe": ([SRC / "pe.v"], "pe", "test_pe", {}, {}),
    # The chip's size, as set in src/project.v.
    "matmul": ([SRC / s for s in CORE], "matmul_top", "test_matmul", {"N": N, "AW": AW}, {}),
    # The core at 4x4 as well, so the larger size stays tested.
    "matmul4": ([SRC / s for s in CORE], "matmul_top", "test_matmul", {"N": 4, "AW": AW},
                {"MATMUL_N": "4"}),
    "tt": ([SRC / s for s in CORE + ["project.v"]] + [TEST / "tb.v"], "tb", "test", {}, {}),
}


@pytest.mark.parametrize("name", list(DESIGNS))
def test_design(name):
    sources, top, test_module, params, env = DESIGNS[name]
    waves = os.environ.get("WAVES") == "1"
    build_dir = ROOT / "sim_build" / name
    runner = get_runner("icarus")
    runner.build(
        sources=sources,
        hdl_toplevel=top,
        build_dir=build_dir,
        build_args=["-Wall"],
        parameters=params,
        timescale=("1ns", "1ps"),
        waves=waves,
        always=True,
    )
    runner.test(
        hdl_toplevel=top,
        test_module=test_module,
        test_dir=TEST,
        build_dir=build_dir,
        results_xml=str(build_dir / "results.xml"),
        extra_env=env,
        waves=waves,
    )
