"""Ambient IoT device-to-reader PHY: Manchester-coded OOK backscatter with CRC framing."""
from __future__ import annotations

from math import erfc, exp, sqrt

import numpy as np

PREAMBLE = np.array([1, 0, 1, 1, 0, 0, 1, 0], dtype=np.uint8)


def crc16_ccitt(bits: np.ndarray) -> np.ndarray:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over a bit array, returns 16 bits."""
    reg = 0xFFFF
    for b in bits:
        top = ((reg >> 15) & 1) ^ int(b)
        reg = (reg << 1) & 0xFFFF
        if top:
            reg ^= 0x1021
    return np.array([(reg >> (15 - i)) & 1 for i in range(16)], dtype=np.uint8)


def build_frame(payload: np.ndarray) -> np.ndarray:
    payload = np.asarray(payload, dtype=np.uint8)
    return np.concatenate([PREAMBLE, payload, crc16_ccitt(payload)])


def check_frame(frame: np.ndarray, payload_len: int):
    """Return (payload, crc_ok)."""
    body = frame[len(PREAMBLE):]
    payload, crc = body[:payload_len], body[payload_len:payload_len + 16]
    return payload, bool(np.array_equal(crc16_ccitt(payload), crc))


def manchester_encode(bits: np.ndarray) -> np.ndarray:
    """IEEE 802.3 convention: 1 -> (0,1), 0 -> (1,0) chips."""
    bits = np.asarray(bits, dtype=np.uint8)
    return np.stack([1 - bits, bits], axis=1).reshape(-1)


def backscatter_channel(chips: np.ndarray, snr_db: float, rng=None) -> np.ndarray:
    """OOK chips through a static backscatter channel after carrier-leakage (DC) removal.

    ``snr_db`` is the peak chip SNR a^2 / sigma^2 with complex noise CN(0, sigma^2).
    """
    rng = np.random.default_rng(rng)
    a = 10 ** (snr_db / 20)
    h = np.exp(2j * np.pi * rng.random())
    noise = (rng.standard_normal(chips.size) + 1j * rng.standard_normal(chips.size)) / np.sqrt(2)
    return a * h * chips + noise, h


def manchester_decode(rx: np.ndarray, h: complex | None = None) -> np.ndarray:
    """Coherent (channel known) or non-coherent (envelope) half-symbol comparison."""
    pairs = rx.reshape(-1, 2)
    if h is None:
        metric = np.abs(pairs)
    else:
        metric = np.real(pairs * np.conj(h) / abs(h))
    return (metric[:, 1] > metric[:, 0]).astype(np.uint8)


def ber_theory(snr_db: float, coherent: bool) -> float:
    snr = 10 ** (snr_db / 10)
    if coherent:
        return 0.5 * erfc(sqrt(snr) / sqrt(2))     # Q(sqrt(snr))
    return 0.5 * exp(-snr / 2)                      # orthogonal non-coherent detection


def simulate_ber(snr_db: float, n_bits: int = 200_000, coherent: bool = True, rng=None) -> float:
    rng = np.random.default_rng(rng)
    bits = rng.integers(0, 2, n_bits).astype(np.uint8)
    rx, h = backscatter_channel(manchester_encode(bits), snr_db, rng)
    return float(np.mean(manchester_decode(rx, h if coherent else None) != bits))
