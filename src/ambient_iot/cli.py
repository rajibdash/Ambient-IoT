"""Ambient IoT: BER curves, a framed packet round trip, and link-budget ranges."""
from __future__ import annotations

import argparse

import numpy as np

from .link_budget import AmbientLink
from .phy import (backscatter_channel, ber_theory, build_frame, check_frame, manchester_decode,
                  manchester_encode, simulate_ber)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Ambient IoT backscatter PHY + link budget")
    p.add_argument("--fc", type=float, default=900e6)
    p.add_argument("--ptx", type=float, default=30.0, help="activator power [dBm]")
    p.add_argument("--sensitivity", type=float, default=-20.0, help="device power-up threshold [dBm]")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    rng = np.random.default_rng(a.seed)

    print("BER, Manchester-OOK backscatter (peak chip SNR)")
    print(f"{'SNR dB':>7}{'coh sim':>11}{'coh theory':>12}{'env sim':>11}{'env theory':>12}")
    for snr in range(0, 15, 2):
        print(f"{snr:>7}{simulate_ber(snr, coherent=True, rng=rng):>11.2e}{ber_theory(snr, True):>12.2e}"
              f"{simulate_ber(snr, coherent=False, rng=rng):>11.2e}{ber_theory(snr, False):>12.2e}")

    payload = rng.integers(0, 2, 96).astype(np.uint8)       # e.g. 96-bit EPC-like ID
    frame = build_frame(payload)
    rx, h = backscatter_channel(manchester_encode(frame), 12.0, rng)
    _, ok = check_frame(manchester_decode(rx, h), payload.size)
    print(f"\nPacket: {frame.size} bits ({payload.size} payload + preamble + CRC16) at 12 dB -> CRC {'OK' if ok else 'FAIL'}")

    print(f"\nLink budget @ {a.fc / 1e6:.0f} MHz, Ptx {a.ptx:.0f} dBm")
    for label, sens in [("Device A (passive)", a.sensitivity), ("Device B (energy storage)", a.sensitivity - 16)]:
        link = AmbientLink(fc_hz=a.fc, tx_power_dbm=a.ptx, tag_sensitivity_dbm=sens)
        r = link.max_range_m()
        print(f"  {label:<26} monostatic range {r['range_m']:7.1f} m "
              f"(powering {r['forward_limited_m']:.1f} m, backscatter {r['backscatter_limited_m']:.1f} m)")
    link = AmbientLink(fc_hz=a.fc, tx_power_dbm=a.ptx, tag_sensitivity_dbm=a.sensitivity - 16)
    r = link.max_range_m(d_fwd_m=5.0)
    print(f"  Bistatic, activator 5 m from device B: reader up to {r['range_m']:.1f} m")


if __name__ == "__main__":
    main()
