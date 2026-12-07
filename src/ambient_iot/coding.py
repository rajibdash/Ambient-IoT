#!/usr/bin/env python3

"""Channel coding for the Ambient IoT device-to-reader (D2R) link.

Author: Rajib Dash

3GPP adopted, for the physical device-to-reader channel (PDRCH), a convolutional
code that reuses the generator polynomials of the LTE convolutional code, plus
block-level repetition on top of it to extend the limited D2R coverage.

This module implements both:

* the LTE rate-1/3, constraint-length-7 code with generators 133, 171, 165
  (octal), encoded tail-biting as in LTE (TS 36.212) so no tail bits are spent,
* a soft-input Viterbi decoder for that code,
* block-level repetition and the matching soft combiner.

Public API
----------
``conv_encode(bits)``
    Tail-biting rate-1/3 encoder.
``conv_decode(soft, wrap=48)``
    Soft-input Viterbi decoder (also accepts hard decisions mapped to +/-1).
``repeat_blocks(coded, repetitions)``
    Repeat a whole coded block ``repetitions`` times.
``combine_repetitions(soft, repetitions)``
    Soft-combine the repetitions back into one block.

All functions operate on the last axis, so a leading batch dimension is allowed.
"""
from __future__ import annotations

import numpy as np

__author__ = "Rajib Dash"

CONSTRAINT_LENGTH = 7
GENERATORS_OCTAL = (0o133, 0o171, 0o165)
RATE_INV = len(GENERATORS_OCTAL)
N_STATES = 1 << (CONSTRAINT_LENGTH - 1)


def _parity(x: np.ndarray) -> np.ndarray:
    """Return the bit parity of each (at most 8-bit) integer in ``x``."""
    x = x ^ (x >> 4)
    x = x ^ (x >> 2)
    x = x ^ (x >> 1)
    return x & 1


def _build_trellis():
    """Pre-compute the trellis tables used by :func:`conv_decode`.

    The state is the six previous input bits with the most recent one as MSB.

    Returns
    -------
    pred : ndarray, shape (64, 2)
        The two predecessor states of every state.
    branch : ndarray, shape (64, 2)
        3-bit output label (first generator as MSB) on each incoming branch.
    signs : ndarray, shape (8, 3)
        Antipodal (+1 for bit 1, -1 for bit 0) version of every output label.
    """
    states = np.arange(N_STATES)
    out = np.zeros((N_STATES, 2), dtype=np.int64)
    for u in (0, 1):
        reg = (u << (CONSTRAINT_LENGTH - 1)) | states
        for g in GENERATORS_OCTAL:
            out[:, u] = (out[:, u] << 1) | _parity(reg & g)
    pred = ((states & (N_STATES // 2 - 1))[:, None] << 1) | np.array([0, 1])
    branch = out[pred, (states >> (CONSTRAINT_LENGTH - 2))[:, None]]
    labels = np.arange(1 << RATE_INV)[:, None] >> np.arange(RATE_INV - 1, -1, -1)
    return pred, branch, 2.0 * (labels & 1) - 1.0


_PRED, _BRANCH, _SIGNS = _build_trellis()


def conv_encode(bits: np.ndarray) -> np.ndarray:
    """Encode with the LTE rate-1/3 tail-biting convolutional code.

    Parameters
    ----------
    bits : array_like of {0, 1}, shape (..., K)
        Information bits (typically payload plus CRC). ``K`` must be >= 1.

    Returns
    -------
    ndarray of uint8, shape (..., 3 * K)
        Coded bits ordered ``d0[0], d1[0], d2[0], d0[1], ...`` where ``d0``,
        ``d1`` and ``d2`` are the outputs of generators 133, 171 and 165.

    Raises
    ------
    ValueError
        If ``bits`` is empty.

    Notes
    -----
    Tail-biting means the shift register starts in the state it ends in, which
    is equivalent to a circular convolution of the input with each generator.
    """
    bits = np.asarray(bits, dtype=np.uint8)
    if bits.shape[-1] == 0:
        raise ValueError("conv_encode needs at least one information bit")
    out = np.zeros(bits.shape + (RATE_INV,), dtype=np.uint8)
    for i, g in enumerate(GENERATORS_OCTAL):
        for delay in range(CONSTRAINT_LENGTH):
            if (g >> (CONSTRAINT_LENGTH - 1 - delay)) & 1:
                out[..., i] ^= np.roll(bits, delay, axis=-1)
    return out.reshape(bits.shape[:-1] + (-1,))


def conv_decode(soft: np.ndarray, wrap: int = 48) -> np.ndarray:
    """Viterbi-decode the LTE rate-1/3 tail-biting convolutional code.

    Parameters
    ----------
    soft : array_like of float, shape (..., 3 * K)
        Soft values for the coded bits, positive meaning "bit 1". Any positive
        scaling is acceptable; hard decisions can be passed as ``2 * bits - 1``.
    wrap : int, optional
        Number of trellis steps the received block is cyclically extended by on
        each side. The decoder starts with all states equally likely, so the
        extension lets the path metrics converge to the tail-biting state. About
        seven constraint lengths (the default) is close to maximum likelihood.

    Returns
    -------
    ndarray of uint8, shape (..., K)
        Decoded information bits.

    Raises
    ------
    ValueError
        If the last axis is empty or not a multiple of 3, or ``wrap`` is negative.
    """
    soft = np.asarray(soft, dtype=float)
    n = soft.shape[-1]
    if n == 0 or n % RATE_INV:
        raise ValueError(f"coded length must be a positive multiple of {RATE_INV}, got {n}")
    if wrap < 0:
        raise ValueError("wrap must be non-negative")
    k = n // RATE_INV
    y = soft.reshape(-1, k, RATE_INV)
    n_blocks = y.shape[0]
    steps = np.arange(-wrap, k + wrap) % k
    corr = y[:, steps, :] @ _SIGNS.T

    metric = np.zeros((n_blocks, N_STATES))
    decisions = np.empty((steps.size, n_blocks, N_STATES), dtype=np.uint8)
    for t in range(steps.size):
        cand = metric[:, _PRED] + corr[:, t][:, _BRANCH]
        take = cand[..., 1] > cand[..., 0]
        decisions[t] = take
        metric = np.where(take, cand[..., 1], cand[..., 0])

    rows = np.arange(n_blocks)
    state = metric.argmax(axis=1)
    bits = np.empty((n_blocks, steps.size), dtype=np.uint8)
    for t in range(steps.size - 1, -1, -1):
        bits[:, t] = state >> (CONSTRAINT_LENGTH - 2)
        state = _PRED[state, decisions[t, rows, state]]
    return bits[:, wrap:wrap + k].reshape(soft.shape[:-1] + (k,))


def repeat_blocks(coded: np.ndarray, repetitions: int) -> np.ndarray:
    """Apply block-level repetition to a coded block.

    Parameters
    ----------
    coded : array_like, shape (..., N)
        Coded block.
    repetitions : int
        Number of times the whole block is transmitted (>= 1).

    Returns
    -------
    ndarray, shape (..., N * repetitions)
        The block followed by ``repetitions - 1`` copies of itself.

    Raises
    ------
    ValueError
        If ``repetitions`` is smaller than 1.
    """
    if repetitions < 1:
        raise ValueError("repetitions must be >= 1")
    coded = np.asarray(coded)
    return np.tile(coded, (1,) * (coded.ndim - 1) + (repetitions,))


def combine_repetitions(soft: np.ndarray, repetitions: int) -> np.ndarray:
    """Soft-combine block-level repetitions (inverse of :func:`repeat_blocks`).

    Parameters
    ----------
    soft : array_like of float, shape (..., N * repetitions)
        Soft values of the repeated block.
    repetitions : int
        Number of repetitions used at the transmitter (>= 1).

    Returns
    -------
    ndarray of float, shape (..., N)
        Sum of the soft values over the repetitions. In white noise this gives
        a ``10 * log10(repetitions)`` dB SNR gain.

    Raises
    ------
    ValueError
        If ``repetitions`` is smaller than 1 or does not divide the length.
    """
    soft = np.asarray(soft, dtype=float)
    if repetitions < 1 or soft.shape[-1] % repetitions:
        raise ValueError("soft length must be a multiple of repetitions (>= 1)")
    return soft.reshape(soft.shape[:-1] + (repetitions, -1)).sum(axis=-2)
