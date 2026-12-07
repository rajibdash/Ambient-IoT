#!/usr/bin/env python3

"""Tests of the end-to-end inventory workflow across all layers.

Author: Rajib Dash
"""
import numpy as np
import pytest

from ambient_iot.energy import EnergyHarvester
from ambient_iot.link_budget import AmbientLink
from ambient_iot.mac import PagingMessage
from ambient_iot.workflow import (InventoryConfig, affordable_segment_bytes, on_air_bits, paging_bits,
                                  run_inventory)

__author__ = "Rajib Dash"

# Device 1 is forward-link limited at about 21 m with the default reader, so
# 15 m keeps every device in coverage and 40 m leaves roughly half outside.
IN_COVERAGE_M = 15.0
BEYOND_COVERAGE_M = 40.0


def test_every_device_in_coverage_is_served():
    """Within range, all devices are paged, identified and deliver their data."""
    report = run_inventory(InventoryConfig(max_distance_m=IN_COVERAGE_M), rng=1)
    for stage in ("powered", "on", "paged", "identified", "delivered"):
        assert report.count(stage) == 20
    assert report.access.unresolved == []


def test_devices_beyond_the_forward_link_are_not_served():
    """A device is powered exactly when it is within the link-budget range."""
    report = run_inventory(InventoryConfig(max_distance_m=BEYOND_COVERAGE_M), rng=4)
    reach = AmbientLink.for_device("1").max_range_m()["range_m"]
    assert 0 < report.count("powered") < 20
    for record in report.records:
        assert record.powered == (record.distance_m <= reach)
        assert record.delivered == record.powered


def test_stages_are_passed_in_order():
    """No device reaches a later stage of the procedure without the earlier ones."""
    report = run_inventory(InventoryConfig(max_distance_m=BEYOND_COVERAGE_M), rng=2)
    for r in report.records:
        # Each stage implies the previous one: delivered -> identified -> paged -> on -> powered.
        assert r.delivered <= r.identified <= r.paged <= r.on <= r.powered
    assert report.count("identified") == len(report.access.identified)


def test_run_is_reproducible_for_a_given_seed():
    """The same seed gives the same per-device outcome."""
    config = InventoryConfig(max_distance_m=BEYOND_COVERAGE_M)
    assert run_inventory(config, rng=7).records == run_inventory(config, rng=7).records


def test_data_is_segmented_to_the_requested_size():
    """A 12-byte block needs two 8-byte segments, or one 12-byte segment."""
    two_segments = run_inventory(InventoryConfig(max_distance_m=IN_COVERAGE_M, max_segment_bytes=8), rng=1)
    one_segment = run_inventory(InventoryConfig(max_distance_m=IN_COVERAGE_M, max_segment_bytes=12), rng=1)
    assert two_segments.transmissions == 2 * 20
    assert one_segment.transmissions == 1 * 20


def test_low_snr_causes_reader_triggered_retransmissions():
    """Near the decoding threshold some segments fail their CRC and are sent again."""
    # A 60 dB noise figure puts devices at 9.5-10 m at about -2 to -1 dB peak
    # chip SNR, where the coded block error rate is tens of percent.
    config = InventoryConfig(min_distance_m=9.5, max_distance_m=10.0, link_overrides={"reader_nf_db": 60.0})
    report = run_inventory(config, rng=1)
    assert all(-2.5 < r.snr_db < -1.0 for r in report.records)
    assert report.transmissions > 2 * 20
    assert report.count("delivered") >= 17


def test_block_repetition_removes_the_retransmissions():
    """Four block repetitions add 6 dB, so the same link needs no retransmission."""
    config = InventoryConfig(min_distance_m=9.5, max_distance_m=10.0, repetitions=4,
                             link_overrides={"reader_nf_db": 60.0})
    report = run_inventory(config, rng=1)
    assert report.transmissions == 2 * 20
    assert report.count("delivered") == 20


def test_bpsk_data_transfer():
    """The workflow also runs with BPSK on the D2R link."""
    report = run_inventory(InventoryConfig(max_distance_m=IN_COVERAGE_M, modulation="bpsk"), rng=1)
    assert report.count("delivered") == 20


def test_reader_limits_segments_to_the_accumulated_energy():
    """With little stored energy the reader requests smaller segments, hence more of them."""
    # 1.25 nJ usable at 1 uW and 100 kbit/s pays for 125 bits on air: enough
    # for a 2-byte segment (110 bits) but not a 3-byte one (134 bits).
    small = EnergyHarvester(capacity_j=1e-8, on_threshold_j=2.25e-9, off_threshold_j=1e-9)
    report = run_inventory(InventoryConfig(max_distance_m=IN_COVERAGE_M, harvester=small), rng=1)
    assert {r.segment_bytes for r in report.records} == {2}
    assert report.transmissions == 6 * 20
    assert report.count("delivered") == 20


def test_device_without_enough_energy_for_any_segment_delivers_nothing():
    """A device that cannot afford even one byte is identified but sends no data."""
    # 0.5 nJ usable pays for 50 bits, less than the 86 bits of a 1-byte segment.
    tiny = EnergyHarvester(capacity_j=1e-8, on_threshold_j=1.5e-9, off_threshold_j=1e-9)
    report = run_inventory(InventoryConfig(max_distance_m=IN_COVERAGE_M, harvester=tiny), rng=1)
    assert report.count("identified") == 20
    assert report.count("delivered") == 0 and report.transmissions == 0


def test_device_c_is_unavailable_on_rf_energy_alone():
    """A 10 mW device harvesting only RF is almost never ON when it is paged."""
    report = run_inventory(InventoryConfig(device_type="C", max_distance_m=100.0), rng=1)
    assert report.count("powered") == 20
    assert report.count("on") == 0 and report.count("delivered") == 0


def test_device_c_works_with_an_additional_energy_source():
    """With a non-RF source and a larger storage, device C serves a 400 m area."""
    storage = EnergyHarvester(capacity_j=1e-2, on_threshold_j=5e-3, off_threshold_j=1e-3)
    config = InventoryConfig(device_type="C", max_distance_m=400.0, ambient_harvest_w=20e-3, harvester=storage)
    assert run_inventory(config, rng=1).count("delivered") == 20


def test_topology_and_scenario_change_the_coverage():
    """A UE reader, or an outdoor base station, powers fewer devices than an indoor base station."""
    served = {key: run_inventory(InventoryConfig(max_distance_m=20.0, topology=key[0], scenario=key[1]),
                                 rng=3).count("powered")
              for key in ((1, "D1"), (2, "D1"), (1, "D2"))}
    assert served[(1, "D1")] == 20
    assert served[(2, "D1")] < 20 and served[(1, "D2")] < 20


def test_empty_area():
    """With no device in the area nothing is transmitted."""
    report = run_inventory(InventoryConfig(n_devices=0), rng=1)
    assert report.records == [] and report.access.rounds == 0 and report.transmissions == 0


def test_summary_reports_every_stage():
    """The text summary has one line per stage with the device counts."""
    summary = run_inventory(InventoryConfig(n_devices=5, max_distance_m=IN_COVERAGE_M), rng=1).summary()
    lines = summary.splitlines()
    assert len(lines) == 5
    for line, keyword in zip(lines, ("powered", "ON when paged", "paging", "random access", "delivered")):
        assert keyword in line and "5 / 5" in line


def test_paging_bits_carry_transaction_and_occasions():
    """The paging payload is the transaction identifier then the occasion count, 8 bits each."""
    bits = paging_bits(PagingMessage(5, n_occasions=3))
    assert bits.tolist() == [0, 0, 0, 0, 0, 1, 0, 1] + [0, 0, 0, 0, 0, 0, 1, 1]
    with pytest.raises(ValueError):
        paging_bits(PagingMessage(256))
    with pytest.raises(ValueError):
        paging_bits(PagingMessage(1, n_occasions=300))


def test_on_air_bits_counts_preamble_coding_and_repetition():
    """A segment costs 8 preamble bits plus 3 coded bits per information bit, per repetition."""
    # Information bits of an n-byte segment: 2 indications + 8n payload + 16 CRC.
    assert on_air_bits(1, 1) == 8 + 3 * (2 + 8 + 16)
    assert on_air_bits(8, 2) == 8 + 3 * (2 + 64 + 16) * 2


def test_affordable_segment_is_capped_by_the_reader_and_by_energy():
    """The segment size is the reader's maximum unless the stored energy allows less."""
    config = InventoryConfig(max_segment_bytes=8)
    charged = EnergyHarvester(energy_j=5e-6, on=True)
    assert affordable_segment_bytes(charged, 1e-6, config) == 8
    # At 10 mW the same 4 uJ only pay for 40 bits on air: no segment fits.
    assert affordable_segment_bytes(charged, 10e-3, config) == 0
    assert affordable_segment_bytes(EnergyHarvester(), 1e-6, config) == 0


def test_unknown_device_type_is_rejected():
    """An unknown device type name raises KeyError."""
    with pytest.raises(KeyError):
        run_inventory(InventoryConfig(device_type="9"))


def test_distances_respect_the_configured_area():
    """Devices are placed between the minimum and maximum distance."""
    report = run_inventory(InventoryConfig(min_distance_m=3.0, max_distance_m=4.0), rng=5)
    distances = np.array([r.distance_m for r in report.records])
    assert distances.min() >= 3.0 and distances.max() <= 4.0
