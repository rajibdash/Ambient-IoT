#!/usr/bin/env python3

"""Link budget for Ambient IoT devices.

Author: Rajib Dash

An Ambient IoT link has two parts:

* the **forward (R2D / powering) link**: the device must receive enough power
  from the reader's or activator's signal to operate, and
* the **D2R link**: the reader must decode the device's transmission.

For *backscatter* devices (types 1 and 2a) the D2R signal is a reflection of
the carrier, so its path loss is the product of two one-way losses (40 dB per
decade when reader and activator are co-located). Type 2a adds a reflection
amplifier. *Active* devices (types 2b and C) generate their own carrier, so the
D2R link is an ordinary one-way link (20 dB per decade).

The module also provides representative parameter presets for the Rel-19
deployment scenarios (D1: indoor devices and indoor base station, D2: indoor
devices and outdoor base station) and topologies (1: the base station is the
reader, 2: an intermediate UE is the reader).

Public API
----------
``fspl_db(d_m, fc_hz)``
    Free-space path loss.
``TOPOLOGY_READER`` / ``SCENARIO_DESCRIPTION`` / ``deployment_overrides``
    Deployment presets.
``AmbientLink``
    The link budget itself: received powers, SNR, and maximum range for
    monostatic and bistatic deployments. ``AmbientLink.for_device`` builds a
    link from a device type and a deployment.

All preset values (reader powers, antenna gains, penetration loss) are
representative, not specification numbers.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import log10, pi
from typing import Optional

from .devices import get_device

__author__ = "Rajib Dash"

C = 299_792_458.0
KT_DBM_HZ = -174.0

TOPOLOGY_READER = {1: "base station (gNB)", 2: "intermediate UE"}
SCENARIO_DESCRIPTION = {
    "D1": "indoor devices, indoor base station",
    "D2": "indoor devices, outdoor base station",
}
_UE_READER = {"tx_power_dbm": 23.0, "tx_gain_dbi": 0.0, "rx_gain_dbi": 0.0, "reader_nf_db": 9.0}
_OUTDOOR_TO_INDOOR_LOSS_DB = 20.0


def fspl_db(d_m: float, fc_hz: float) -> float:
    """Free-space path loss.

    Parameters
    ----------
    d_m : float
        Distance in metres (> 0).
    fc_hz : float
        Carrier frequency in hertz.

    Returns
    -------
    float
        Path loss in dB, ``20 * log10(4 * pi * d * fc / c)``.
    """
    return 20 * log10(4 * pi * d_m * fc_hz / C)


def deployment_overrides(topology: int = 1, scenario: str = "D1") -> dict:
    """Return the link-budget parameters implied by a deployment.

    Parameters
    ----------
    topology : {1, 2}, optional
        1: the base station communicates directly with the device.
        2: an intermediate UE is the reader, so UE-class transmit power,
        antenna gain and noise figure apply.
    scenario : {"D1", "D2"}, optional
        D1: indoor devices and indoor base station. D2: indoor devices and
        outdoor base station, which adds an outdoor-to-indoor penetration loss
        when the base station itself is the reader (topology 1). In topology 2
        the UE reader is assumed to be indoors with the devices.

    Returns
    -------
    dict
        Keyword arguments for :class:`AmbientLink` (possibly empty).

    Raises
    ------
    ValueError
        If the topology or scenario is unknown.
    """
    if topology not in TOPOLOGY_READER:
        raise ValueError(f"topology must be one of {sorted(TOPOLOGY_READER)}, got {topology!r}")
    if scenario not in SCENARIO_DESCRIPTION:
        raise ValueError(f"scenario must be one of {sorted(SCENARIO_DESCRIPTION)}, got {scenario!r}")
    overrides = dict(_UE_READER) if topology == 2 else {}
    if scenario == "D2" and topology == 1:
        overrides["extra_loss_db"] = _OUTDOOR_TO_INDOOR_LOSS_DB
    return overrides


@dataclass
class AmbientLink:
    """Two-part (forward and D2R) link budget of an Ambient IoT device.

    Attributes
    ----------
    fc_hz : float
        Carrier frequency in hertz.
    tx_power_dbm : float
        Transmit power of the reader / carrier-wave activator.
    tx_gain_dbi : float
        Antenna gain of the activator.
    rx_gain_dbi : float
        Antenna gain of the reader's receiver.
    tag_gain_dbi : float
        Antenna gain of the device.
    modulation_loss_db : float
        Backscatter modulation loss (reflection-coefficient change and
        polarisation mismatch). Not applied to active devices.
    tag_sensitivity_dbm : float
        Minimum incident power for the device to operate.
    reader_nf_db : float
        Noise figure of the reader's receiver.
    bandwidth_hz : float
        Receiver noise bandwidth (default: Manchester coding at 100 kbit/s).
    required_snr_db : float
        SNR the reader needs to decode the D2R signal.
    extra_loss_db : float
        Additional loss per hop (shadowing, body or penetration loss).
    reflection_gain_db : float
        Gain of the device's reflection amplifier (device type 2a).
    device_tx_power_dbm : float or None
        Transmit power of an active device (types 2b and C). ``None`` selects
        backscatter operation.
    """

    fc_hz: float = 900e6
    tx_power_dbm: float = 30.0          # activator / carrier emitter
    tx_gain_dbi: float = 6.0
    rx_gain_dbi: float = 6.0
    tag_gain_dbi: float = 2.0
    modulation_loss_db: float = 6.0     # |dGamma|^2 / 4 and polarization mismatch
    tag_sensitivity_dbm: float = -20.0  # device 1 (RF powered) ~ -20 dBm, amplified devices lower
    reader_nf_db: float = 7.0
    bandwidth_hz: float = 2 * 100e3     # Manchester at 100 kbps
    required_snr_db: float = 10.0
    extra_loss_db: float = 0.0          # shadowing / body / penetration margin
    reflection_gain_db: float = 0.0
    device_tx_power_dbm: Optional[float] = None

    @classmethod
    def for_device(cls, device, topology: int = 1, scenario: str = "D1",
                   device_tx_power_dbm: Optional[float] = None, **overrides) -> "AmbientLink":
        """Build the link budget of a device type in a given deployment.

        Parameters
        ----------
        device : str or DeviceType
            Device type (``"1"``, ``"2a"``, ``"2b"``, ``"C"``) or a custom
            :class:`~ambient_iot.devices.DeviceType`.
        topology : {1, 2}, optional
            Communication topology (see :func:`deployment_overrides`).
        scenario : {"D1", "D2"}, optional
            Deployment scenario (see :func:`deployment_overrides`).
        device_tx_power_dbm : float or None, optional
            Transmit power of an active device. Defaults to the top of the
            device type's range. Ignored for backscatter devices.
        **overrides
            Any :class:`AmbientLink` field; these take precedence over the
            device and deployment presets.

        Returns
        -------
        AmbientLink
            The configured link budget.

        Raises
        ------
        KeyError
            If the device type is unknown.
        ValueError
            If the topology or scenario is unknown.
        """
        device = get_device(device)
        params = deployment_overrides(topology, scenario)
        params["tag_sensitivity_dbm"] = device.sensitivity_dbm
        params["reflection_gain_db"] = device.reflection_gain_db
        if device.is_active:
            params["device_tx_power_dbm"] = (device.tx_power_dbm[1] if device_tx_power_dbm is None
                                             else device_tx_power_dbm)
        params.update(overrides)
        return cls(**params)

    @property
    def is_active(self) -> bool:
        """``True`` if the device transmits with its own carrier (not backscatter)."""
        return self.device_tx_power_dbm is not None

    def incident_power_dbm(self, d_fwd_m: float) -> float:
        """Power arriving at the device from the activator.

        Parameters
        ----------
        d_fwd_m : float
            Activator-to-device distance in metres.

        Returns
        -------
        float
            Incident power in dBm, including both antenna gains.
        """
        return (self.tx_power_dbm + self.tx_gain_dbi + self.tag_gain_dbi
                - fspl_db(d_fwd_m, self.fc_hz) - self.extra_loss_db)

    def backscatter_power_dbm(self, d_fwd_m: float, d_bwd_m: float) -> float:
        """Backscattered power arriving at the reader.

        Parameters
        ----------
        d_fwd_m : float
            Activator-to-device distance in metres.
        d_bwd_m : float
            Device-to-reader distance in metres.

        Returns
        -------
        float
            Received power in dBm: the incident power, re-radiated with the
            modulation loss and any reflection-amplifier gain, then attenuated
            by the second hop.
        """
        return (self.incident_power_dbm(d_fwd_m) + self.tag_gain_dbi - self.modulation_loss_db
                + self.reflection_gain_db + self.rx_gain_dbi - fspl_db(d_bwd_m, self.fc_hz)
                - self.extra_loss_db)

    def active_power_dbm(self, d_bwd_m: float) -> float:
        """Power arriving at the reader from an active device.

        Parameters
        ----------
        d_bwd_m : float
            Device-to-reader distance in metres.

        Returns
        -------
        float
            Received power in dBm for a one-way link from the device.

        Raises
        ------
        ValueError
            If the link describes a backscatter device.
        """
        if not self.is_active:
            raise ValueError("active_power_dbm needs device_tx_power_dbm to be set")
        return (self.device_tx_power_dbm + self.tag_gain_dbi + self.rx_gain_dbi
                - fspl_db(d_bwd_m, self.fc_hz) - self.extra_loss_db)

    def d2r_power_dbm(self, d_fwd_m: float, d_bwd_m: float) -> float:
        """D2R power at the reader for whichever technology the device uses.

        Parameters
        ----------
        d_fwd_m : float
            Activator-to-device distance in metres (unused for active devices).
        d_bwd_m : float
            Device-to-reader distance in metres.

        Returns
        -------
        float
            Received D2R power in dBm.
        """
        if self.is_active:
            return self.active_power_dbm(d_bwd_m)
        return self.backscatter_power_dbm(d_fwd_m, d_bwd_m)

    @property
    def noise_dbm(self) -> float:
        """Thermal noise power in the receiver bandwidth plus the reader noise figure."""
        return KT_DBM_HZ + 10 * log10(self.bandwidth_hz) + self.reader_nf_db

    def snr_db(self, d_fwd_m: float, d_bwd_m: float) -> float:
        """SNR of the D2R signal at the reader.

        Parameters
        ----------
        d_fwd_m : float
            Activator-to-device distance in metres.
        d_bwd_m : float
            Device-to-reader distance in metres.

        Returns
        -------
        float
            SNR in dB.
        """
        return self.d2r_power_dbm(d_fwd_m, d_bwd_m) - self.noise_dbm

    def is_powered(self, d_fwd_m: float) -> bool:
        """Whether the device receives enough power to operate.

        Parameters
        ----------
        d_fwd_m : float
            Activator-to-device distance in metres.

        Returns
        -------
        bool
            ``True`` if the incident power reaches ``tag_sensitivity_dbm``.
        """
        return self.incident_power_dbm(d_fwd_m) >= self.tag_sensitivity_dbm

    def max_range_m(self, d_fwd_m: float | None = None) -> dict:
        """Largest reader distance satisfying both the forward and the D2R link.

        Parameters
        ----------
        d_fwd_m : float or None, optional
            ``None`` (monostatic): activator and reader are co-located, so both
            distances are equal. A value (bistatic): the device sits that far
            from the activator and only the reader distance varies.

        Returns
        -------
        dict
            ``forward_limited_m``: range allowed by the forward link.
            ``d2r_limited_m``: range allowed by the D2R link.
            ``backscatter_limited_m``: same value as ``d2r_limited_m`` (kept
            for backward compatibility).
            ``range_m``: the usable range. Monostatic: the smaller of the two
            limits. Bistatic: the D2R limit, or 0 if the device is not powered
            at ``d_fwd_m``.
        """
        def bisect(ok, lo=0.01, hi=1e5):
            """Find the largest distance at which a link condition still holds.

            Parameters
            ----------
            ok : callable
                Takes a distance in metres and returns ``True`` while the link
                closes. It must hold up to some distance and fail beyond it.
            lo, hi : float, optional
                Search interval in metres.

            Returns
            -------
            float
                The largest distance in ``[lo, hi]`` for which ``ok`` holds,
                found by geometric bisection; 0 if ``ok(lo)`` already fails.
            """
            if not ok(lo):
                return 0.0
            for _ in range(100):
                mid = (lo * hi) ** 0.5
                lo, hi = (mid, hi) if ok(mid) else (lo, mid)
            return lo

        forward = bisect(self.is_powered)
        if d_fwd_m is None:
            reverse = bisect(lambda d: self.snr_db(d, d) >= self.required_snr_db)
            usable = min(forward, reverse)
        else:
            reverse = bisect(lambda d: self.snr_db(d_fwd_m, d) >= self.required_snr_db)
            usable = reverse if self.is_powered(d_fwd_m) else 0.0
        return {"forward_limited_m": forward, "d2r_limited_m": reverse,
                "backscatter_limited_m": reverse, "range_m": usable}
