"""Lossy experiment for unit phasors only; never migrate persistent vectors."""
import numpy as np


def encode(vector):
    if (vector.dtype != np.complex64 or not np.isfinite(vector).all()
            or not np.allclose(np.abs(vector), 1, rtol=0, atol=1e-5)):
        raise ValueError("requires finite unit complex64 phasors")
    phase = np.angle(vector.astype(np.complex128))
    return (np.rint(phase * (65536 / (2 * np.pi))).astype(np.int64) % 65536).astype(np.uint16)


def decode(code):
    if code.dtype != np.uint16:
        raise ValueError("requires uint16 phase")
    return np.exp(code.astype(np.float64) * (2j * np.pi / 65536)).astype(np.complex64)
