#!/usr/bin/env python3

"""Ambient IoT reader-to-device (R2D) physical layer: the PRDCH.

Author: Rajib Dash

The physical reader-to-device channel (PRDCH) carries commands (for example
paging) from the reader to the Ambient IoT device. The reader is an NR node, so
the signal is generated with an OFDM transmitter, while the device only has an
envelope detector. 3GPP therefore specified an *OFDM-based OOK* waveform with
several OOK chips inside every OFDM symbol ("OOK-4"), and Manchester line
coding so that the guaranteed transition in the middle of every bit lets the
device keep tracking chip timing despite its inaccurate clock, i.e. its
sampling frequency offset (SFO).

An R2D transmission modelled here looks like::

    | start indicator | R2D preamble | Manchester(payload + CRC-16) |

The device finds the frame start by correlating received chip energies with
the known start-indicator/preamble pattern, then decodes each bit by comparing
the energy of its two chips while an early-late loop follows the timing drift.

Public API
----------
``R2DConfig``
    OFDM numerology and number of chips per OFDM symbol.
``r2d_frame_chips`` / ``ook_ofdm_modulate`` / ``prdch_encode``
    Transmit side: framing, waveform generation, and both combined.
``r2d_channel``
    Delay, sampling frequency offset and noise.
``acquire_timing`` / ``r2d_demodulate`` / ``prdch_decode``
    Device side: frame synchronisation, envelope detection with chip-level
    time tracking, and the complete receive chain.
``simulate_r2d_ber``
    Monte-Carlo bit error rate of the R2D link.

The start-indicator and preamble chip patterns and the default numerology are
illustrative; they are not the values of the 3GPP specification.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .phy import CRC_BITS, crc16_ccitt, manchester_encode

__author__ = "Rajib Dash"

R2D_START_INDICATOR = np.array([1, 1, 0, 0], dtype=np.uint8)
R2D_PREAMBLE = np.array([1, 0, 1, 1, 0, 0, 1, 0], dtype=np.uint8)
R2D_SYNC = np.concatenate([R2D_START_INDICATOR, R2D_PREAMBLE])


@dataclass(frozen=True)
class R2DConfig:
    """Numerology of the OFDM-based OOK waveform.

    Attributes
    ----------
    n_fft : int
        IFFT size, i.e. samples per OFDM symbol without cyclic prefix.
    n_sc : int
        Number of occupied subcarriers (the R2D transmission bandwidth).
    cp_len : int
        Cyclic-prefix length in samples.
    chips_per_symbol : int
        Number ``M`` of OOK chips carried by one OFDM symbol.

    Raises
    ------
    ValueError
        If the bandwidth exceeds the FFT size, or ``chips_per_symbol`` does not
        divide both ``n_sc`` and ``n_fft``.
    """

    n_fft: int = 256
    n_sc: int = 144
    cp_len: int = 18
    chips_per_symbol: int = 4

    def __post_init__(self) -> None:
        """Validate the numerology (see the class docstring for the rules)."""
        m = self.chips_per_symbol
        if m < 1 or self.n_sc % m or self.n_fft % m:
            raise ValueError("chips_per_symbol must divide both n_sc and n_fft")
        if not 0 < self.n_sc <= self.n_fft or self.n_sc % 2 or self.cp_len < 0:
            raise ValueError("need 0 < n_sc <= n_fft with n_sc even, and cp_len >= 0")

    @property
    def symbol_len(self) -> int:
        """Samples per OFDM symbol including the cyclic prefix."""
        return self.n_fft + self.cp_len

    @property
    def chip_len(self) -> int:
        """Samples per OOK chip at the output sampling rate."""
        return self.n_fft // self.chips_per_symbol

    def chip_start(self, chip_index):
        """Return the nominal sample index where a chip starts.

        Parameters
        ----------
        chip_index : int or ndarray of int
            Zero-based chip index counted from the start of the transmission.

        Returns
        -------
        int or ndarray of int
            Sample index of the first sample of the chip, skipping the cyclic
            prefix of every OFDM symbol.
        """
        symbol, position = np.divmod(chip_index, self.chips_per_symbol)
        return symbol * self.symbol_len + self.cp_len + position * self.chip_len


def r2d_frame_chips(payload: np.ndarray) -> np.ndarray:
    """Build the chip sequence of one R2D frame.

    Parameters
    ----------
    payload : array_like of {0, 1}, shape (N,)
        Payload bits (for example an encoded paging message).

    Returns
    -------
    ndarray of uint8, shape (12 + 2 * (N + 16),)
        Start indicator and preamble chips followed by the Manchester-coded
        payload and CRC-16.
    """
    payload = np.asarray(payload, dtype=np.uint8)
    return np.concatenate([R2D_SYNC, manchester_encode(np.concatenate([payload, crc16_ccitt(payload)]))])


def ook_ofdm_modulate(chips: np.ndarray, cfg: R2DConfig = R2DConfig()) -> np.ndarray:
    """Generate the OFDM-based OOK waveform for a chip sequence.

    Each OFDM symbol carries ``cfg.chips_per_symbol`` chips. The on/off chip
    pattern of a symbol is DFT-precoded, mapped onto the occupied subcarriers
    and converted to the time domain with an IFFT, which yields a band-limited
    waveform whose envelope follows the chips. A cyclic prefix is prepended as
    for any NR OFDM symbol.

    Parameters
    ----------
    chips : array_like of {0, 1}, shape (N,)
        Chips to transmit. The sequence is padded with "off" chips up to a
        whole number of OFDM symbols.
    cfg : R2DConfig, optional
        Waveform numerology.

    Returns
    -------
    ndarray of complex, shape (n_symbols * cfg.symbol_len,)
        Baseband samples; an "on" chip has an amplitude of about 1.
    """
    chips = np.asarray(chips, dtype=np.uint8)
    m = cfg.chips_per_symbol
    chips = np.concatenate([chips, np.zeros(-chips.size % m, dtype=np.uint8)]).reshape(-1, m)
    spectrum = np.fft.fft(np.repeat(chips, cfg.n_sc // m, axis=1).astype(complex), axis=1)
    half = cfg.n_sc // 2
    grid = np.zeros((chips.shape[0], cfg.n_fft), dtype=complex)
    grid[:, :half] = spectrum[:, :half]
    grid[:, cfg.n_fft - half:] = spectrum[:, half:]
    symbols = np.fft.ifft(grid, axis=1) * (cfg.n_fft / cfg.n_sc)
    return np.concatenate([symbols[:, cfg.n_fft - cfg.cp_len:], symbols], axis=1).reshape(-1)


def prdch_encode(payload: np.ndarray, cfg: R2DConfig = R2DConfig()) -> np.ndarray:
    """Run the full PRDCH transmit chain.

    Parameters
    ----------
    payload : array_like of {0, 1}, shape (N,)
        Payload bits.
    cfg : R2DConfig, optional
        Waveform numerology.

    Returns
    -------
    ndarray of complex
        OFDM-based OOK waveform of the frame built by :func:`r2d_frame_chips`.
    """
    return ook_ofdm_modulate(r2d_frame_chips(payload), cfg)


def r2d_channel(waveform: np.ndarray, snr_db: float, rng=None, delay: int = 0,
                sfo_ppm: float = 0.0) -> np.ndarray:
    """Model what the device's receiver samples.

    Parameters
    ----------
    waveform : ndarray of complex
        Transmitted R2D waveform.
    snr_db : float
        Per-sample SNR of an "on" chip (unit amplitude) against complex
        Gaussian noise, in dB.
    rng : numpy.random.Generator, int or None, optional
        Random generator or seed.
    delay : int, optional
        Number of noise-only samples before the frame (unknown arrival time).
    sfo_ppm : float, optional
        Sampling frequency offset of the device clock in parts per million.
        A positive value means the device samples too slowly, so the frame
        appears compressed in the device's sample domain.

    Returns
    -------
    ndarray of complex
        Received samples, followed by a noise-only tail so the receiver can
        search and track near the end of the frame.
    """
    rng = np.random.default_rng(rng)
    tail = np.zeros(len(waveform) // 8 + 512, dtype=complex)
    x = np.concatenate([np.zeros(delay, dtype=complex), waveform, tail])
    if sfo_ppm:
        t = np.arange(int((x.size - 1) / (1 + sfo_ppm * 1e-6))) * (1 + sfo_ppm * 1e-6)
        grid = np.arange(x.size)
        x = np.interp(t, grid, x.real) + 1j * np.interp(t, grid, x.imag)
    sigma = 10 ** (-snr_db / 20)
    noise = (rng.standard_normal(x.size) + 1j * rng.standard_normal(x.size)) * sigma / np.sqrt(2)
    return x * np.exp(2j * np.pi * rng.random()) + noise


def _window_energy(cumulative: np.ndarray, start, length: int):
    """Return the received energy in windows of ``length`` samples.

    Parameters
    ----------
    cumulative : ndarray of float
        Cumulative sum of ``|rx|^2`` with a leading zero.
    start : float or ndarray of float
        Window start positions in samples (rounded to the nearest sample and
        clipped to the available signal).
    length : int
        Window length in samples.

    Returns
    -------
    float or ndarray of float
        Energy of each window, as measured by an envelope detector followed by
        an integrator.
    """
    lo = np.clip(np.rint(start).astype(int), 0, cumulative.size - 1)
    hi = np.clip(lo + length, 0, cumulative.size - 1)
    return cumulative[hi] - cumulative[lo]


def acquire_timing(rx: np.ndarray, cfg: R2DConfig = R2DConfig(), max_offset: int | None = None) -> int:
    """Find the frame start from the start indicator and R2D preamble.

    Parameters
    ----------
    rx : ndarray of complex
        Received samples, with the frame starting at an unknown offset.
    cfg : R2DConfig, optional
        Waveform numerology.
    max_offset : int or None, optional
        Largest start offset (in samples) to test. Defaults to every offset
        for which the whole synchronisation pattern fits in ``rx``.

    Returns
    -------
    int
        Sample offset that maximises the correlation between the received chip
        energies and the known on/off synchronisation pattern.

    Raises
    ------
    ValueError
        If ``rx`` is too short to contain the synchronisation pattern.
    """
    span = int(cfg.chip_start(R2D_SYNC.size - 1)) + cfg.chip_len
    limit = rx.size - span
    if limit < 0:
        raise ValueError("received signal is shorter than the R2D synchronisation pattern")
    offsets = np.arange(min(limit, limit if max_offset is None else max_offset) + 1)
    cumulative = np.concatenate([[0.0], np.cumsum(np.abs(rx) ** 2)])
    starts = offsets[:, None] + cfg.chip_start(np.arange(R2D_SYNC.size))[None, :]
    energy = _window_energy(cumulative, starts, cfg.chip_len)
    return int(offsets[np.argmax(energy @ (2.0 * R2D_SYNC - 1.0))])


def r2d_demodulate(rx: np.ndarray, n_bits: int, cfg: R2DConfig = R2DConfig(), offset: float = 0.0,
                   track: bool = True, loop_gain: float = 0.3) -> np.ndarray:
    """Envelope-detect and Manchester-decode the data part of an R2D frame.

    For every bit the device integrates the received energy over the two chips
    and decides from which one is stronger. With ``track=True`` an early-late
    loop measures the same contrast a quarter chip early and late; the
    mid-bit Manchester transition makes the contrast largest when the windows
    are aligned, so the imbalance steers the timing for the next bit.

    Parameters
    ----------
    rx : ndarray of complex
        Received samples.
    n_bits : int
        Number of Manchester-coded bits following the synchronisation pattern.
    cfg : R2DConfig, optional
        Waveform numerology.
    offset : float, optional
        Frame start in samples, e.g. from :func:`acquire_timing`.
    track : bool, optional
        Enable chip-level time tracking.
    loop_gain : float, optional
        First-order tracking loop gain (0 to 1). A larger gain follows a larger
        SFO but is noisier; the default tracks a residual SFO of about 2 %
        (20 000 ppm). A device with a larger initial SFO first has to calibrate
        its clock on the preamble, which is not modelled here.

    Returns
    -------
    ndarray of uint8, shape (n_bits,)
        Decoded bits.
    """
    cumulative = np.concatenate([[0.0], np.cumsum(np.abs(rx) ** 2)])
    length = cfg.chip_len
    delta = length // 4
    first = cfg.chip_start(R2D_SYNC.size + 2 * np.arange(n_bits))
    second = cfg.chip_start(R2D_SYNC.size + 2 * np.arange(n_bits) + 1)
    bits = np.empty(n_bits, dtype=np.uint8)
    tau = float(offset)
    for k in range(n_bits):
        shifts = tau + np.array([-delta, 0, delta])
        contrast = (_window_energy(cumulative, second[k] + shifts, length)
                    - _window_energy(cumulative, first[k] + shifts, length))
        bits[k] = contrast[1] > 0
        if track:
            early, late = abs(contrast[0]), abs(contrast[2])
            tau += loop_gain * 0.4 * length * (late - early) / (late + early + 1e-12)
    return bits


def prdch_decode(rx: np.ndarray, payload_len: int, cfg: R2DConfig = R2DConfig(),
                 offset: float | None = None, track: bool = True):
    """Run the full PRDCH receive chain of the device.

    Parameters
    ----------
    rx : ndarray of complex
        Received samples.
    payload_len : int
        Number of payload bits in the frame.
    cfg : R2DConfig, optional
        Waveform numerology.
    offset : float or None, optional
        Known frame start in samples. ``None`` runs :func:`acquire_timing`.
    track : bool, optional
        Enable chip-level time tracking (see :func:`r2d_demodulate`).

    Returns
    -------
    payload : ndarray of uint8, shape (payload_len,)
        Decoded payload bits.
    crc_ok : bool
        Whether the CRC-16 check passed.
    """
    if offset is None:
        offset = acquire_timing(rx, cfg)
    bits = r2d_demodulate(rx, payload_len + CRC_BITS, cfg, offset, track)
    payload = bits[:payload_len]
    return payload, bool(np.array_equal(crc16_ccitt(payload), bits[payload_len:]))


def simulate_r2d_ber(snr_db: float, n_bits: int = 2000, cfg: R2DConfig = R2DConfig(), rng=None,
                     sfo_ppm: float = 0.0, track: bool = True) -> float:
    """Monte-Carlo bit error rate of the R2D link with an envelope detector.

    Parameters
    ----------
    snr_db : float
        Per-sample SNR of an "on" chip in dB.
    n_bits : int, optional
        Number of random payload bits in the simulated frame.
    cfg : R2DConfig, optional
        Waveform numerology.
    rng : numpy.random.Generator, int or None, optional
        Random generator or seed.
    sfo_ppm : float, optional
        Sampling frequency offset of the device clock in ppm.
    track : bool, optional
        Enable chip-level time tracking at the device.

    Returns
    -------
    float
        Fraction of payload bits decoded incorrectly, with the frame start
        known to the device.
    """
    rng = np.random.default_rng(rng)
    payload = rng.integers(0, 2, n_bits).astype(np.uint8)
    rx = r2d_channel(prdch_encode(payload, cfg), snr_db, rng, sfo_ppm=sfo_ppm)
    return float(np.mean(r2d_demodulate(rx, n_bits, cfg, 0.0, track) != payload))
