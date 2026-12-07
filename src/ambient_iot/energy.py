#!/usr/bin/env python3

"""Energy harvesting and the ON/OFF availability cycle of Ambient IoT devices.

Author: Rajib Dash

An Ambient IoT device runs on harvested energy. Radio-frequency (RF) energy is
the source the network can control, but a device may combine it with other
ambient sources such as light. Harvested power is usually far below what the
device consumes while operating, so the device alternates between two states:

* **OFF**: it only harvests and is unavailable to the network;
* **ON**: it is fully operational and can receive and transmit.

The reader therefore has to respect the energy the device has accumulated: it
must not request a transmission that needs more energy than is stored.

Public API
----------
``dbm_to_w(dbm)``
    Unit conversion.
``tx_energy_j(n_bits, bit_rate_bps, power_w)``
    Energy needed to transmit a packet.
``on_off_cycle(harvest_w, load_w, on_threshold_j, off_threshold_j)``
    Steady-state ON time, OFF time and duty cycle.
``EnergyHarvester``
    Energy storage with hysteresis that can be stepped through time and asked
    whether a transmission fits the accumulated energy.

The default efficiency, storage size and thresholds are representative values.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import inf

__author__ = "Rajib Dash"


def dbm_to_w(dbm: float) -> float:
    """Convert a power from dBm to watts.

    Parameters
    ----------
    dbm : float
        Power in dBm.

    Returns
    -------
    float
        Power in watts.
    """
    return 10 ** ((dbm - 30) / 10)


def tx_energy_j(n_bits: int, bit_rate_bps: float, power_w: float) -> float:
    """Energy a device spends to transmit a packet.

    Parameters
    ----------
    n_bits : int
        Number of bits on air (after coding and repetition).
    bit_rate_bps : float
        Transmission rate in bit/s.
    power_w : float
        Power the device consumes while transmitting, in watts.

    Returns
    -------
    float
        Energy in joules: transmission time multiplied by the power.
    """
    return n_bits / bit_rate_bps * power_w


def on_off_cycle(harvest_w: float, load_w: float, on_threshold_j: float, off_threshold_j: float) -> dict:
    """Steady-state ON/OFF cycle of a device with hysteresis.

    The device turns ON when its stored energy reaches ``on_threshold_j`` and
    back OFF when it falls to ``off_threshold_j``.

    Parameters
    ----------
    harvest_w : float
        Harvested power in watts (all sources combined).
    load_w : float
        Power the device consumes while ON, in watts.
    on_threshold_j : float
        Stored energy at which the device switches ON.
    off_threshold_j : float
        Stored energy at which the device switches OFF.

    Returns
    -------
    dict
        ``t_off_s``: time spent recharging (``inf`` without any harvesting).
        ``t_on_s``: time the device stays ON (``inf`` if harvesting covers the
        load).
        ``duty_cycle``: fraction of time the device is available, which equals
        ``min(1, harvest_w / load_w)``.

    Raises
    ------
    ValueError
        If ``on_threshold_j`` is not larger than ``off_threshold_j``.
    """
    if on_threshold_j <= off_threshold_j:
        raise ValueError("on_threshold_j must be larger than off_threshold_j")
    usable = on_threshold_j - off_threshold_j
    if harvest_w >= load_w:
        return {"t_off_s": usable / harvest_w if harvest_w > 0 else inf, "t_on_s": inf, "duty_cycle": 1.0}
    if harvest_w <= 0:
        return {"t_off_s": inf, "t_on_s": usable / load_w, "duty_cycle": 0.0}
    t_off = usable / harvest_w
    t_on = usable / (load_w - harvest_w)
    return {"t_off_s": t_off, "t_on_s": t_on, "duty_cycle": t_on / (t_on + t_off)}


@dataclass
class EnergyHarvester:
    """Energy storage of an Ambient IoT device with ON/OFF hysteresis.

    Attributes
    ----------
    efficiency : float
        RF-to-DC conversion efficiency (0 to 1).
    capacity_j : float
        Maximum energy the storage can hold.
    on_threshold_j : float
        Stored energy at which the device switches ON.
    off_threshold_j : float
        Stored energy at which the device switches OFF.
    energy_j : float
        Currently stored energy.
    on : bool
        Current state: ``True`` when the device is operational.

    Raises
    ------
    ValueError
        If the thresholds are not ordered ``off < on <= capacity``.
    """

    efficiency: float = 0.3
    capacity_j: float = 10e-6
    on_threshold_j: float = 5e-6
    off_threshold_j: float = 1e-6
    energy_j: float = 0.0
    on: bool = False

    def __post_init__(self) -> None:
        """Validate the threshold ordering (see the class docstring)."""
        if not self.off_threshold_j < self.on_threshold_j <= self.capacity_j:
            raise ValueError("need off_threshold_j < on_threshold_j <= capacity_j")

    def harvested_power_w(self, incident_dbm: float, other_sources_w: float = 0.0) -> float:
        """Power delivered to the storage.

        Parameters
        ----------
        incident_dbm : float
            RF power arriving at the device antenna, in dBm.
        other_sources_w : float, optional
            Power from non-RF sources (for example light), in watts.

        Returns
        -------
        float
            RF power after conversion losses plus the other sources, in watts.
        """
        return self.efficiency * dbm_to_w(incident_dbm) + other_sources_w

    def step(self, dt_s: float, harvest_w: float, load_w: float) -> bool:
        """Advance the storage by one time step.

        Parameters
        ----------
        dt_s : float
            Step duration in seconds.
        harvest_w : float
            Harvested power during the step, in watts.
        load_w : float
            Power the device consumes while ON, in watts. Nothing is consumed
            while the device is OFF.

        Returns
        -------
        bool
            The state after the step: ``True`` if the device is ON.
        """
        drain = load_w if self.on else 0.0
        self.energy_j = min(self.capacity_j, max(0.0, self.energy_j + (harvest_w - drain) * dt_s))
        if self.on and self.energy_j <= self.off_threshold_j:
            self.on = False
        elif not self.on and self.energy_j >= self.on_threshold_j:
            self.on = True
        return self.on

    @property
    def usable_energy_j(self) -> float:
        """Energy that can be spent before the device switches OFF."""
        return max(0.0, self.energy_j - self.off_threshold_j)

    def can_transmit(self, n_bits: int, bit_rate_bps: float, power_w: float) -> bool:
        """Whether a requested transmission fits the accumulated energy.

        Parameters
        ----------
        n_bits : int
            Number of bits on air.
        bit_rate_bps : float
            Transmission rate in bit/s.
        power_w : float
            Power the device consumes while transmitting, in watts.

        Returns
        -------
        bool
            ``True`` if the device is ON and the transmission needs no more
            than the usable stored energy.
        """
        return self.on and tx_energy_j(n_bits, bit_rate_bps, power_w) <= self.usable_energy_j

    def max_tx_bits(self, bit_rate_bps: float, power_w: float) -> int:
        """Largest transmission the reader may request from the device.

        Parameters
        ----------
        bit_rate_bps : float
            Transmission rate in bit/s.
        power_w : float
            Power the device consumes while transmitting, in watts.

        Returns
        -------
        int
            Number of bits on air the usable stored energy pays for; 0 while
            the device is OFF.
        """
        if not self.on:
            return 0
        return int(self.usable_energy_j * bit_rate_bps / power_w)
