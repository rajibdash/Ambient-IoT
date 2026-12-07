#!/usr/bin/env python3

"""Tests of the MAC layer: paging, random access, segmentation and retransmission.

Author: Rajib Dash
"""
import numpy as np
import pytest

from ambient_iot.mac import (CONTENTION_BASED, CONTENTION_FREE, AIoTDevice, PagingMessage, Segment, reassemble,
                             run_random_access, segment_d2r, transfer_d2r)

__author__ = "Rajib Dash"


def _devices(n, **kwargs):
    """Return ``n`` devices with identifiers 0..n-1."""
    return [AIoTDevice(i, **kwargs) for i in range(n)]


def test_paging_indicates_the_access_type():
    """Dedicated resources select contention-free access; otherwise it is contention-based."""
    assert PagingMessage(1).access_type == CONTENTION_BASED
    assert PagingMessage(1, dedicated={3: 0}).access_type == CONTENTION_FREE


def test_paging_addresses_all_devices_by_default():
    """A paging message without identifiers triggers every available device."""
    assert AIoTDevice(7, group_id=2).is_triggered(PagingMessage(1))


def test_paging_addresses_devices_by_identifier():
    """Only the listed device identifiers are triggered."""
    paging = PagingMessage(1, device_ids=frozenset({2, 5}))
    assert [d.device_id for d in _devices(8) if d.is_triggered(paging)] == [2, 5]


def test_paging_addresses_devices_by_group():
    """Only the devices of the paged group are triggered."""
    devices = [AIoTDevice(i, group_id=i % 3) for i in range(9)]
    paging = PagingMessage(1, group_id=1)
    assert [d.device_id for d in devices if d.is_triggered(paging)] == [1, 4, 7]
    both = PagingMessage(1, device_ids=frozenset({1, 2, 4}), group_id=1)
    assert [d.device_id for d in devices if d.is_triggered(both)] == [1, 4]


def test_unavailable_device_does_not_hear_the_paging():
    """A device in its OFF (harvesting) state is not triggered."""
    assert not AIoTDevice(1, available=False).is_triggered(PagingMessage(1))


def test_contention_based_access_identifies_every_device_exactly_once():
    """All triggered devices complete access and none is reported twice."""
    devices = _devices(60)
    result = run_random_access(devices, PagingMessage(1, n_occasions=32), rng=0)
    assert sorted(result.identified) == list(range(60))
    assert result.unresolved == []
    assert result.access_type == CONTENTION_BASED
    assert set(result.random_ids) == set(range(60))
    assert all(0 <= r < 2 ** 16 for r in result.random_ids.values())


def test_access_statistics_are_consistent():
    """Every offered occasion is idle, successful or collided."""
    result = run_random_access(_devices(100), PagingMessage(1, n_occasions=64), rng=1)
    assert result.occasions == result.idle + result.collisions + len(result.identified)
    assert result.efficiency == pytest.approx(len(result.identified) / result.occasions)


def test_access_efficiency_is_near_the_slotted_aloha_limit():
    """With one occasion per device about 1/e of the occasions succeed."""
    # Framed slotted ALOHA peaks at 1/e = 0.368 successes per occasion.
    result = run_random_access(_devices(400), PagingMessage(1, n_occasions=400), rng=2)
    assert 0.30 < result.efficiency < 0.45


def test_collisions_trigger_reader_controlled_re_access():
    """Devices that collide are resolved in later rounds indicated by the reader."""
    # Eight devices sharing a single occasion are certain to collide in round one.
    result = run_random_access(_devices(8), PagingMessage(1, n_occasions=1), rng=3)
    assert result.collisions >= 1 and result.rounds > 1
    assert sorted(result.identified) == list(range(8))


def test_single_device_accesses_without_collision():
    """One device in one occasion succeeds in the first round."""
    result = run_random_access(_devices(1), PagingMessage(1, n_occasions=1), rng=4)
    assert (result.rounds, result.occasions, result.collisions, result.idle) == (1, 1, 0, 0)
    assert result.efficiency == 1.0


def test_no_triggered_device_means_no_access_round():
    """If nobody is paged the reader spends no access occasion."""
    result = run_random_access(_devices(5, available=False), PagingMessage(1), rng=5)
    assert (result.identified, result.rounds, result.occasions, result.efficiency) == ([], 0, 0, 0.0)


def test_reader_gives_up_after_max_rounds():
    """Devices still colliding after max_rounds are reported as unresolved."""
    result = run_random_access(_devices(20), PagingMessage(1, n_occasions=1), rng=6, max_rounds=1)
    assert result.rounds == 1 and result.identified == []
    assert sorted(result.unresolved) == list(range(20))


def test_contention_free_access_uses_dedicated_occasions():
    """Devices with dedicated resources all succeed in one round without collisions."""
    devices = _devices(30)
    # Every third device (10 in total) gets its own occasion; the others are not paged.
    paging = PagingMessage(2, dedicated={i: 100 + i for i in range(0, 30, 3)})
    result = run_random_access(devices, paging, rng=7)
    assert result.access_type == CONTENTION_FREE
    assert result.identified == list(range(0, 30, 3))
    assert (result.rounds, result.occasions, result.collisions, result.idle) == (1, 10, 0, 0)
    assert result.efficiency == 1.0


def test_shared_dedicated_occasion_collides():
    """Assigning one dedicated occasion to two devices makes both fail."""
    result = run_random_access(_devices(3), PagingMessage(3, dedicated={0: 0, 1: 0, 2: 1}), rng=8)
    assert result.identified == [2]
    assert sorted(result.unresolved) == [0, 1] and result.collisions == 1


def test_devices_avoid_duplicate_responses_to_the_same_transaction():
    """A repeated paging with the same transaction identifier gets no second response."""
    devices = _devices(25)
    assert len(run_random_access(devices, PagingMessage(9, n_occasions=16), rng=9).identified) == 25
    # Same transaction identifier again (for example repeated by another reader): nobody answers.
    repeated = run_random_access(devices, PagingMessage(9, n_occasions=16), rng=9)
    assert repeated.identified == [] and repeated.occasions == 0
    # A new transaction identifier is a new service request, so everybody answers.
    assert len(run_random_access(devices, PagingMessage(10, n_occasions=16), rng=9).identified) == 25


def test_repeated_paging_collects_devices_that_were_unavailable():
    """Devices that were OFF answer a later paging of the same transaction; the others stay silent."""
    devices = _devices(20)
    for device in devices[:8]:
        device.available = False
    first = run_random_access(devices, PagingMessage(4, n_occasions=16), rng=10)
    assert sorted(first.identified) == list(range(8, 20))
    for device in devices:
        device.available = True
    second = run_random_access(devices, PagingMessage(4, n_occasions=16), rng=10)
    assert sorted(second.identified) == list(range(8))


def test_paging_must_offer_an_access_occasion():
    """A paging message with no access occasion is rejected."""
    with pytest.raises(ValueError):
        run_random_access(_devices(2), PagingMessage(1, n_occasions=0))


def test_small_data_block_is_not_segmented():
    """Data that fits one transmission is sent unsegmented and marked last."""
    assert segment_d2r(b"abc", 8) == [Segment(b"abc", segmented=False, last=True)]
    assert segment_d2r(b"", 8) == [Segment(b"", segmented=False, last=True)]


def test_large_data_block_is_segmented_with_a_last_indication():
    """Segments carry the segmentation indication and only the final one is marked last."""
    segments = segment_d2r(bytes(range(20)), 8)
    assert [len(s.data) for s in segments] == [8, 8, 4]
    assert all(s.segmented for s in segments)
    assert [s.last for s in segments] == [False, False, True]
    assert reassemble(segments) == bytes(range(20))


def test_segment_size_must_be_positive():
    """A segment must carry at least one byte."""
    with pytest.raises(ValueError):
        segment_d2r(b"abc", 0)


def test_segment_header_has_two_indications_and_no_sequence_number():
    """On air a segment is 2 indication bits plus its payload, nothing else."""
    segment = Segment(b"\xa5\x0f", segmented=True, last=False)
    bits = segment.to_bits()
    assert bits.size == 2 + 16              # two indication bits + two payload bytes
    assert list(bits[:2]) == [1, 0]         # segmentation enabled, not the last segment
    assert Segment.from_bits(bits) == segment
    assert Segment.from_bits(Segment(b"", False, True).to_bits()) == Segment(b"", False, True)


def test_malformed_segment_bits_are_rejected():
    """Segment bits must be the two indications followed by whole bytes."""
    with pytest.raises(ValueError):
        Segment.from_bits(np.ones(7, dtype=np.uint8))
    with pytest.raises(ValueError):
        Segment.from_bits(np.ones(1, dtype=np.uint8))


@pytest.mark.parametrize("segments", [
    [],
    [Segment(b"a", True, False)],
    [Segment(b"a", True, True), Segment(b"b", True, True)],
])
def test_reassembly_requires_exactly_one_last_segment_at_the_end(segments):
    """Reassembly fails without a final last-segment indication or with an early one."""
    with pytest.raises(ValueError):
        reassemble(segments)


def test_transfer_without_loss_uses_one_transmission_per_segment():
    """On a perfect link every segment is sent once."""
    data = bytes(range(50))
    received, transmissions = transfer_d2r(data, 16, send=lambda segment: segment)
    assert received == data and transmissions == 4


def test_reader_triggers_retransmission_of_a_lost_segment():
    """A segment the reader did not receive is sent again before the next one."""
    log = []

    def lossy(segment):
        """Lose the first transmission of every segment."""
        log.append(segment.data)
        return segment if log.count(segment.data) > 1 else None

    data = b"0123456789ABCDEFGHIJ"
    received, transmissions = transfer_d2r(data, 8, lossy)
    # Three segments, each sent twice, and strictly in order: no sequence
    # number is needed because the reader repeats a segment before moving on.
    assert received == data and transmissions == 6
    assert log == [b"01234567"] * 2 + [b"89ABCDEF"] * 2 + [b"GHIJ"] * 2


def test_transfer_is_abandoned_after_max_attempts():
    """If a segment never arrives the transfer stops and reports no data."""
    received, transmissions = transfer_d2r(b"0123456789", 4, send=lambda segment: None, max_attempts=3)
    assert received is None and transmissions == 3
