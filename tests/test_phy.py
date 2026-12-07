#!/usr/bin/env python3

"""Tests of the D2R (PDRCH) additions: BPSK and the coded transmit/receive chain.

Author: Rajib Dash
"""
import numpy as np
import pytest

from ambient_iot.phy import (PREAMBLE, backscatter_channel, ber_theory, manchester_decode, manchester_encode,
                             manchester_soft, modulate, pdrch_decode, pdrch_encode, simulate_ber, simulate_bler)

__author__ = "Rajib Dash"


def _payload(shape, seed=0):
    """Return reproducible random payload bits of the given shape."""
    return np.random.default_rng(seed).integers(0, 2, shape).astype(np.uint8)


def test_modulation_mappings():
    """OOK keeps chips as 0/1 amplitudes; BPSK maps them to -1/+1."""
    chips = np.array([0, 1, 1, 0])
    assert np.array_equal(modulate(chips, "ook"), [0, 1, 1, 0])
    assert np.array_equal(modulate(chips, "bpsk"), [-1, 1, 1, -1])


def test_unknown_modulation_is_rejected():
    """Only OOK and BPSK are D2R modulations."""
    with pytest.raises(ValueError):
        modulate(np.array([0, 1]), "qpsk")
    with pytest.raises(ValueError):
        ber_theory(3.0, True, "qpsk")


def test_bpsk_ber_matches_theory():
    """Simulated coherent BPSK bit error rate agrees with Q(2*sqrt(snr))."""
    sim = simulate_ber(2.0, n_bits=300_000, rng=3, modulation="bpsk")
    assert sim == pytest.approx(ber_theory(2.0, True, "bpsk"), rel=0.1)


def test_bpsk_gains_6db_over_ook():
    """At equal peak amplitude BPSK needs 6 dB less SNR than coherent OOK."""
    # The two Manchester half-symbols differ by 2a for BPSK (-a, +a) but only by
    # a for OOK (0, a): twice the distance, i.e. 20*log10(2) = 6.02 dB.
    six_db = 20 * np.log10(2)
    assert ber_theory(4.0, True, "bpsk") == pytest.approx(ber_theory(4.0 + six_db, True, "ook"))


def test_bpsk_needs_coherent_detection():
    """An envelope detector cannot see BPSK, so that combination is rejected."""
    rx = np.ones(8, dtype=complex)
    for call in (lambda: ber_theory(3.0, False, "bpsk"),
                 lambda: simulate_ber(3.0, 100, coherent=False, modulation="bpsk"),
                 lambda: manchester_decode(rx, None, "bpsk"),
                 lambda: simulate_bler(3.0, n_blocks=2, coherent=False, modulation="bpsk")):
        with pytest.raises(ValueError):
            call()


def test_manchester_encode_supports_batches():
    """Line coding acts on the last axis and keeps leading dimensions."""
    bits = _payload((3, 10))
    chips = manchester_encode(bits)
    assert chips.shape == (3, 20)
    assert all(np.array_equal(manchester_encode(b), c) for b, c in zip(bits, chips))


def test_soft_metric_sign_and_reliability():
    """The soft value is positive for bit 1 and grows with the received amplitude."""
    weak = manchester_soft(manchester_encode(np.array([1, 0])).astype(complex), 1.0)
    strong = manchester_soft(3 * manchester_encode(np.array([1, 0])).astype(complex), 1.0)
    assert weak[0] > 0 > weak[1]
    assert np.all(np.abs(strong) > np.abs(weak))


@pytest.mark.parametrize("modulation,coherent", [("ook", True), ("ook", False), ("bpsk", True)])
@pytest.mark.parametrize("repetitions", [1, 3])
def test_pdrch_round_trip(modulation, coherent, repetitions):
    """The coded chain recovers the payload and passes the CRC on a clean channel."""
    payload = _payload(96)
    rx, h = backscatter_channel(pdrch_encode(payload, repetitions, modulation), 40.0, 1)
    decoded, crc_ok = pdrch_decode(rx, 96, repetitions, h if coherent else None, modulation)
    assert crc_ok is True
    assert np.array_equal(decoded, payload)


def test_pdrch_transmission_length():
    """Length is 2 chips per (preamble + 3 * (payload + CRC) * repetitions) bit."""
    for repetitions in (1, 2, 4):
        symbols = pdrch_encode(_payload(96), repetitions)
        assert symbols.size == 2 * (PREAMBLE.size + 3 * (96 + 16) * repetitions)


def test_pdrch_starts_with_uncoded_preamble():
    """The preamble is sent Manchester-coded but outside the channel code."""
    symbols = pdrch_encode(_payload(40))
    assert np.array_equal(symbols[:2 * PREAMBLE.size], manchester_encode(PREAMBLE))


def test_pdrch_batch_matches_single_blocks():
    """Encoding and decoding several blocks at once equals handling them one by one."""
    payload = _payload((4, 48))
    symbols = pdrch_encode(payload, 2)
    assert all(np.array_equal(pdrch_encode(p, 2), s) for p, s in zip(payload, symbols))
    # A noiseless channel with unit gain: the symbols themselves are the received signal.
    decoded, crc_ok = pdrch_decode(symbols.astype(complex), 48, 2, 1.0)
    assert np.array_equal(decoded, payload)
    assert crc_ok.shape == (4,) and crc_ok.all()


def test_pdrch_decode_rejects_inconsistent_length():
    """A received length that does not fit payload_len and repetitions raises ValueError."""
    rx = pdrch_encode(_payload(96), 2).astype(complex)
    with pytest.raises(ValueError):
        pdrch_decode(rx, 96, 1, 1.0)
    with pytest.raises(ValueError):
        pdrch_decode(rx, 80, 2, 1.0)


def test_pdrch_crc_flags_undecodable_block():
    """A block buried in noise fails its CRC instead of being accepted."""
    payload = _payload((50, 96))
    # At -25 dB nothing is decodable; a random block passes a 16-bit CRC with
    # probability 2^-16, so no false acceptance is expected among 50 blocks.
    rx, h = backscatter_channel(pdrch_encode(payload), -25.0, 2)
    _, crc_ok = pdrch_decode(rx, 96, 1, h)
    assert not crc_ok.any()


def test_convolutional_code_provides_coding_gain():
    """At 0 dB uncoded blocks are always lost while the coded chain delivers most."""
    # An uncoded block is correct only if all 112 bits (96 payload + 16 CRC) are.
    uncoded_bler = 1 - (1 - ber_theory(0.0, True)) ** 112
    assert uncoded_bler > 0.99
    # Measured coded BLER at 0 dB is about 0.05 to 0.08; 0.2 leaves a wide margin.
    assert simulate_bler(0.0, n_blocks=300, rng=5) < 0.2


def test_block_repetition_extends_coverage():
    """At -4 dB a single block fails but four repetitions get through."""
    # Four repetitions combine to +6 dB, lifting -4 dB to an effective +2 dB.
    assert simulate_bler(-4.0, n_blocks=300, repetitions=1, rng=5) > 0.9
    assert simulate_bler(-4.0, n_blocks=300, repetitions=4, rng=5) < 0.05


def test_each_doubling_of_repetitions_gains_about_3db():
    """Two repetitions at -3 dB perform like one transmission at 0 dB."""
    # Both operating points sit on the steep part of the BLER curve (a few
    # percent), so landing in the same decade confirms the 3 dB combining gain.
    doubled = simulate_bler(-3.0, n_blocks=600, repetitions=2, rng=6)
    single = simulate_bler(0.0, n_blocks=600, repetitions=1, rng=6)
    assert 0.01 < doubled < 0.2 and 0.01 < single < 0.2


def test_coded_bpsk_outperforms_coded_ook():
    """At -4 dB coded OOK fails while coded BPSK is error free."""
    assert simulate_bler(-4.0, n_blocks=200, modulation="bpsk", rng=7) < 0.02
    assert simulate_bler(-4.0, n_blocks=200, modulation="ook", rng=7) > 0.9


def test_envelope_detection_costs_snr():
    """The non-coherent receiver needs more SNR than the coherent one."""
    assert simulate_bler(2.0, n_blocks=200, coherent=False, rng=8) > simulate_bler(2.0, n_blocks=200, rng=8)
    assert simulate_bler(8.0, n_blocks=200, coherent=False, rng=8) < 0.05
