"""Bistatic/monostatic backscatter link budget for Ambient IoT devices (TR 38.848 style).

The device must first harvest enough power from the activator's carrier
(forward/powering link), then the reader must decode the reflected signal
(backscatter link) whose path loss is the product of two one-way losses.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import log10, pi

C = 299_792_458.0
KT_DBM_HZ = -174.0


def fspl_db(d_m: float, fc_hz: float) -> float:
    return 20 * log10(4 * pi * d_m * fc_hz / C)


@dataclass
class AmbientLink:
    fc_hz: float = 900e6
    tx_power_dbm: float = 30.0          # activator / carrier emitter
    tx_gain_dbi: float = 6.0
    rx_gain_dbi: float = 6.0
    tag_gain_dbi: float = 2.0
    modulation_loss_db: float = 6.0     # |dGamma|^2 / 4 and polarization mismatch
    tag_sensitivity_dbm: float = -20.0  # device A (pure passive) ~ -20 dBm, device B lower
    reader_nf_db: float = 7.0
    bandwidth_hz: float = 2 * 100e3     # Manchester at 100 kbps
    required_snr_db: float = 10.0
    extra_loss_db: float = 0.0          # shadowing / body / penetration margin

    def incident_power_dbm(self, d_fwd_m: float) -> float:
        return (self.tx_power_dbm + self.tx_gain_dbi + self.tag_gain_dbi
                - fspl_db(d_fwd_m, self.fc_hz) - self.extra_loss_db)

    def backscatter_power_dbm(self, d_fwd_m: float, d_bwd_m: float) -> float:
        return (self.incident_power_dbm(d_fwd_m) + self.tag_gain_dbi - self.modulation_loss_db
                + self.rx_gain_dbi - fspl_db(d_bwd_m, self.fc_hz) - self.extra_loss_db)

    @property
    def noise_dbm(self) -> float:
        return KT_DBM_HZ + 10 * log10(self.bandwidth_hz) + self.reader_nf_db

    def snr_db(self, d_fwd_m: float, d_bwd_m: float) -> float:
        return self.backscatter_power_dbm(d_fwd_m, d_bwd_m) - self.noise_dbm

    def is_powered(self, d_fwd_m: float) -> bool:
        return self.incident_power_dbm(d_fwd_m) >= self.tag_sensitivity_dbm

    def max_range_m(self, d_fwd_m: float | None = None) -> dict:
        """Largest reader distance satisfying both links.

        Monostatic (``d_fwd_m=None``): activator and reader co-located, d_fwd = d_bwd.
        Bistatic: the device sits ``d_fwd_m`` from the activator and the reader distance varies.
        """
        def bisect(ok, lo=0.01, hi=1e5):
            if not ok(lo):
                return 0.0
            for _ in range(100):
                mid = (lo * hi) ** 0.5
                lo, hi = (mid, hi) if ok(mid) else (lo, mid)
            return lo

        forward = bisect(self.is_powered)
        if d_fwd_m is None:
            reverse = bisect(lambda d: self.snr_db(d, d) >= self.required_snr_db)
            return {"forward_limited_m": forward, "backscatter_limited_m": reverse,
                    "range_m": min(forward, reverse)}
        reverse = bisect(lambda d: self.snr_db(d_fwd_m, d) >= self.required_snr_db)
        powered = self.is_powered(d_fwd_m)
        return {"forward_limited_m": forward, "backscatter_limited_m": reverse,
                "range_m": reverse if powered else 0.0}
