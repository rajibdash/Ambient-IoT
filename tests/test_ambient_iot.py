#!/usr/bin/env python3

"""Baseline tests of the uncoded D2R physical layer and the backscatter link budget.

Author: Rajib Dash
"""
import numpy as np
import pytest

from ambient_iot.link_budget import AmbientLink, fspl_db
from ambient_iot.phy import (ber_theory, build_frame, check_frame, crc16_ccitt, manchester_decode,
                      manchester_encode, simulate_ber)

__author__ = "Rajib Dash"


def _bits_of(data: bytes) -> np.ndarray:
    """Return the bits of ``data``, most significant bit of each byte first."""
    return np.unpackbits(np.frombuffer(data, dtype=np.uint8))


def test_crc16_ccitt_check_value():
    """The CRC of the standard test string "123456789" is 0x29B1."""
    crc = crc16_ccitt(_bits_of(b"123456789"))
    assert int("".join(map(str, crc)), 2) == 0x29B1


def test_manchester_roundtrip_noiseless():
    """Manchester coding is undone by both the coherent and the envelope detector."""
    bits = np.random.default_rng(0).integers(0, 2, 64).astype(np.uint8)
    chips = manchester_encode(bits).astype(complex)
    # Passing the channel (1.0) selects the coherent detector, omitting it the envelope detector.
    assert np.array_equal(manchester_decode(chips, 1.0), bits)
    assert np.array_equal(manchester_decode(chips), bits)


def test_frame_crc_detects_error():
    """A single flipped payload bit makes the frame CRC fail."""
    payload = np.ones(32, dtype=np.uint8)
    frame = build_frame(payload)
    assert check_frame(frame, 32)[1]
    frame[12] ^= 1                      # index 12 is inside the payload (after the 8-bit preamble)
    assert not check_frame(frame, 32)[1]


@pytest.mark.parametrize("coherent", [True, False])
def test_ber_matches_theory(coherent):
    """Simulated OOK bit error rate agrees with the closed form for both detectors."""
    # At 6 dB the BER is 2e-2 (coherent) or 7e-2 (envelope): 300 000 bits give
    # thousands of errors, so a 10 % tolerance is far outside statistical noise.
    sim = simulate_ber(6.0, n_bits=300_000, coherent=coherent, rng=3)
    assert sim == pytest.approx(ber_theory(6.0, coherent), rel=0.1)


def test_fspl_known_value():
    """Free-space path loss at 1 m and 900 MHz is 31.53 dB."""
    assert fspl_db(1.0, 900e6) == pytest.approx(31.53, abs=0.02)


def test_backscatter_falls_40db_per_decade():
    """A monostatic backscatter link loses 40 dB per decade of distance."""
    link = AmbientLink()
    # Forward and return hop each lose 20 dB per decade when both distances grow together.
    assert link.snr_db(1, 1) - link.snr_db(10, 10) == pytest.approx(40.0)


def test_lower_sensitivity_device_reaches_further():
    """A more sensitive device has a longer range; device 1 is forward-link limited."""
    a = AmbientLink(tag_sensitivity_dbm=-20).max_range_m()
    b = AmbientLink(tag_sensitivity_dbm=-36).max_range_m()
    assert b["range_m"] > a["range_m"]
    assert a["range_m"] == pytest.approx(a["forward_limited_m"])
