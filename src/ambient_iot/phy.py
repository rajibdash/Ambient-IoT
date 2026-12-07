#!/usr/bin/env python3

"""Ambient IoT device-to-reader (D2R) physical layer: the PDRCH.

Author: Rajib Dash

The physical device-to-reader channel (PDRCH) carries data from an Ambient IoT
device to its reader. Following the 3GPP Rel-19 design this module models:

* **Modulation**: On-Off Keying (OOK) and binary phase-shift keying (BPSK).
* **Line coding**: Manchester coding (one bit becomes two chips).
* **Channel coding**: the LTE convolutional code (see :mod:`ambient_iot.coding`).
* **Coverage extension**: block-level repetition within one PDRCH transmission.
* **Framing**: a known preamble and a CRC-16 for error detection.

Two receivers are provided: a coherent one (channel phase known) and a
non-coherent envelope detector (OOK only, since BPSK puts the information in
the carrier phase).

Public API
----------
Framing
    ``crc16_ccitt``, ``build_frame``, ``check_frame``
Line coding and modulation
    ``manchester_encode``, ``modulate``, ``manchester_soft``, ``manchester_decode``
Channel
    ``backscatter_channel``
Uncoded bit error rate
    ``ber_theory``, ``simulate_ber``
Coded PDRCH chain
    ``pdrch_encode``, ``pdrch_decode``, ``simulate_bler``

Throughout, ``snr_db`` is the *peak chip SNR* ``a^2 / sigma^2``: received
amplitude ``a`` of a reflecting ("on") chip against complex noise CN(0, sigma^2).
"""
from __future__ import annotations

from math import erfc, exp, sqrt

import numpy as np

from .coding import RATE_INV, combine_repetitions, conv_decode, conv_encode, repeat_blocks

__author__ = "Rajib Dash"

PREAMBLE = np.array([1, 0, 1, 1, 0, 0, 1, 0], dtype=np.uint8)
MODULATIONS = ("ook", "bpsk")
CRC_BITS = 16


def _check_modulation(modulation: str, coherent: bool = True) -> None:
    """Validate a modulation name and its compatibility with the detector.

    Parameters
    ----------
    modulation : str
        ``"ook"`` or ``"bpsk"``.
    coherent : bool, optional
        Whether the receiver knows the channel phase.

    Raises
    ------
    ValueError
        If the modulation is unknown, or BPSK is paired with envelope detection.
    """
    if modulation not in MODULATIONS:
        raise ValueError(f"modulation must be one of {MODULATIONS}, got {modulation!r}")
    if modulation == "bpsk" and not coherent:
        raise ValueError("BPSK carries the data in the carrier phase and needs coherent detection")


def crc16_ccitt(bits: np.ndarray) -> np.ndarray:
    """Compute the CRC-16/CCITT-FALSE checksum of a bit sequence.

    Parameters
    ----------
    bits : array_like of {0, 1}, shape (N,)
        Bits to protect, most significant bit first.

    Returns
    -------
    ndarray of uint8, shape (16,)
        The CRC (polynomial 0x1021, initial value 0xFFFF), MSB first.
    """
    reg = 0xFFFF
    for b in bits:
        top = ((reg >> 15) & 1) ^ int(b)
        reg = (reg << 1) & 0xFFFF
        if top:
            reg ^= 0x1021
    return np.array([(reg >> (15 - i)) & 1 for i in range(16)], dtype=np.uint8)


def build_frame(payload: np.ndarray) -> np.ndarray:
    """Build an uncoded D2R frame: preamble, payload, then CRC-16.

    Parameters
    ----------
    payload : array_like of {0, 1}, shape (N,)
        Payload bits.

    Returns
    -------
    ndarray of uint8, shape (8 + N + 16,)
        ``PREAMBLE | payload | CRC-16(payload)``.
    """
    payload = np.asarray(payload, dtype=np.uint8)
    return np.concatenate([PREAMBLE, payload, crc16_ccitt(payload)])


def check_frame(frame: np.ndarray, payload_len: int):
    """Extract the payload from an uncoded frame and verify its CRC.

    Parameters
    ----------
    frame : ndarray of {0, 1}
        Received frame as produced by :func:`build_frame`.
    payload_len : int
        Number of payload bits in the frame.

    Returns
    -------
    payload : ndarray of uint8, shape (payload_len,)
        The received payload bits.
    crc_ok : bool
        ``True`` if the received CRC matches the one recomputed from ``payload``.
    """
    body = frame[len(PREAMBLE):]
    payload, crc = body[:payload_len], body[payload_len:payload_len + CRC_BITS]
    return payload, bool(np.array_equal(crc16_ccitt(payload), crc))


def manchester_encode(bits: np.ndarray) -> np.ndarray:
    """Manchester line-code bits into chips (IEEE 802.3 convention).

    Parameters
    ----------
    bits : array_like of {0, 1}, shape (..., N)
        Bits to encode.

    Returns
    -------
    ndarray of uint8, shape (..., 2 * N)
        Chips, with bit 1 mapped to ``(0, 1)`` and bit 0 to ``(1, 0)``. Every bit
        therefore has a mid-bit transition, which gives a DC-free signal and
        lets the receiver compare two half-symbols instead of using a threshold.
    """
    bits = np.asarray(bits, dtype=np.uint8)
    return np.stack([1 - bits, bits], axis=-1).reshape(bits.shape[:-1] + (-1,))


def modulate(chips: np.ndarray, modulation: str = "ook") -> np.ndarray:
    """Map chips to baseband D2R symbols.

    Parameters
    ----------
    chips : array_like of {0, 1}
        Line-coded chips.
    modulation : {"ook", "bpsk"}, optional
        OOK maps chips to amplitudes ``{0, 1}`` (absorb / reflect); BPSK maps
        them to ``{-1, +1}`` (two reflection phases 180 degrees apart).

    Returns
    -------
    ndarray of float
        Real-valued symbols with the same shape as ``chips``.

    Raises
    ------
    ValueError
        If ``modulation`` is not supported.
    """
    _check_modulation(modulation)
    chips = np.asarray(chips, dtype=float)
    return chips if modulation == "ook" else 2.0 * chips - 1.0


def backscatter_channel(chips: np.ndarray, snr_db: float, rng=None):
    """Pass D2R symbols through a static, noisy backscatter channel.

    The reader is assumed to have removed the carrier leakage (DC), so the
    received signal is the device's symbols scaled by one complex gain.

    Parameters
    ----------
    chips : array_like
        OOK chips or symbols from :func:`modulate`; any shape.
    snr_db : float
        Peak chip SNR ``a^2 / sigma^2`` in dB.
    rng : numpy.random.Generator, int or None, optional
        Random generator or seed.

    Returns
    -------
    rx : ndarray of complex
        ``a * h * chips + noise`` with unit-variance complex Gaussian noise.
    h : complex
        The unit-magnitude channel coefficient (uniformly random phase), which a
        coherent receiver passes to :func:`manchester_decode`.
    """
    rng = np.random.default_rng(rng)
    chips = np.asarray(chips)
    a = 10 ** (snr_db / 20)
    h = np.exp(2j * np.pi * rng.random())
    noise = (rng.standard_normal(chips.shape) + 1j * rng.standard_normal(chips.shape)) / np.sqrt(2)
    return a * h * chips + noise, h


def manchester_soft(rx: np.ndarray, h: complex | None = None, modulation: str = "ook") -> np.ndarray:
    """Compute a soft decision for every Manchester-coded bit.

    Parameters
    ----------
    rx : ndarray of complex, shape (..., 2 * N)
        Received chips.
    h : complex or None, optional
        Channel coefficient for coherent detection. ``None`` selects the
        non-coherent envelope detector.
    modulation : {"ook", "bpsk"}, optional
        Modulation used by the device.

    Returns
    -------
    ndarray of float, shape (..., N)
        Second-half metric minus first-half metric; positive means bit 1. The
        magnitude grows with reliability, so the values can be fed directly to
        :func:`ambient_iot.coding.conv_decode`.

    Raises
    ------
    ValueError
        If the modulation is unknown or BPSK is used without ``h``.
    """
    _check_modulation(modulation, coherent=h is not None)
    rx = np.asarray(rx)
    pairs = rx.reshape(rx.shape[:-1] + (-1, 2))
    if h is None:
        metric = np.abs(pairs)
    else:
        metric = np.real(pairs * np.conj(h) / abs(h))
    return metric[..., 1] - metric[..., 0]


def manchester_decode(rx: np.ndarray, h: complex | None = None, modulation: str = "ook") -> np.ndarray:
    """Hard-decide Manchester-coded bits by comparing the two half-symbols.

    Parameters
    ----------
    rx : ndarray of complex, shape (..., 2 * N)
        Received chips.
    h : complex or None, optional
        Channel coefficient (coherent detection) or ``None`` (envelope detection).
    modulation : {"ook", "bpsk"}, optional
        Modulation used by the device.

    Returns
    -------
    ndarray of uint8, shape (..., N)
        Decoded bits.

    Raises
    ------
    ValueError
        If the modulation is unknown or BPSK is used without ``h``.
    """
    return (manchester_soft(rx, h, modulation) > 0).astype(np.uint8)


def ber_theory(snr_db: float, coherent: bool, modulation: str = "ook") -> float:
    """Closed-form bit error rate of uncoded Manchester-coded D2R transmission.

    Parameters
    ----------
    snr_db : float
        Peak chip SNR in dB.
    coherent : bool
        ``True`` for the coherent detector, ``False`` for envelope detection.
    modulation : {"ook", "bpsk"}, optional
        Modulation used by the device.

    Returns
    -------
    float
        With ``g`` the linear SNR: ``Q(sqrt(g))`` for coherent OOK,
        ``0.5 * exp(-g / 2)`` for envelope-detected OOK, and ``Q(2 * sqrt(g))``
        for coherent BPSK (6 dB better than OOK at equal peak amplitude because
        the two half-symbols are antipodal instead of on/off).

    Raises
    ------
    ValueError
        If the modulation is unknown or BPSK is paired with envelope detection.
    """
    _check_modulation(modulation, coherent)
    snr = 10 ** (snr_db / 10)
    if not coherent:
        return 0.5 * exp(-snr / 2)
    if modulation == "bpsk":
        return 0.5 * erfc(sqrt(2 * snr))
    return 0.5 * erfc(sqrt(snr) / sqrt(2))


def simulate_ber(snr_db: float, n_bits: int = 200_000, coherent: bool = True, rng=None,
                 modulation: str = "ook") -> float:
    """Monte-Carlo bit error rate of uncoded Manchester-coded D2R transmission.

    Parameters
    ----------
    snr_db : float
        Peak chip SNR in dB.
    n_bits : int, optional
        Number of random bits to simulate.
    coherent : bool, optional
        ``True`` for the coherent detector, ``False`` for envelope detection.
    rng : numpy.random.Generator, int or None, optional
        Random generator or seed.
    modulation : {"ook", "bpsk"}, optional
        Modulation used by the device.

    Returns
    -------
    float
        Fraction of bits decoded incorrectly.

    Raises
    ------
    ValueError
        If the modulation is unknown or BPSK is paired with envelope detection.
    """
    _check_modulation(modulation, coherent)
    rng = np.random.default_rng(rng)
    bits = rng.integers(0, 2, n_bits).astype(np.uint8)
    rx, h = backscatter_channel(modulate(manchester_encode(bits), modulation), snr_db, rng)
    return float(np.mean(manchester_decode(rx, h if coherent else None, modulation) != bits))


def pdrch_encode(payload: np.ndarray, repetitions: int = 1, modulation: str = "ook") -> np.ndarray:
    """Run the full PDRCH transmit chain for one or more transport blocks.

    The chain is: attach CRC-16, LTE convolutional encoding, block-level
    repetition, prepend the (uncoded) preamble, Manchester line coding and
    finally OOK or BPSK modulation.

    Parameters
    ----------
    payload : array_like of {0, 1}, shape (..., P)
        Payload bits; a leading dimension encodes several blocks at once.
    repetitions : int, optional
        Block-level repetition factor (>= 1).
    modulation : {"ook", "bpsk"}, optional
        D2R modulation.

    Returns
    -------
    ndarray of float, shape (..., 2 * (8 + 3 * (P + 16) * repetitions))
        Baseband symbols ready for :func:`backscatter_channel`.

    Raises
    ------
    ValueError
        If ``repetitions`` is smaller than 1 or the modulation is unknown.
    """
    payload = np.asarray(payload, dtype=np.uint8)
    blocks = payload.reshape(-1, payload.shape[-1])
    crc = np.stack([crc16_ccitt(b) for b in blocks])
    coded = repeat_blocks(conv_encode(np.concatenate([blocks, crc], axis=1)), repetitions)
    preamble = np.broadcast_to(PREAMBLE, (blocks.shape[0], PREAMBLE.size))
    chips = manchester_encode(np.concatenate([preamble, coded], axis=1))
    return modulate(chips, modulation).reshape(payload.shape[:-1] + (-1,))


def pdrch_decode(rx: np.ndarray, payload_len: int, repetitions: int = 1, h: complex | None = None,
                 modulation: str = "ook"):
    """Run the full PDRCH receive chain (inverse of :func:`pdrch_encode`).

    The chain is: soft Manchester detection, preamble removal, soft combining
    of the block repetitions, Viterbi decoding and a CRC-16 check.

    Parameters
    ----------
    rx : ndarray of complex, shape (..., L)
        Received symbols.
    payload_len : int
        Number of payload bits ``P`` per block.
    repetitions : int, optional
        Block-level repetition factor used by the device.
    h : complex or None, optional
        Channel coefficient (coherent detection) or ``None`` (envelope detection).
    modulation : {"ook", "bpsk"}, optional
        D2R modulation.

    Returns
    -------
    payload : ndarray of uint8, shape (..., P)
        Decoded payload bits.
    crc_ok : bool or ndarray of bool, shape (...)
        Whether each block passed its CRC. A plain ``bool`` for a single block.

    Raises
    ------
    ValueError
        If the length of ``rx`` does not match ``payload_len`` and
        ``repetitions``, or the modulation/detector combination is invalid.
    """
    soft = manchester_soft(rx, h, modulation)
    n_info = payload_len + CRC_BITS
    if soft.shape[-1] != PREAMBLE.size + RATE_INV * n_info * repetitions:
        raise ValueError("received length does not match payload_len and repetitions")
    block = conv_decode(combine_repetitions(soft[..., PREAMBLE.size:], repetitions))
    payload = block[..., :payload_len]
    rows = block.reshape(-1, n_info)
    ok = np.array([np.array_equal(crc16_ccitt(r[:payload_len]), r[payload_len:]) for r in rows])
    return payload, (bool(ok[0]) if block.ndim == 1 else ok.reshape(block.shape[:-1]))


def simulate_bler(snr_db: float, payload_len: int = 96, n_blocks: int = 200, repetitions: int = 1,
                  coherent: bool = True, modulation: str = "ook", rng=None) -> float:
    """Monte-Carlo block error rate of the coded PDRCH chain.

    Parameters
    ----------
    snr_db : float
        Peak chip SNR in dB.
    payload_len : int, optional
        Payload bits per block.
    n_blocks : int, optional
        Number of random blocks to simulate.
    repetitions : int, optional
        Block-level repetition factor.
    coherent : bool, optional
        ``True`` for the coherent detector, ``False`` for envelope detection.
    modulation : {"ook", "bpsk"}, optional
        D2R modulation.
    rng : numpy.random.Generator, int or None, optional
        Random generator or seed.

    Returns
    -------
    float
        Fraction of blocks that failed the CRC or were decoded incorrectly.

    Raises
    ------
    ValueError
        If the modulation is unknown or BPSK is paired with envelope detection.
    """
    _check_modulation(modulation, coherent)
    rng = np.random.default_rng(rng)
    payload = rng.integers(0, 2, (n_blocks, payload_len)).astype(np.uint8)
    rx, h = backscatter_channel(pdrch_encode(payload, repetitions, modulation), snr_db, rng)
    decoded, ok = pdrch_decode(rx, payload_len, repetitions, h if coherent else None, modulation)
    return float(np.mean(~ok | np.any(decoded != payload, axis=1)))
