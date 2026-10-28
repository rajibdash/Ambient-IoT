import numpy as np
import pytest

from ambient_iot.link_budget import AmbientLink, fspl_db
from ambient_iot.phy import (ber_theory, build_frame, check_frame, crc16_ccitt, manchester_decode,
                      manchester_encode, simulate_ber)


def _bits_of(data: bytes) -> np.ndarray:
    return np.unpackbits(np.frombuffer(data, dtype=np.uint8))


def test_crc16_ccitt_check_value():
    crc = crc16_ccitt(_bits_of(b"123456789"))
    assert int("".join(map(str, crc)), 2) == 0x29B1


def test_manchester_roundtrip_noiseless():
    bits = np.random.default_rng(0).integers(0, 2, 64).astype(np.uint8)
    chips = manchester_encode(bits).astype(complex)
    assert np.array_equal(manchester_decode(chips, 1.0), bits)
    assert np.array_equal(manchester_decode(chips), bits)


def test_frame_crc_detects_error():
    payload = np.ones(32, dtype=np.uint8)
    frame = build_frame(payload)
    assert check_frame(frame, 32)[1]
    frame[12] ^= 1
    assert not check_frame(frame, 32)[1]


@pytest.mark.parametrize("coherent", [True, False])
def test_ber_matches_theory(coherent):
    sim = simulate_ber(6.0, n_bits=300_000, coherent=coherent, rng=3)
    assert sim == pytest.approx(ber_theory(6.0, coherent), rel=0.1)


def test_fspl_known_value():
    assert fspl_db(1.0, 900e6) == pytest.approx(31.53, abs=0.02)


def test_backscatter_falls_40db_per_decade():
    link = AmbientLink()
    assert link.snr_db(1, 1) - link.snr_db(10, 10) == pytest.approx(40.0)


def test_lower_sensitivity_device_reaches_further():
    a = AmbientLink(tag_sensitivity_dbm=-20).max_range_m()
    b = AmbientLink(tag_sensitivity_dbm=-36).max_range_m()
    assert b["range_m"] > a["range_m"]
    assert a["range_m"] == pytest.approx(a["forward_limited_m"])
