"""Reference model for the matmul chip: plain NumPy integer matrix multiply."""

import os
import re
from pathlib import Path

import numpy as np

# Array size and accumulator width come from the Tiny Tapeout top level
# (src/project.v), so the hardware and the tests are set in one place.
_PROJECT_V = (Path(__file__).resolve().parent.parent / "src" / "project.v").read_text()
# MATMUL_N overrides N for testing the core at other sizes (see test_runner.py).
N = int(os.environ.get("MATMUL_N") or re.search(r"\.N\((\d+)\)", _PROJECT_V).group(1))
AW = int(re.search(r"\.AW\((\d+)\)", _PROJECT_V).group(1))


def matmul_ref(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """C = A @ B with int8 inputs and AW-bit two's-complement wraparound."""
    c = a.astype(np.int64) @ b.astype(np.int64)
    # Wrap to AW bits like the hardware accumulator (never triggers for small int8 matrices).
    c = (c + (1 << (AW - 1))) % (1 << AW) - (1 << (AW - 1))
    return c


def to_bytes(a: np.ndarray, b: np.ndarray) -> list[int]:
    """Input byte stream: A row-major then B row-major, int8 as unsigned bytes."""
    return [int(v) & 0xFF for v in np.concatenate([a.ravel(), b.ravel()])]


def from_bytes(data: list[int], n: int = N, aw: int = AW) -> np.ndarray:
    """Output byte stream (row-major, little endian per element) to a signed matrix."""
    bpe = aw // 8
    vals = []
    for e in range(n * n):
        chunk = data[e * bpe:(e + 1) * bpe]
        vals.append(int.from_bytes(bytes(chunk), "little", signed=True))
    return np.array(vals, dtype=np.int64).reshape(n, n)
