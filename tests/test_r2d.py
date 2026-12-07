#!/usr/bin/env python3

"""Tests of the R2D (PRDCH) link: OFDM-based OOK, synchronisation and time tracking.

Author: Rajib Dash
"""
import numpy as np
import pytest

from ambient_iot.phy import manchester_encode
from ambient_iot.r2d import (R2D_PREAMBLE, R2D_START_INDICATOR, R2D_SYNC, R2DConfig, acquire_timing,
                             ook_ofdm_modulate, prdch_decode, prdch_encode, r2d_channel, r2d_demodulate,
                             r2d_frame_chips, simulate_r2d_ber)

__author__ = "Rajib Dash"


def _payload(n, seed=0):
    """Return ``n`` reproducible random payload bits."""
    return np.random.default_rng(seed).integers(0, 2, n).astype(np.uint8)


def test_default_configuration():
    """The default waveform carries 4 chips per OFDM symbol of 256 + 18 samples."""
    cfg = R2DConfig()
    assert (cfg.chips_per_symbol, cfg.symbol_len, cfg.chip_len) == (4, 274, 64)


@pytest.mark.parametrize("kwargs", [
    {"chips_per_symbol": 5}, {"chips_per_symbol": 0}, {"n_sc": 512}, {"n_sc": 0}, {"cp_len": -1},
    {"n_sc": 6, "chips_per_symbol": 3},
])
def test_invalid_configuration_is_rejected(kwargs):
    """Chips must divide the bandwidth and FFT size, and the band must fit the FFT."""
    with pytest.raises(ValueError):
        R2DConfig(**kwargs)


def test_chip_start_skips_cyclic_prefix():
    """Chips are contiguous inside a symbol and jump over the next cyclic prefix."""
    cfg = R2DConfig()
    # 18-sample prefix, then four 64-sample chips; the next symbol starts at 274.
    assert list(cfg.chip_start(np.arange(6))) == [18, 82, 146, 210, 274 + 18, 274 + 82]


def test_waveform_length_and_padding():
    """The chip sequence is padded with off chips to whole OFDM symbols."""
    cfg = R2DConfig()
    assert ook_ofdm_modulate(np.ones(8, dtype=np.uint8), cfg).size == 2 * cfg.symbol_len
    # Five chips need two symbols (eight chips); chips 5 to 7 are padding and stay off.
    padded = ook_ofdm_modulate(np.ones(5, dtype=np.uint8), cfg)
    assert padded.size == 2 * cfg.symbol_len
    last_chips = padded[cfg.chip_start(6):cfg.chip_start(7) + cfg.chip_len]
    assert np.mean(np.abs(last_chips) ** 2) < 0.02


def test_envelope_follows_the_chips():
    """On chips have about unit power and off chips almost none."""
    cfg = R2DConfig()
    chips = np.array([1, 0, 1, 1, 0, 0, 1, 0], dtype=np.uint8)
    waveform = ook_ofdm_modulate(chips, cfg)
    power = np.array([np.mean(np.abs(waveform[cfg.chip_start(i):cfg.chip_start(i) + cfg.chip_len]) ** 2)
                      for i in range(chips.size)])
    assert np.allclose(power[chips == 1], 1.0, atol=0.05)
    assert np.all(power[chips == 0] < 0.02)


def test_waveform_occupies_only_the_allocated_subcarriers():
    """All transmitted energy lies within the n_sc occupied subcarriers."""
    cfg = R2DConfig()
    waveform = ook_ofdm_modulate(_payload(4 * 10), cfg).reshape(-1, cfg.symbol_len)[:, cfg.cp_len:]
    spectrum = np.abs(np.fft.fft(waveform, axis=1)) ** 2
    # FFT bins n_sc/2 .. n_fft - n_sc/2 lie outside the allocation (positive
    # frequencies occupy the first n_sc/2 bins, negative ones the last n_sc/2).
    out_of_band = spectrum[:, cfg.n_sc // 2:cfg.n_fft - cfg.n_sc // 2].sum()
    assert out_of_band < 1e-12 * spectrum.sum()


def test_cyclic_prefix_copies_the_symbol_tail():
    """Every OFDM symbol starts with a copy of its last cp_len samples."""
    cfg = R2DConfig()
    symbols = ook_ofdm_modulate(_payload(4 * 3), cfg).reshape(-1, cfg.symbol_len)
    assert np.allclose(symbols[:, :cfg.cp_len], symbols[:, -cfg.cp_len:])


def test_frame_structure():
    """A frame is the start indicator, the preamble, then Manchester-coded payload and CRC."""
    payload = _payload(24)
    chips = r2d_frame_chips(payload)
    assert np.array_equal(chips[:4], R2D_START_INDICATOR)
    assert np.array_equal(chips[4:12], R2D_PREAMBLE)
    assert chips.size == R2D_SYNC.size + 2 * (24 + 16)
    assert np.array_equal(chips[12:12 + 48], manchester_encode(payload))


@pytest.mark.parametrize("chips_per_symbol", [1, 2, 4, 8])
def test_round_trip_for_several_chip_rates(chips_per_symbol):
    """The frame is recovered whatever the number of chips per OFDM symbol."""
    cfg = R2DConfig(chips_per_symbol=chips_per_symbol)
    payload = _payload(64)
    decoded, crc_ok = prdch_decode(r2d_channel(prdch_encode(payload, cfg), 20.0, 1, delay=50), 64, cfg)
    assert crc_ok and np.array_equal(decoded, payload)


@pytest.mark.parametrize("delay", [0, 37, 300, 1234])
def test_timing_acquisition_finds_the_frame_start(delay):
    """The start indicator and preamble locate the frame within a few samples."""
    cfg = R2DConfig()
    rx = r2d_channel(prdch_encode(_payload(64), cfg), 10.0, 2, delay=delay)
    assert abs(acquire_timing(rx, cfg) - delay) <= 2


def test_timing_search_can_be_limited():
    """max_offset restricts the search window."""
    cfg = R2DConfig()
    rx = r2d_channel(prdch_encode(_payload(32), cfg), 20.0, 2, delay=400)
    assert acquire_timing(rx, cfg, max_offset=100) <= 100
    assert abs(acquire_timing(rx, cfg, max_offset=500) - 400) <= 2


def test_timing_acquisition_needs_a_full_sync_pattern():
    """A signal shorter than the synchronisation pattern is rejected."""
    with pytest.raises(ValueError):
        acquire_timing(np.zeros(100, dtype=complex), R2DConfig())


def test_known_offset_skips_acquisition():
    """Passing the frame start decodes without searching for it."""
    cfg = R2DConfig()
    payload = _payload(32)
    rx = r2d_channel(prdch_encode(payload, cfg), 20.0, 3, delay=64)
    decoded, crc_ok = prdch_decode(rx, 32, cfg, offset=64)
    assert crc_ok and np.array_equal(decoded, payload)
    # Starting three chips late misaligns every bit, so the CRC must fail.
    assert not prdch_decode(rx, 32, cfg, offset=64 + 3 * cfg.chip_len, track=False)[1]


@pytest.mark.parametrize("sfo_ppm", [10_000, 20_000, -20_000])
def test_manchester_transitions_enable_time_tracking(sfo_ppm):
    """With a clock offset the frame is lost without tracking and recovered with it."""
    cfg = R2DConfig()
    # Over a 2000-bit frame a 1 % clock offset drifts by thousands of samples,
    # far more than one 64-sample chip, so an untracked receiver decodes noise.
    assert simulate_r2d_ber(15.0, 2000, cfg, 3, sfo_ppm, track=True) < 0.01
    assert simulate_r2d_ber(15.0, 2000, cfg, 3, sfo_ppm, track=False) > 0.3


def test_tracking_costs_little_without_clock_offset():
    """With a perfect clock the tracking loop does not disturb a clean link."""
    cfg = R2DConfig()
    assert simulate_r2d_ber(3.0, 3000, cfg, 4, 0.0, track=True) < 0.005


def test_loop_gain_trades_noise_for_agility():
    """A very small loop gain cannot follow a 2 % clock offset."""
    cfg = R2DConfig()
    payload = _payload(1500, 5)
    rx = r2d_channel(prdch_encode(payload, cfg), 15.0, 5, sfo_ppm=20_000)
    slow = np.mean(r2d_demodulate(rx, 1500, cfg, 0.0, True, loop_gain=0.02) != payload)
    fast = np.mean(r2d_demodulate(rx, 1500, cfg, 0.0, True, loop_gain=0.3) != payload)
    assert fast < 0.01 < slow


def test_ber_improves_with_snr():
    """The envelope detector's error rate falls as the SNR rises."""
    cfg = R2DConfig()
    low = simulate_r2d_ber(-9.0, 4000, cfg, 6, track=False)
    mid = simulate_r2d_ber(-5.0, 4000, cfg, 6, track=False)
    high = simulate_r2d_ber(3.0, 4000, cfg, 6, track=False)
    assert low > mid > high
    assert high < 1e-3


def test_noise_only_input_fails_the_crc():
    """Without a frame the decoder reports a CRC failure."""
    # An all-zero waveform through the channel leaves only receiver noise.
    noise = r2d_channel(np.zeros(8000, dtype=complex), 0.0, 7)
    assert not prdch_decode(noise, 32, R2DConfig())[1]
