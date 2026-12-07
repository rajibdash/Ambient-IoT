#!/usr/bin/env python3

"""Ambient IoT medium access control (MAC): paging, random access and segmentation.

Author: Rajib Dash

The Rel-19 MAC procedure starts when the reader receives a service request
from the core network:

1. **Paging.** The reader sends an A-IoT paging message that identifies the
   device, or group of devices, that must respond. It carries a transaction
   identifier, so a device that already answered does not respond again to a
   repeated paging, and assistance information that tells the device which
   access type and which resources to use.
2. **Random access.** A triggered device sends a random-ID message in an
   *access occasion* (a time/frequency resource). A set of occasions forms an
   access round. If two devices choose the same occasion, contention
   resolution fails and the reader indicates resources for re-access. With
   *contention-free* access the reader instead assigns each device a dedicated
   occasion.
3. **Data.** Upper-layer data can be segmented for D2R transmission. There are
   no sequence or segment numbers: the device only indicates whether
   segmentation is enabled and whether a segment is the last one, and the
   reader triggers the retransmission of a segment it did not receive.

Public API
----------
``PagingMessage``
    The paging message and its assistance information.
``AIoTDevice``
    MAC state of one device (identity, availability, completed transactions).
``AccessResult`` / ``run_random_access``
    Outcome of, and simulator for, the random access procedure.
``Segment`` / ``segment_d2r`` / ``reassemble`` / ``transfer_d2r``
    D2R segmentation, reassembly and reader-triggered retransmission.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np

__author__ = "Rajib Dash"

CONTENTION_BASED = "contention-based"
CONTENTION_FREE = "contention-free"
SEGMENT_HEADER_BITS = 2


@dataclass(frozen=True)
class PagingMessage:
    """A-IoT paging message sent by the reader.

    Attributes
    ----------
    transaction_id : int
        Identifies the service request. Devices remember the transactions they
        completed so that they ignore repeated paging for the same one.
    device_ids : frozenset of int or None
        Identifiers of the devices being triggered. ``None`` does not restrict
        by identifier.
    group_id : int or None
        Identifier of a group of devices being triggered. ``None`` does not
        restrict by group.
    n_occasions : int
        Number of access occasions in the first access round (contention-based
        access).
    dedicated : mapping of int to int, or None
        Contention-free access: the access occasion assigned to each device
        identifier. When set, only the listed devices are triggered.
    """

    transaction_id: int
    device_ids: Optional[FrozenSet[int]] = None
    group_id: Optional[int] = None
    n_occasions: int = 8
    dedicated: Optional[Mapping[int, int]] = None

    @property
    def access_type(self) -> str:
        """Access type the paged devices must use: contention-free or contention-based."""
        return CONTENTION_FREE if self.dedicated is not None else CONTENTION_BASED


@dataclass
class AIoTDevice:
    """MAC-layer state of one Ambient IoT device.

    Attributes
    ----------
    device_id : int
        Device identifier.
    group_id : int
        Group the device belongs to.
    available : bool
        ``False`` while the device is OFF (harvesting energy) and therefore
        cannot hear the reader.
    completed : set of int
        Transaction identifiers the device has already responded to.
    """

    device_id: int
    group_id: int = 0
    available: bool = True
    completed: Set[int] = field(default_factory=set)

    def is_triggered(self, paging: PagingMessage) -> bool:
        """Decide whether this device must respond to a paging message.

        Parameters
        ----------
        paging : PagingMessage
            The received paging message.

        Returns
        -------
        bool
            ``True`` if the device is available, has not already completed the
            transaction, and is addressed by the message (by dedicated
            resource, device identifier or group identifier; a message with no
            address triggers every device).
        """
        if not self.available or paging.transaction_id in self.completed:
            return False
        if paging.dedicated is not None:
            return self.device_id in paging.dedicated
        if paging.device_ids is not None and self.device_id not in paging.device_ids:
            return False
        return paging.group_id is None or paging.group_id == self.group_id


@dataclass
class AccessResult:
    """Outcome of a random access procedure.

    Attributes
    ----------
    access_type : str
        ``"contention-based"`` or ``"contention-free"``.
    identified : list of int
        Identifiers of the devices that completed access, in order.
    unresolved : list of int
        Identifiers of triggered devices that did not complete access.
    rounds : int
        Number of access rounds used.
    occasions : int
        Total number of access occasions offered.
    collisions : int
        Occasions chosen by more than one device.
    idle : int
        Occasions chosen by no device.
    random_ids : dict of int to int
        The random identifier each identified device used in its initial
        message.
    """

    access_type: str
    identified: List[int] = field(default_factory=list)
    unresolved: List[int] = field(default_factory=list)
    rounds: int = 0
    occasions: int = 0
    collisions: int = 0
    idle: int = 0
    random_ids: dict = field(default_factory=dict)

    @property
    def efficiency(self) -> float:
        """Identified devices per offered access occasion (0 if none were offered)."""
        return len(self.identified) / self.occasions if self.occasions else 0.0


def run_random_access(devices: Sequence[AIoTDevice], paging: PagingMessage, rng=None,
                      max_rounds: int = 64, random_id_bits: int = 16) -> AccessResult:
    """Simulate the A-IoT random access procedure that follows a paging message.

    Contention-based access: every triggered device picks one access occasion
    of the round at random and sends a random-ID message. An occasion used by
    exactly one device succeeds: the reader echoes the random ID and the
    device reports its identifier. Devices that collided fail contention
    resolution, and the reader triggers a re-access round sized at twice the
    number of collided occasions (each collision hides at least two devices).

    Contention-free access: every triggered device uses the occasion dedicated
    to it by the paging message, in a single round.

    Devices that complete access record the transaction identifier, so they do
    not respond to a later paging for the same transaction.

    Parameters
    ----------
    devices : sequence of AIoTDevice
        All devices in range of the reader.
    paging : PagingMessage
        The paging message that triggers the procedure.
    rng : numpy.random.Generator, int or None, optional
        Random generator or seed.
    max_rounds : int, optional
        Maximum number of access rounds before the reader gives up.
    random_id_bits : int, optional
        Size of the random identifier in the initial message.

    Returns
    -------
    AccessResult
        Identified and unresolved devices with access statistics.

    Raises
    ------
    ValueError
        If the paging message offers no access occasion.
    """
    if paging.n_occasions < 1:
        raise ValueError("a paging message must offer at least one access occasion")
    rng = np.random.default_rng(rng)
    result = AccessResult(paging.access_type)
    pending = [d for d in devices if d.is_triggered(paging)]
    n_occasions = paging.n_occasions
    while pending and result.rounds < max_rounds:
        if paging.dedicated is not None:
            labels = [paging.dedicated[d.device_id] for d in pending]
            choice = np.unique(labels, return_inverse=True)[1]
            n_occasions = int(choice.max()) + 1
        else:
            choice = rng.integers(0, n_occasions, len(pending))
        random_ids = rng.integers(0, 1 << random_id_bits, len(pending))
        users = np.bincount(choice, minlength=n_occasions)
        result.rounds += 1
        result.occasions += n_occasions
        result.collisions += int(np.sum(users > 1))
        result.idle += int(np.sum(users == 0))
        collided = []
        for device, occasion, random_id in zip(pending, choice, random_ids):
            if users[occasion] == 1:
                device.completed.add(paging.transaction_id)
                result.identified.append(device.device_id)
                result.random_ids[device.device_id] = int(random_id)
            else:
                collided.append(device)
        pending = collided
        if paging.dedicated is not None:
            break
        n_occasions = max(1, 2 * int(np.sum(users > 1)))
    result.unresolved = [d.device_id for d in pending]
    return result


@dataclass(frozen=True)
class Segment:
    """One D2R MAC segment.

    Attributes
    ----------
    data : bytes
        Segment payload.
    segmented : bool
        Indication that segmentation is enabled for the data block.
    last : bool
        Indication that this is the last segment of the data block.
    """

    data: bytes
    segmented: bool
    last: bool

    def to_bits(self) -> np.ndarray:
        """Serialise the segment for transmission on the PDRCH.

        Returns
        -------
        ndarray of uint8, shape (2 + 8 * len(data),)
            The two indication bits (segmentation enabled, last segment)
            followed by the payload bits. No sequence or segment number is
            included.
        """
        header = np.array([self.segmented, self.last], dtype=np.uint8)
        return np.concatenate([header, np.unpackbits(np.frombuffer(self.data, dtype=np.uint8))])

    @classmethod
    def from_bits(cls, bits: np.ndarray) -> "Segment":
        """Rebuild a segment from received bits (inverse of :meth:`to_bits`).

        Parameters
        ----------
        bits : array_like of {0, 1}, shape (2 + 8 * N,)
            Received segment bits.

        Returns
        -------
        Segment
            The decoded segment.

        Raises
        ------
        ValueError
            If the payload is not a whole number of bytes.
        """
        bits = np.asarray(bits, dtype=np.uint8)
        if bits.size < SEGMENT_HEADER_BITS or (bits.size - SEGMENT_HEADER_BITS) % 8:
            raise ValueError("a segment is 2 indication bits followed by whole payload bytes")
        return cls(np.packbits(bits[SEGMENT_HEADER_BITS:]).tobytes(), bool(bits[0]), bool(bits[1]))


def segment_d2r(data: bytes, max_segment_bytes: int) -> List[Segment]:
    """Segment an upper-layer data block for D2R transmission.

    Parameters
    ----------
    data : bytes
        Upper-layer data block.
    max_segment_bytes : int
        Largest payload one D2R transmission can carry (>= 1), for example as
        allowed by the device's accumulated energy.

    Returns
    -------
    list of Segment
        A single unsegmented segment if the block fits, otherwise consecutive
        segments with ``segmented=True`` and ``last=True`` on the final one.

    Raises
    ------
    ValueError
        If ``max_segment_bytes`` is smaller than 1.
    """
    if max_segment_bytes < 1:
        raise ValueError("max_segment_bytes must be >= 1")
    if len(data) <= max_segment_bytes:
        return [Segment(bytes(data), segmented=False, last=True)]
    chunks = [bytes(data[i:i + max_segment_bytes]) for i in range(0, len(data), max_segment_bytes)]
    return [Segment(c, segmented=True, last=i == len(chunks) - 1) for i, c in enumerate(chunks)]


def reassemble(segments: Sequence[Segment]) -> bytes:
    """Reassemble a data block from segments received in order.

    Parameters
    ----------
    segments : sequence of Segment
        All segments of one data block, in transmission order.

    Returns
    -------
    bytes
        The original data block.

    Raises
    ------
    ValueError
        If the sequence is empty, does not end with the last-segment
        indication, or contains that indication before the end.
    """
    if not segments or not segments[-1].last or any(s.last for s in segments[:-1]):
        raise ValueError("segments must end with exactly one last-segment indication")
    return b"".join(s.data for s in segments)


def transfer_d2r(data: bytes, max_segment_bytes: int, send: Callable[[Segment], Optional[Segment]],
                 max_attempts: int = 4) -> Tuple[Optional[bytes], int]:
    """Transfer a data block from device to reader with retransmissions.

    Segments are sent one at a time. Because there are no sequence numbers,
    the reader keeps them in order by triggering the retransmission of a
    segment it did not receive before asking for the next one.

    Parameters
    ----------
    data : bytes
        Upper-layer data block held by the device.
    max_segment_bytes : int
        Largest payload of one D2R transmission.
    send : callable
        Models one D2R transmission: takes the :class:`Segment` and returns the
        segment as received by the reader, or ``None`` if it was not received
        (for example a CRC failure).
    max_attempts : int, optional
        Transmissions allowed per segment before the transfer is abandoned.

    Returns
    -------
    data : bytes or None
        The reassembled data block, or ``None`` if a segment could not be
        delivered within ``max_attempts``.
    transmissions : int
        Total number of D2R transmissions used, including retransmissions.
    """
    received, transmissions = [], 0
    for segment in segment_d2r(data, max_segment_bytes):
        for _ in range(max_attempts):
            transmissions += 1
            delivered = send(segment)
            if delivered is not None:
                received.append(delivered)
                break
        else:
            return None, transmissions
    return reassemble(received), transmissions
