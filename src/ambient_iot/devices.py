#!/usr/bin/env python3

"""Ambient IoT device types.

Author: Rajib Dash

3GPP classifies Ambient IoT devices by their transmission technology, peak
power consumption, ability to amplify the reader-to-device (R2D) and/or
device-to-reader (D2R) signal, and sampling frequency offset (SFO):

======  =======  ===================  ================  =============  ==============
Device  Storage  Technology           Peak power        Amplification  Scenario
======  =======  ===================  ================  =============  ==============
1       yes      backscattering       1 uW              no             indoor
2a      yes      backscattering       few hundred uW    yes            indoor/outdoor
2b      yes      active transmission  few hundred uW    yes            indoor/outdoor
C       yes      active transmission  1 mW to 10 mW     yes            indoor/outdoor
======  =======  ===================  ================  =============  ==============

Device 1 behaves like an RFID tag and has the lowest capability; devices 2b
and C generate their own carrier and reach the furthest. Device C and the
transmit-power ranges of the active devices are part of the Rel-20 scope.

Public API
----------
``DeviceType``
    Immutable description of one device type.
``DEVICE_TYPES``
    Catalogue of the four device types keyed by name.
``get_device(name)``
    Case-insensitive catalogue lookup.

The classification fields come from the 3GPP device comparison. The
``sensitivity_dbm`` and ``reflection_gain_db`` fields are representative
modelling values chosen for this toolkit, not specification numbers.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

__author__ = "Rajib Dash"

BACKSCATTER = "backscatter"
ACTIVE = "active"


@dataclass(frozen=True)
class DeviceType:
    """Capabilities of one Ambient IoT device type.

    Attributes
    ----------
    name : str
        Device type name: ``"1"``, ``"2a"``, ``"2b"`` or ``"C"``.
    technology : {"backscatter", "active"}
        Whether the device reflects an external carrier or generates its own
        D2R transmission.
    peak_power_w : tuple of float
        ``(min, max)`` peak power consumption in watts. "Few hundred
        microwatts" is represented as 100 to 500 uW.
    amplification : bool
        Whether the device can amplify the R2D and/or D2R signal.
    max_sfo_ppm : float
        Largest initial sampling frequency offset in parts per million.
    scenario : str
        Where the device is expected to operate: ``"indoor"`` or
        ``"indoor/outdoor"``.
    energy_storage : bool
        Whether the device has energy storage.
    tx_power_dbm : tuple of float or None
        ``(min, max)`` of the maximum transmit power assumed for active
        devices in the Rel-20 evaluations; ``None`` for backscatter devices.
    sensitivity_dbm : float
        Representative minimum R2D power at which the device operates: the RF
        power-up threshold for device 1, and the receiver sensitivity for the
        amplified devices. The active types use -50 dBm so that the forward
        link closes at the 500 m maximum distance of the Rel-20 evaluations.
    reflection_gain_db : float
        Representative gain of the reflection amplifier (backscatter devices
        with amplification only).
    """

    name: str
    technology: str
    peak_power_w: Tuple[float, float]
    amplification: bool
    max_sfo_ppm: float
    scenario: str
    energy_storage: bool = True
    tx_power_dbm: Optional[Tuple[float, float]] = None
    sensitivity_dbm: float = -20.0
    reflection_gain_db: float = 0.0

    @property
    def is_active(self) -> bool:
        """``True`` if the device generates its D2R transmission internally."""
        return self.technology == ACTIVE


DEVICE_TYPES = {
    "1": DeviceType("1", BACKSCATTER, (1e-6, 1e-6), False, 1e5, "indoor", sensitivity_dbm=-20.0),
    "2a": DeviceType("2a", BACKSCATTER, (100e-6, 500e-6), True, 1e5, "indoor/outdoor",
                     sensitivity_dbm=-36.0, reflection_gain_db=10.0),
    "2b": DeviceType("2b", ACTIVE, (100e-6, 500e-6), True, 1e5, "indoor/outdoor",
                     tx_power_dbm=(-20.0, -10.0), sensitivity_dbm=-50.0),
    "C": DeviceType("C", ACTIVE, (1e-3, 10e-3), True, 1e5, "indoor/outdoor",
                    tx_power_dbm=(-3.0, 5.0), sensitivity_dbm=-50.0),
}


def get_device(name) -> DeviceType:
    """Look up a device type by name.

    Parameters
    ----------
    name : str or DeviceType
        Device type name, case-insensitive (``"1"``, ``"2a"``, ``"2b"``,
        ``"C"``). A :class:`DeviceType` instance is returned unchanged, which
        lets callers pass either a name or a custom device.

    Returns
    -------
    DeviceType
        The matching catalogue entry.

    Raises
    ------
    KeyError
        If no device type has that name.
    """
    if isinstance(name, DeviceType):
        return name
    for key, device in DEVICE_TYPES.items():
        if key.lower() == str(name).lower():
            return device
    raise KeyError(f"unknown device type {name!r}; choose from {sorted(DEVICE_TYPES)}")
