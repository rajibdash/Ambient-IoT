#!/usr/bin/env python3

"""End-to-end Ambient IoT inventory workflow.

Author: Rajib Dash

This module runs one complete service request through every layer of the
toolkit, in the order the 3GPP procedure defines:

1. **Deployment.** Devices of one type are placed around the reader and the
   link budget gives each one its incident power and D2R SNR.
2. **Energy.** A device that receives too little power, or that is in its OFF
   (harvesting) state when the request arrives, is unavailable.
3. **Paging (R2D).** The reader sends a paging message on the PRDCH. Each
   available device has to synchronise to it and decode it with its envelope
   detector.
4. **Random access.** The paged devices contend for access occasions until the
   reader has identified them.
5. **Data (D2R).** Each identified device reports its data on the PDRCH. The
   reader never requests more than the device's accumulated energy pays for,
   so the data is segmented when necessary, and the reader triggers a
   retransmission whenever a segment fails its CRC.

Public API
----------
``InventoryConfig``
    All parameters of the scenario.
``DeviceRecord``
    What happened to one device.
``InventoryReport``
    The per-device records, the random access statistics and summary counts.
``run_inventory(config, rng)``
    Runs the workflow.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import List, Optional

import numpy as np

from .coding import RATE_INV
from .devices import get_device
from .energy import EnergyHarvester, on_off_cycle
from .link_budget import AmbientLink
from .mac import (SEGMENT_HEADER_BITS, AccessResult, AIoTDevice, PagingMessage, Segment, run_random_access,
                  transfer_d2r)
from .phy import CRC_BITS, PREAMBLE, backscatter_channel, pdrch_decode, pdrch_encode
from .r2d import R2DConfig, prdch_decode, prdch_encode, r2d_channel

__author__ = "Rajib Dash"

PAGING_FIELD_BITS = 8
R2D_SNR_AT_SENSITIVITY_DB = 3.0


@dataclass
class InventoryConfig:
    """Parameters of an inventory run.

    Attributes
    ----------
    n_devices : int
        Number of devices in the reader's area.
    device_type : str
        Device type of all devices (``"1"``, ``"2a"``, ``"2b"`` or ``"C"``).
    topology : int
        Communication topology (1: base station reader, 2: UE reader).
    scenario : str
        Deployment scenario (``"D1"`` or ``"D2"``).
    fc_hz : float
        Carrier frequency in hertz.
    min_distance_m, max_distance_m : float
        Devices are placed uniformly between these distances from the reader
        (monostatic: the reader also provides the carrier).
    payload_bytes : int
        Size of the data block every device reports.
    max_segment_bytes : int
        Largest segment payload the reader requests in one D2R transmission.
    repetitions : int
        Block-level repetition factor on the PDRCH.
    modulation : str
        D2R modulation (``"ook"`` or ``"bpsk"``).
    n_occasions : int or None
        Access occasions in the first access round. ``None`` offers one per
        device.
    transaction_id : int
        Transaction identifier of the service request (0 to 255).
    max_attempts : int
        D2R transmissions allowed per segment.
    bit_rate_bps : float
        D2R rate of Manchester-coded bits, used for the energy budget.
    ambient_harvest_w : float
        Power harvested from non-RF sources, in watts.
    residual_sfo_ppm : float
        Magnitude of the device clock error left for the R2D tracking loop.
    harvester : EnergyHarvester
        Energy storage model; each device gets its own copy.
    link_overrides : dict
        Extra :class:`~ambient_iot.link_budget.AmbientLink` fields, for example
        ``{"tx_power_dbm": 36.0}``.
    """

    n_devices: int = 20
    device_type: str = "1"
    topology: int = 1
    scenario: str = "D1"
    fc_hz: float = 900e6
    min_distance_m: float = 1.0
    max_distance_m: float = 20.0
    payload_bytes: int = 12
    max_segment_bytes: int = 8
    repetitions: int = 1
    modulation: str = "ook"
    n_occasions: Optional[int] = None
    transaction_id: int = 1
    max_attempts: int = 4
    bit_rate_bps: float = 100e3
    ambient_harvest_w: float = 0.0
    residual_sfo_ppm: float = 5000.0
    harvester: EnergyHarvester = field(default_factory=EnergyHarvester)
    link_overrides: dict = field(default_factory=dict)


@dataclass
class DeviceRecord:
    """Outcome of the workflow for one device.

    Attributes
    ----------
    device_id : int
        Device identifier.
    distance_m : float
        Distance from the reader.
    snr_db : float
        D2R SNR at the reader.
    powered : bool
        Whether the incident power reaches the device's sensitivity.
    on : bool
        Whether the device was in its ON state when the paging was sent.
    paged : bool
        Whether the device decoded the paging message.
    identified : bool
        Whether the device completed random access.
    delivered : bool
        Whether the reader received the device's complete data block.
    segment_bytes : int
        Segment payload size the device's energy allowed (0 if none).
    transmissions : int
        Number of D2R data transmissions, including retransmissions.
    """

    device_id: int
    distance_m: float
    snr_db: float
    powered: bool
    on: bool = False
    paged: bool = False
    identified: bool = False
    delivered: bool = False
    segment_bytes: int = 0
    transmissions: int = 0


@dataclass
class InventoryReport:
    """Result of :func:`run_inventory`.

    Attributes
    ----------
    records : list of DeviceRecord
        One record per device, ordered by device identifier.
    access : AccessResult
        Statistics of the random access procedure.
    """

    records: List[DeviceRecord]
    access: AccessResult

    def count(self, stage: str) -> int:
        """Count the devices that reached a stage of the workflow.

        Parameters
        ----------
        stage : {"powered", "on", "paged", "identified", "delivered"}
            Name of a boolean :class:`DeviceRecord` field.

        Returns
        -------
        int
            Number of devices for which that field is ``True``.
        """
        return sum(bool(getattr(r, stage)) for r in self.records)

    @property
    def transmissions(self) -> int:
        """Total number of D2R data transmissions, including retransmissions."""
        return sum(r.transmissions for r in self.records)

    def summary(self) -> str:
        """Describe the run as one line per workflow stage.

        Returns
        -------
        str
            Multi-line text with the number of devices that passed each stage
            and the random access and retransmission statistics.
        """
        n = len(self.records)
        a = self.access
        return "\n".join([
            f"  powered by the forward link   {self.count('powered'):>3} / {n}",
            f"  ON when paged                 {self.count('on'):>3} / {n}",
            f"  decoded paging (PRDCH)        {self.count('paged'):>3} / {n}",
            f"  identified by random access   {self.count('identified'):>3} / {n}"
            f"  ({a.rounds} rounds, {a.occasions} occasions, {a.collisions} collisions)",
            f"  data delivered (PDRCH)        {self.count('delivered'):>3} / {n}"
            f"  ({self.transmissions} D2R transmissions)",
        ])


def paging_bits(paging: PagingMessage) -> np.ndarray:
    """Encode the paging fields carried on the PRDCH in this workflow.

    Parameters
    ----------
    paging : PagingMessage
        Paging message with ``transaction_id`` and ``n_occasions`` in 0..255.

    Returns
    -------
    ndarray of uint8, shape (16,)
        The transaction identifier followed by the number of access occasions,
        8 bits each, most significant bit first.

    Raises
    ------
    ValueError
        If either field does not fit in 8 bits.
    """
    fields = (paging.transaction_id, paging.n_occasions)
    if not all(0 <= f < (1 << PAGING_FIELD_BITS) for f in fields):
        raise ValueError("transaction_id and n_occasions must fit in 8 bits")
    return np.unpackbits(np.array(fields, dtype=np.uint8))


def on_air_bits(segment_bytes: int, repetitions: int) -> int:
    """Number of Manchester-coded bits one segment occupies on the PDRCH.

    Parameters
    ----------
    segment_bytes : int
        Segment payload size in bytes.
    repetitions : int
        Block-level repetition factor.

    Returns
    -------
    int
        Preamble bits plus the convolutionally coded and repeated segment
        (indication bits, payload and CRC).
    """
    info = SEGMENT_HEADER_BITS + 8 * segment_bytes + CRC_BITS
    return PREAMBLE.size + RATE_INV * info * repetitions


def affordable_segment_bytes(harvester: EnergyHarvester, load_w: float, config: InventoryConfig) -> int:
    """Largest segment the reader may request given the device's stored energy.

    Parameters
    ----------
    harvester : EnergyHarvester
        Energy storage of the device.
    load_w : float
        Power the device consumes while transmitting, in watts.
    config : InventoryConfig
        Provides the bit rate, repetition factor and the reader's own maximum
        segment size.

    Returns
    -------
    int
        Segment payload in bytes, between 0 (the device cannot afford any
        transmission) and ``config.max_segment_bytes``.
    """
    budget = harvester.max_tx_bits(config.bit_rate_bps, load_w)
    size = config.max_segment_bytes
    while size > 0 and on_air_bits(size, config.repetitions) > budget:
        size -= 1
    return size


def run_inventory(config: Optional[InventoryConfig] = None, rng=None) -> InventoryReport:
    """Run one service request end to end.

    Parameters
    ----------
    config : InventoryConfig or None, optional
        Scenario parameters; ``None`` uses the defaults.
    rng : numpy.random.Generator, int or None, optional
        Random generator or seed.

    Returns
    -------
    InventoryReport
        Per-device outcome and random access statistics.

    Raises
    ------
    KeyError
        If the device type is unknown.
    ValueError
        If the topology, scenario, modulation or paging fields are invalid.

    Notes
    -----
    The peak chip SNR of the PDRCH is taken to be the link-budget SNR, and the
    per-sample R2D SNR is the margin of the incident power over the device
    sensitivity plus a fixed 3 dB. Each device is assumed to recharge between
    two reader-triggered transmissions, so every transmission is checked
    against a fully charged storage.
    """
    config = config or InventoryConfig()
    rng = np.random.default_rng(rng)
    device_type = get_device(config.device_type)
    link = AmbientLink.for_device(device_type, config.topology, config.scenario,
                                  **{"fc_hz": config.fc_hz, **config.link_overrides})
    load_w = device_type.peak_power_w[1]
    r2d = R2DConfig()

    paging = PagingMessage(config.transaction_id, n_occasions=config.n_occasions or max(1, config.n_devices))
    page_bits = paging_bits(paging)
    page_waveform = prdch_encode(page_bits, r2d)

    distances = rng.uniform(config.min_distance_m, config.max_distance_m, config.n_devices)
    records, devices, harvesters = [], [], {}
    for device_id, distance in enumerate(distances):
        incident = link.incident_power_dbm(distance)
        record = DeviceRecord(device_id, float(distance), link.snr_db(distance, distance), link.is_powered(distance))
        harvester = replace(config.harvester)
        harvest_w = harvester.harvested_power_w(incident, config.ambient_harvest_w)
        duty = on_off_cycle(harvest_w, load_w, harvester.on_threshold_j, harvester.off_threshold_j)["duty_cycle"]
        record.on = record.powered and bool(rng.random() < duty)
        if record.on:
            harvester.energy_j, harvester.on = harvester.on_threshold_j, True
            rx = r2d_channel(page_waveform, incident - link.tag_sensitivity_dbm + R2D_SNR_AT_SENSITIVITY_DB, rng,
                             delay=int(rng.integers(0, r2d.symbol_len)),
                             sfo_ppm=config.residual_sfo_ppm * rng.choice([-1.0, 1.0]))
            decoded, crc_ok = prdch_decode(rx, page_bits.size, r2d)
            record.paged = crc_ok and bool(np.array_equal(decoded, page_bits))
        records.append(record)
        devices.append(AIoTDevice(device_id, available=record.paged))
        harvesters[device_id] = harvester

    access = run_random_access(devices, paging, rng)
    for device_id in access.identified:
        record = records[device_id]
        record.identified = True
        record.segment_bytes = affordable_segment_bytes(harvesters[device_id], load_w, config)
        if record.segment_bytes == 0:
            continue
        data = rng.integers(0, 256, config.payload_bytes, dtype=np.uint8).tobytes()

        def send(segment: Segment) -> Optional[Segment]:
            """Carry one segment from the device to the reader over the PDRCH.

            Parameters
            ----------
            segment : Segment
                Segment the reader requested from the device.

            Returns
            -------
            Segment or None
                The segment decoded by the reader, or ``None`` if the CRC
                failed, in which case the reader triggers a retransmission.
            """
            bits = segment.to_bits()
            rx, h = backscatter_channel(pdrch_encode(bits, config.repetitions, config.modulation),
                                        record.snr_db, rng)
            decoded, crc_ok = pdrch_decode(rx, bits.size, config.repetitions, h, config.modulation)
            return Segment.from_bits(decoded) if crc_ok else None

        received, record.transmissions = transfer_d2r(data, record.segment_bytes, send, config.max_attempts)
        record.delivered = received == data
    return InventoryReport(records, access)
