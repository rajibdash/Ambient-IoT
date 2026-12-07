#!/usr/bin/env python3

"""Tests of the LTE convolutional code and block-level repetition.

Author: Rajib Dash
"""
import numpy as np
import pytest

from ambient_iot.coding import combine_repetitions, conv_decode, conv_encode, repeat_blocks

__author__ = "Rajib Dash"


def _random_bits(shape, seed=0):
    """Return reproducible random bits of the given shape."""
    return np.random.default_rng(seed).integers(0, 2, shape).astype(np.uint8)


def test_impulse_response_matches_lte_generators():
    """A single 1 produces the taps of generators 133, 171 and 165 (octal), weight 15."""
    impulse = np.zeros(40, dtype=np.uint8)
    impulse[0] = 1
    streams = conv_encode(impulse).reshape(-1, 3)
    # Column i is the output of generator i; its first 7 bits are the generator
    # taps from the current input bit (octal MSB) to the oldest register bit.
    taps = ["".join(map(str, streams[:7, i])) for i in range(3)]
    assert taps == [format(g, "07b") for g in (0o133, 0o171, 0o165)]
    assert streams.sum() == 15


def test_encoder_is_rate_one_third_and_tail_biting():
    """The code adds no tail bits: a cyclic shift of the input shifts the codeword."""
    bits = _random_bits(50)
    coded = conv_encode(bits)
    assert coded.size == 3 * bits.size
    # Three coded bits per information bit: shifting the input by 7 shifts the codeword by 21.
    assert np.array_equal(conv_encode(np.roll(bits, 7)), np.roll(coded, 21))


def test_encoder_is_linear():
    """The codeword of a sum of inputs is the sum of their codewords (mod 2)."""
    a, b = _random_bits(64, 1), _random_bits(64, 2)
    assert np.array_equal(conv_encode(a ^ b), conv_encode(a) ^ conv_encode(b))


def test_batch_encoding_matches_single_blocks():
    """Encoding a batch gives the same result as encoding each block alone."""
    blocks = _random_bits((5, 30))
    coded = conv_encode(blocks)
    assert coded.shape == (5, 90)
    assert all(np.array_equal(conv_encode(b), c) for b, c in zip(blocks, coded))


@pytest.mark.parametrize("k", [1, 5, 6, 7, 40, 112])
def test_noiseless_round_trip(k):
    """Decoding an error-free codeword returns the information bits for any block size."""
    blocks = _random_bits((20, k), seed=k)
    assert np.array_equal(conv_decode(2.0 * conv_encode(blocks) - 1), blocks)
    assert np.array_equal(conv_decode(2.0 * conv_encode(blocks[0]) - 1), blocks[0])


def test_corrects_seven_hard_errors_per_block():
    """With free distance 15 the decoder corrects any 7 hard errors."""
    rng = np.random.default_rng(3)
    blocks = _random_bits((50, 112))
    received = 2.0 * conv_encode(blocks) - 1
    # Free distance 15 guarantees correction of floor((15 - 1) / 2) = 7 errors.
    for row in received:
        row[rng.choice(row.size, 7, replace=False)] *= -1
    assert np.array_equal(conv_decode(received), blocks)


def test_soft_decisions_outperform_hard_decisions():
    """Feeding soft values to the decoder gives fewer block errors than hard decisions."""
    rng = np.random.default_rng(4)
    blocks = _random_bits((300, 112))
    # Noise with sigma 1.1 on +/-1 symbols flips about 18 % of the coded bits.
    received = (2.0 * conv_encode(blocks) - 1) + rng.standard_normal((300, 336)) * 1.1
    soft_errors = np.any(conv_decode(received) != blocks, axis=1).sum()
    # np.sign discards the reliability information, leaving hard decisions.
    hard_errors = np.any(conv_decode(np.sign(received)) != blocks, axis=1).sum()
    assert soft_errors < hard_errors


def test_repetition_and_combining_are_inverse():
    """Combining R repetitions of a block returns R times its soft values."""
    block = np.array([1.0, -2.0, 3.0])
    repeated = repeat_blocks(block, 4)
    assert repeated.size == 12
    assert np.array_equal(combine_repetitions(repeated, 4), 4 * block)
    assert repeat_blocks(np.zeros((2, 6)), 3).shape == (2, 18)


def test_combining_averages_out_noise():
    """Soft combining R repetitions improves the SNR by a factor R."""
    rng = np.random.default_rng(5)
    noisy = repeat_blocks(np.ones(20_000), 4) + rng.standard_normal(80_000)
    combined = combine_repetitions(noisy, 4)
    # The signal adds coherently (amplitude x4) and the noise in power (x4): SNR x4, i.e. 6 dB.
    snr_gain = (combined.mean() ** 2 / combined.var()) / (noisy.mean() ** 2 / noisy.var())
    assert snr_gain == pytest.approx(4.0, rel=0.1)


def test_invalid_inputs_are_rejected():
    """Empty blocks, wrong coded lengths and bad repetition factors raise ValueError."""
    with pytest.raises(ValueError):
        conv_encode(np.array([], dtype=np.uint8))
    with pytest.raises(ValueError):
        conv_decode(np.ones(10))            # not a multiple of the 3 coded bits per information bit
    with pytest.raises(ValueError):
        conv_decode(np.ones(9), wrap=-1)
    with pytest.raises(ValueError):
        repeat_blocks(np.ones(3), 0)
    with pytest.raises(ValueError):
        combine_repetitions(np.ones(10), 3)  # 10 soft values cannot be 3 equal repetitions
