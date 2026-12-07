#!/usr/bin/env python3

"""Tests of the energy-harvesting model and the ON/OFF availability cycle.

Author: Rajib Dash
"""
from math import inf

import pytest

from ambient_iot.energy import EnergyHarvester, dbm_to_w, on_off_cycle, tx_energy_j

__author__ = "Rajib Dash"


def test_dbm_to_w():
    """0 dBm is 1 mW, 30 dBm is 1 W and -30 dBm is 1 uW."""
    assert dbm_to_w(0.0) == pytest.approx(1e-3)
    assert dbm_to_w(30.0) == pytest.approx(1.0)
    assert dbm_to_w(-30.0) == pytest.approx(1e-6)


def test_tx_energy_is_duration_times_power():
    """1000 bits at 100 kbit/s and 1 mW cost 10 uJ."""
    assert tx_energy_j(1000, 100e3, 1e-3) == pytest.approx(10e-6)


def test_duty_cycle_is_harvest_over_load():
    """When the load exceeds the harvest the device is ON for harvest / load of the time."""
    cycle = on_off_cycle(3e-6, 300e-6, 5e-6, 1e-6)
    assert cycle["duty_cycle"] == pytest.approx(0.01)
    # 4 uJ of usable energy: recharged at 3 uW, then drained at 300 - 3 = 297 uW net.
    assert cycle["t_off_s"] == pytest.approx(4e-6 / 3e-6)
    assert cycle["t_on_s"] == pytest.approx(4e-6 / 297e-6)


def test_device_is_always_on_when_harvest_covers_the_load():
    """A device that harvests at least what it consumes never turns OFF."""
    cycle = on_off_cycle(3e-6, 1e-6, 5e-6, 1e-6)
    assert cycle["duty_cycle"] == 1.0 and cycle["t_on_s"] == inf


def test_device_never_recharges_without_harvesting():
    """With no harvested power the OFF period never ends."""
    cycle = on_off_cycle(0.0, 1e-6, 5e-6, 1e-6)
    assert cycle["duty_cycle"] == 0.0 and cycle["t_off_s"] == inf
    assert on_off_cycle(0.0, 0.0, 5e-6, 1e-6)["t_off_s"] == inf


def test_thresholds_must_be_ordered():
    """The ON threshold must exceed the OFF threshold and fit in the storage."""
    with pytest.raises(ValueError):
        on_off_cycle(1e-6, 1e-6, 1e-6, 1e-6)
    with pytest.raises(ValueError):
        EnergyHarvester(on_threshold_j=1e-6, off_threshold_j=2e-6)
    with pytest.raises(ValueError):
        EnergyHarvester(capacity_j=1e-6, on_threshold_j=5e-6)


def test_harvested_power_combines_rf_and_other_sources():
    """RF power is scaled by the conversion efficiency and other sources add to it."""
    harvester = EnergyHarvester(efficiency=0.25)
    assert harvester.harvested_power_w(-20.0) == pytest.approx(2.5e-6)
    assert harvester.harvested_power_w(-20.0, other_sources_w=1e-3) == pytest.approx(1e-3 + 2.5e-6)


def test_device_turns_on_and_off_with_hysteresis():
    """The device turns ON at the upper threshold and OFF only at the lower one."""
    harvester = EnergyHarvester(capacity_j=10e-6, on_threshold_j=5e-6, off_threshold_j=1e-6)
    assert not harvester.on
    # Charging at 4 uW: 4 uJ after 1 s is still below the 5 uJ ON threshold ...
    assert not harvester.step(1.0, harvest_w=4e-6, load_w=100e-6)
    assert harvester.energy_j == pytest.approx(4e-6)
    # ... and 8 uJ after 2 s is above it, so the device turns ON.
    assert harvester.step(1.0, harvest_w=4e-6, load_w=100e-6)
    # Draining 100 uW for 20 ms leaves 6 uJ: above the 1 uJ OFF threshold, so it stays ON.
    assert harvester.step(0.02, harvest_w=0.0, load_w=100e-6)
    assert harvester.energy_j == pytest.approx(6e-6)
    # Another 50 ms takes it to 1 uJ, the OFF threshold: the device turns OFF.
    assert not harvester.step(0.05, harvest_w=0.0, load_w=100e-6)
    assert harvester.energy_j == pytest.approx(1e-6)


def test_off_device_consumes_nothing():
    """While OFF the load is disconnected, so the storage only charges."""
    harvester = EnergyHarvester()
    harvester.step(1.0, harvest_w=1e-6, load_w=1.0)
    assert harvester.energy_j == pytest.approx(1e-6)


def test_storage_saturates_and_never_goes_negative():
    """Stored energy stays between zero and the capacity."""
    harvester = EnergyHarvester(capacity_j=10e-6)
    harvester.step(100.0, harvest_w=1e-3, load_w=0.0)
    assert harvester.energy_j == 10e-6
    harvester.step(100.0, harvest_w=0.0, load_w=1.0)
    assert harvester.energy_j == 0.0 and not harvester.on


def test_simulated_availability_matches_the_closed_form():
    """Stepping the storage through time reproduces the analytical duty cycle."""
    harvester = EnergyHarvester()
    harvest_w, load_w = 20e-6, 200e-6
    # 20 s in 0.1 ms steps covers about 90 ON/OFF cycles of 0.22 s each.
    steps = 200_000
    on_steps = sum(harvester.step(1e-4, harvest_w, load_w) for _ in range(steps))
    expected = on_off_cycle(harvest_w, load_w, harvester.on_threshold_j, harvester.off_threshold_j)["duty_cycle"]
    assert on_steps / steps == pytest.approx(expected, rel=0.05)


def test_reader_must_not_request_more_than_the_accumulated_energy():
    """A transmission is allowed only if it fits the energy above the OFF threshold."""
    harvester = EnergyHarvester(energy_j=5e-6, on=True, off_threshold_j=1e-6)
    assert harvester.usable_energy_j == pytest.approx(4e-6)
    # 4 uJ at 1 mW lasts 4 ms, which is 400 bits at 100 kbit/s.
    limit = harvester.max_tx_bits(bit_rate_bps=100e3, power_w=1e-3)
    assert limit == 400
    assert harvester.can_transmit(limit, 100e3, 1e-3)
    assert not harvester.can_transmit(limit + 1, 100e3, 1e-3)


def test_off_device_cannot_transmit():
    """A device in the OFF state is unavailable whatever its stored energy."""
    harvester = EnergyHarvester(energy_j=4e-6, on=False)
    assert harvester.max_tx_bits(100e3, 1e-6) == 0
    assert not harvester.can_transmit(1, 100e3, 1e-6)
