#!/usr/bin/env python3

"""Tests of the device types and the extended link budget.

Author: Rajib Dash
"""
import pytest

from ambient_iot.devices import ACTIVE, BACKSCATTER, DEVICE_TYPES, DeviceType, get_device
from ambient_iot.link_budget import (SCENARIO_DESCRIPTION, TOPOLOGY_READER, AmbientLink, deployment_overrides,
                                     fspl_db)

__author__ = "Rajib Dash"


@pytest.mark.parametrize("name,technology,peak_power_w,amplification,scenario", [
    ("1", BACKSCATTER, (1e-6, 1e-6), False, "indoor"),
    ("2a", BACKSCATTER, (100e-6, 500e-6), True, "indoor/outdoor"),
    ("2b", ACTIVE, (100e-6, 500e-6), True, "indoor/outdoor"),
    ("C", ACTIVE, (1e-3, 10e-3), True, "indoor/outdoor"),
])
def test_device_catalogue_matches_classification(name, technology, peak_power_w, amplification, scenario):
    """Each device type has the technology, peak power, amplification and scenario of the 3GPP table."""
    device = DEVICE_TYPES[name]
    assert device.name == name
    assert device.technology == technology
    assert device.peak_power_w == peak_power_w
    assert device.amplification is amplification
    assert device.scenario == scenario
    assert device.energy_storage is True
    assert device.max_sfo_ppm == 1e5
    assert device.is_active is (technology == ACTIVE)


def test_catalogue_lists_exactly_the_four_device_types():
    """The catalogue holds device types 1, 2a, 2b and C."""
    assert list(DEVICE_TYPES) == ["1", "2a", "2b", "C"]


def test_active_devices_have_rel20_transmit_power_ranges():
    """Device 2b transmits -20 to -10 dBm and device C -3 to 5 dBm; backscatter devices do not transmit."""
    assert DEVICE_TYPES["2b"].tx_power_dbm == (-20.0, -10.0)
    assert DEVICE_TYPES["C"].tx_power_dbm == (-3.0, 5.0)
    assert DEVICE_TYPES["1"].tx_power_dbm is None and DEVICE_TYPES["2a"].tx_power_dbm is None


def test_only_amplified_backscatter_has_reflection_gain():
    """Only device 2a has a reflection amplifier."""
    assert DEVICE_TYPES["2a"].reflection_gain_db > 0
    assert all(DEVICE_TYPES[n].reflection_gain_db == 0 for n in ("1", "2b", "C"))


def test_get_device_lookup():
    """Lookup is case-insensitive, passes DeviceType instances through and rejects unknown names."""
    assert get_device("c") is DEVICE_TYPES["C"]
    assert get_device("2A") is DEVICE_TYPES["2a"]
    assert get_device(1) is DEVICE_TYPES["1"]
    custom = DeviceType("X", BACKSCATTER, (1e-6, 1e-6), False, 1e5, "indoor")
    assert get_device(custom) is custom
    with pytest.raises(KeyError):
        get_device("3")


def test_default_link_is_unchanged():
    """The default backscatter link keeps its original 21.1 m forward-limited range."""
    r = AmbientLink().max_range_m()
    # 30 dBm + 6 dBi + 2 dBi minus the free-space loss falls to the -20 dBm
    # power-up threshold at 21.06 m, well before the reader's SNR limit (105 m).
    assert r["range_m"] == pytest.approx(21.06, abs=0.01)
    assert r["d2r_limited_m"] == pytest.approx(105.47, abs=0.01)
    assert r["backscatter_limited_m"] == r["d2r_limited_m"]


def test_device_1_link_equals_default_link():
    """Building the link for device 1 in topology 1 / D1 gives the default link."""
    assert AmbientLink.for_device("1") == AmbientLink()


def test_active_link_falls_20db_per_decade():
    """An active device's D2R link is one-way, so it loses 20 dB per decade."""
    link = AmbientLink.for_device("2b")
    assert link.is_active
    assert link.snr_db(1, 1) - link.snr_db(10, 10) == pytest.approx(20.0)
    # The device generates its own carrier, so the activator distance is irrelevant.
    assert link.snr_db(1, 50) == link.snr_db(999, 50)


def test_active_power_budget():
    """Received power is device power plus both antenna gains minus the path loss."""
    link = AmbientLink.for_device("C", device_tx_power_dbm=0.0)
    assert link.active_power_dbm(100.0) == pytest.approx(0.0 + 2.0 + 6.0 - fspl_db(100.0, 900e6))
    assert link.d2r_power_dbm(1.0, 100.0) == link.active_power_dbm(100.0)


def test_active_power_requires_an_active_device():
    """A backscatter link has no active transmit power."""
    link = AmbientLink()
    assert not link.is_active
    with pytest.raises(ValueError):
        link.active_power_dbm(10.0)


def test_active_device_defaults_to_maximum_power():
    """Without an explicit power the top of the device's range is used."""
    assert AmbientLink.for_device("2b").device_tx_power_dbm == -10.0
    assert AmbientLink.for_device("2b", device_tx_power_dbm=-20.0).device_tx_power_dbm == -20.0
    assert AmbientLink.for_device("1", device_tx_power_dbm=-20.0).device_tx_power_dbm is None


def test_reflection_amplifier_adds_its_gain_to_the_backscatter_link():
    """Device 2a's D2R SNR exceeds device 1's by exactly the reflection gain."""
    plain, amplified = AmbientLink.for_device("1"), AmbientLink.for_device("2a")
    gain = DEVICE_TYPES["2a"].reflection_gain_db
    assert amplified.snr_db(10, 10) - plain.snr_db(10, 10) == pytest.approx(gain)
    assert amplified.snr_db(1, 1) - amplified.snr_db(10, 10) == pytest.approx(40.0)


def test_coverage_grows_with_device_capability():
    """Device 1 has the shortest range and the active devices the longest."""
    ranges = {n: AmbientLink.for_device(n).max_range_m() for n in DEVICE_TYPES}
    assert ranges["1"]["range_m"] < ranges["2a"]["range_m"] < ranges["2b"]["range_m"]
    assert ranges["2b"]["range_m"] <= ranges["C"]["range_m"]
    assert ranges["2a"]["d2r_limited_m"] < ranges["2b"]["d2r_limited_m"] < ranges["C"]["d2r_limited_m"]


@pytest.mark.parametrize("name", ["2b", "C"])
@pytest.mark.parametrize("distance_m", [50.0, 500.0])
def test_active_devices_cover_the_rel20_evaluation_distances(name, distance_m):
    """Even at minimum transmit power the active devices close the link at 50 to 500 m in free space."""
    link = AmbientLink.for_device(name, device_tx_power_dbm=DEVICE_TYPES[name].tx_power_dbm[0])
    assert link.is_powered(distance_m)
    assert link.snr_db(distance_m, distance_m) >= link.required_snr_db


def test_topology_2_uses_a_ue_class_reader():
    """With a UE reader the transmit power and antenna gains drop, shortening the range."""
    assert deployment_overrides(1, "D1") == {}
    ue = AmbientLink.for_device("1", topology=2)
    assert (ue.tx_power_dbm, ue.tx_gain_dbi, ue.rx_gain_dbi, ue.reader_nf_db) == (23.0, 0.0, 0.0, 9.0)
    assert ue.max_range_m()["range_m"] < AmbientLink.for_device("1", topology=1).max_range_m()["range_m"]


def test_scenario_d2_adds_penetration_loss_for_a_base_station_reader():
    """An outdoor base station pays 20 dB per hop; an indoor UE reader does not."""
    outdoor = AmbientLink.for_device("1", topology=1, scenario="D2")
    assert outdoor.extra_loss_db == 20.0
    # The forward link limits device 1 and falls 20 dB per decade, so 20 dB of
    # penetration loss divides the range by exactly 10.
    assert outdoor.max_range_m()["range_m"] == pytest.approx(
        AmbientLink.for_device("1").max_range_m()["range_m"] / 10, rel=1e-6)
    assert AmbientLink.for_device("1", topology=2, scenario="D2") == AmbientLink.for_device("1", topology=2)


def test_deployment_names_are_documented():
    """Both topologies and both scenarios have a description."""
    assert sorted(TOPOLOGY_READER) == [1, 2]
    assert sorted(SCENARIO_DESCRIPTION) == ["D1", "D2"]


@pytest.mark.parametrize("topology,scenario", [(3, "D1"), (1, "D3"), (0, "D2")])
def test_unknown_deployment_is_rejected(topology, scenario):
    """Unknown topologies and scenarios raise ValueError."""
    with pytest.raises(ValueError):
        deployment_overrides(topology, scenario)


def test_explicit_overrides_take_precedence_over_presets():
    """Keyword overrides win over the device and deployment presets."""
    link = AmbientLink.for_device("2a", topology=2, tx_power_dbm=36.0, tag_sensitivity_dbm=-30.0, fc_hz=2.4e9)
    assert (link.tx_power_dbm, link.tag_sensitivity_dbm, link.fc_hz) == (36.0, -30.0, 2.4e9)
    assert link.tx_gain_dbi == 0.0


def test_bistatic_range_requires_a_powered_device():
    """In a bistatic deployment a device beyond the activator's reach has no range."""
    link = AmbientLink()
    # At 5 m from the activator the device is powered, and the reader can then
    # be much further away than in the monostatic case; at 50 m it is not powered.
    near, far = link.max_range_m(d_fwd_m=5.0), link.max_range_m(d_fwd_m=50.0)
    assert near["range_m"] == near["d2r_limited_m"] > link.max_range_m()["range_m"]
    assert far["range_m"] == 0.0


def test_range_is_zero_when_the_link_never_closes():
    """A device that cannot be powered even at the closest distance has zero range."""
    assert AmbientLink(tag_sensitivity_dbm=60.0).max_range_m()["range_m"] == 0.0
