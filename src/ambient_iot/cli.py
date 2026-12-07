#!/usr/bin/env python3

"""Command-line demonstration of the Ambient IoT toolkit.

Author: Rajib Dash

Running ``ambient-iot`` (or ``python -m ambient_iot``) prints, in order:

1. the uncoded bit error rate of Manchester-coded OOK backscatter,
2. an uncoded framed packet round trip,
3. the backscatter link budget of a passive and an energy-storage device,
4. the uncoded bit error rate of BPSK,
5. the block error rate of the coded PDRCH with block-level repetition,
6. an R2D (PRDCH) round trip with unknown timing and a clock offset,
7. the link budget of every 3GPP device type in the chosen deployment,
8. the energy-harvesting ON/OFF cycle of every device type,
9. an end-to-end inventory run (paging, random access, data transfer).

Sections 1 to 3 are the original output of the tool and are kept unchanged.

Public API
----------
``build_parser()``
    The argument parser.
``main(argv=None)``
    Entry point; ``argv`` defaults to the process arguments.
``show_*``
    One function per printed section.
"""
from __future__ import annotations

import argparse

import numpy as np

from .devices import DEVICE_TYPES, DeviceType
from .energy import EnergyHarvester, on_off_cycle
from .link_budget import SCENARIO_DESCRIPTION, TOPOLOGY_READER, AmbientLink
from .phy import (backscatter_channel, ber_theory, build_frame, check_frame, manchester_decode,
                  manchester_encode, simulate_ber, simulate_bler)
from .r2d import R2DConfig, prdch_decode, prdch_encode, r2d_channel, simulate_r2d_ber
from .workflow import InventoryConfig, run_inventory

__author__ = "Rajib Dash"


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser.

    Returns
    -------
    argparse.ArgumentParser
        Parser for the carrier frequency, reader power, device sensitivity,
        deployment (topology and scenario), number of devices and random seed.
    """
    p = argparse.ArgumentParser(description="Ambient IoT PHY, MAC, energy and link-budget demonstration")
    p.add_argument("--fc", type=float, default=900e6, help="carrier frequency [Hz]")
    p.add_argument("--ptx", type=float, default=None,
                   help="activator power [dBm] (default: 30; device-type section: 23 for topology 2)")
    p.add_argument("--sensitivity", type=float, default=-20.0,
                   help="device power-up threshold [dBm]; other device types shift by the same amount")
    p.add_argument("--topology", type=int, choices=sorted(TOPOLOGY_READER), default=1,
                   help="1: base station is the reader, 2: an intermediate UE is the reader")
    p.add_argument("--scenario", choices=sorted(SCENARIO_DESCRIPTION), default="D1",
                   help="D1: indoor base station, D2: outdoor base station")
    p.add_argument("--devices", type=int, default=20, help="number of devices in the inventory run")
    p.add_argument("--seed", type=int, default=1)
    return p


def link_overrides(args: argparse.Namespace, device: DeviceType) -> dict:
    """Translate command-line options into link-budget fields for one device type.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed command-line arguments.
    device : DeviceType
        Device type the link is built for.

    Returns
    -------
    dict
        ``AmbientLink`` fields: the carrier frequency, the device sensitivity
        shifted by the difference between ``--sensitivity`` and the device 1
        default, and the reader power if ``--ptx`` was given.
    """
    shift = args.sensitivity - DEVICE_TYPES["1"].sensitivity_dbm
    overrides = {"fc_hz": args.fc, "tag_sensitivity_dbm": device.sensitivity_dbm + shift}
    if args.ptx is not None:
        overrides["tx_power_dbm"] = args.ptx
    return overrides


def show_d2r_ber(rng: np.random.Generator) -> None:
    """Print simulated and closed-form bit error rates of uncoded OOK backscatter.

    Parameters
    ----------
    rng : numpy.random.Generator
        Random generator for the Monte-Carlo runs.
    """
    print("BER, Manchester-OOK backscatter (peak chip SNR)")
    print(f"{'SNR dB':>7}{'coh sim':>11}{'coh theory':>12}{'env sim':>11}{'env theory':>12}")
    for snr in range(0, 15, 2):
        print(f"{snr:>7}{simulate_ber(snr, coherent=True, rng=rng):>11.2e}{ber_theory(snr, True):>12.2e}"
              f"{simulate_ber(snr, coherent=False, rng=rng):>11.2e}{ber_theory(snr, False):>12.2e}")


def show_bpsk_ber(rng: np.random.Generator) -> None:
    """Print simulated and closed-form bit error rates of uncoded BPSK.

    Parameters
    ----------
    rng : numpy.random.Generator
        Random generator for the Monte-Carlo runs.
    """
    print("\nD2R (PDRCH) uncoded BER, Manchester-BPSK, coherent (peak chip SNR)")
    print(f"{'SNR dB':>7}{'sim':>11}{'theory':>12}{'OOK theory':>12}")
    for snr in range(-4, 7, 2):
        print(f"{snr:>7}{simulate_ber(snr, rng=rng, modulation='bpsk'):>11.2e}"
              f"{ber_theory(snr, True, 'bpsk'):>12.2e}{ber_theory(snr, True):>12.2e}")


def show_d2r_packet(rng: np.random.Generator) -> None:
    """Send one uncoded framed packet over the D2R link and print the CRC result.

    Parameters
    ----------
    rng : numpy.random.Generator
        Random generator for the payload and the channel.
    """
    payload = rng.integers(0, 2, 96).astype(np.uint8)       # e.g. 96-bit EPC-like ID
    frame = build_frame(payload)
    rx, h = backscatter_channel(manchester_encode(frame), 12.0, rng)
    _, ok = check_frame(manchester_decode(rx, h), payload.size)
    print(f"\nPacket: {frame.size} bits ({payload.size} payload + preamble + CRC16) at 12 dB "
          f"-> CRC {'OK' if ok else 'FAIL'}")


def show_d2r_bler(rng: np.random.Generator) -> None:
    """Print the block error rate of the coded PDRCH for several repetition factors.

    Parameters
    ----------
    rng : numpy.random.Generator
        Random generator for the Monte-Carlo runs.
    """
    print("\nD2R (PDRCH) BLER, 96-bit payload + CRC16, LTE convolutional code, coherent OOK")
    print(f"{'SNR dB':>7}{'uncoded':>10}{'coded x1':>10}{'coded x2':>10}{'coded x4':>10}   (xR = block repetitions)")
    for snr in range(-6, 3, 2):
        uncoded = 1 - (1 - ber_theory(snr, True)) ** 112
        coded = "".join(f"{simulate_bler(snr, repetitions=r, rng=rng):>10.3f}" for r in (1, 2, 4))
        print(f"{snr:>7}{uncoded:>10.3f}{coded}")


def show_r2d(rng: np.random.Generator) -> None:
    """Print an R2D frame round trip and the effect of chip-level time tracking.

    Parameters
    ----------
    rng : numpy.random.Generator
        Random generator for the payload and the channel.
    """
    cfg = R2DConfig()
    payload = rng.integers(0, 2, 32).astype(np.uint8)
    rx = r2d_channel(prdch_encode(payload, cfg), 10.0, rng, delay=137, sfo_ppm=10_000)
    decoded, ok = prdch_decode(rx, payload.size, cfg)
    good = ok and np.array_equal(decoded, payload)
    print(f"\nR2D (PRDCH) OFDM-based OOK, {cfg.chips_per_symbol} chips per OFDM symbol, envelope detector")
    print(f"  32-bit frame at 10 dB, unknown delay, 1 % clock offset -> CRC {'OK' if good else 'FAIL'}")
    for sfo in (0, 10_000, 20_000):
        on = simulate_r2d_ber(10.0, 2000, cfg, rng, sfo, track=True)
        off = simulate_r2d_ber(10.0, 2000, cfg, rng, sfo, track=False)
        print(f"  SFO {sfo:>6} ppm: BER {on:.1e} with Manchester time tracking, {off:.1e} without")


def show_link_budget(args: argparse.Namespace) -> None:
    """Print the backscatter link budget of a passive and an energy-storage device.

    This is the generic two-hop backscatter budget: device A is powered only by
    the incident RF signal, device B has energy storage and therefore a 16 dB
    lower activation threshold.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed command-line arguments.
    """
    ptx = 30.0 if args.ptx is None else args.ptx
    print(f"\nLink budget @ {args.fc / 1e6:.0f} MHz, Ptx {ptx:.0f} dBm")
    for label, sens in [("Device A (passive)", args.sensitivity),
                        ("Device B (energy storage)", args.sensitivity - 16)]:
        link = AmbientLink(fc_hz=args.fc, tx_power_dbm=ptx, tag_sensitivity_dbm=sens)
        r = link.max_range_m()
        print(f"  {label:<26} monostatic range {r['range_m']:7.1f} m "
              f"(powering {r['forward_limited_m']:.1f} m, backscatter {r['backscatter_limited_m']:.1f} m)")
    link = AmbientLink(fc_hz=args.fc, tx_power_dbm=ptx, tag_sensitivity_dbm=args.sensitivity - 16)
    r = link.max_range_m(d_fwd_m=5.0)
    print(f"  Bistatic, activator 5 m from device B: reader up to {r['range_m']:.1f} m")


def show_device_link_budget(args: argparse.Namespace) -> None:
    """Print the maximum range of every 3GPP device type in the chosen deployment.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed command-line arguments.
    """
    reference = AmbientLink.for_device("1", args.topology, args.scenario, **link_overrides(args, DEVICE_TYPES["1"]))
    print(f"\nDevice types 1 / 2a / 2b / C @ {args.fc / 1e6:.0f} MHz, reader {reference.tx_power_dbm:.0f} dBm")
    print(f"  topology {args.topology}: {TOPOLOGY_READER[args.topology]} is the reader; "
          f"scenario {args.scenario}: {SCENARIO_DESCRIPTION[args.scenario]}")
    for name, device in DEVICE_TYPES.items():
        link = AmbientLink.for_device(device, args.topology, args.scenario, **link_overrides(args, device))
        r = link.max_range_m()
        if device.is_active:
            kind = f"active, {device.tx_power_dbm[1]:.0f} dBm"
        else:
            kind = "backscatter + amplifier" if device.amplification else "backscatter"
        print(f"  Device {name:<3}{kind:<25} monostatic range {r['range_m']:8.1f} m "
              f"(forward {r['forward_limited_m']:.1f} m, D2R {r['d2r_limited_m']:.1f} m)")


def format_duration(seconds: float) -> str:
    """Format a duration with a readable unit.

    Parameters
    ----------
    seconds : float
        Duration in seconds; may be infinite.

    Returns
    -------
    str
        The duration in ms, s or h, or ``"never"`` for an infinite duration.
    """
    if seconds == float("inf"):
        return "never"
    if seconds < 1:
        return f"{seconds * 1e3:.1f} ms"
    return f"{seconds:.1f} s" if seconds < 3600 else f"{seconds / 3600:.1f} h"


def show_energy(args: argparse.Namespace, distance_m: float = 5.0) -> None:
    """Print the RF energy-harvesting ON/OFF cycle of every device type.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed command-line arguments.
    distance_m : float, optional
        Distance between the reader and the devices.
    """
    harvester = EnergyHarvester()
    link = AmbientLink.for_device("1", args.topology, args.scenario, **link_overrides(args, DEVICE_TYPES["1"]))
    incident = link.incident_power_dbm(distance_m)
    harvest = harvester.harvested_power_w(incident)
    print(f"\nEnergy harvesting, RF only, {distance_m:.0f} m from the reader "
          f"(incident {incident:.1f} dBm, harvested {harvest * 1e6:.1f} uW)")
    for name, device in DEVICE_TYPES.items():
        load = device.peak_power_w[1]
        cycle = on_off_cycle(harvest, load, harvester.on_threshold_j, harvester.off_threshold_j)
        state = ("always ON" if cycle["duty_cycle"] >= 1 else
                 f"ON {format_duration(cycle['t_on_s'])}, then OFF {format_duration(cycle['t_off_s'])}")
        print(f"  Device {name:<3} peak load {load * 1e6:>8.0f} uW  available {cycle['duty_cycle']:>8.3%}  {state}")


def show_workflow(args: argparse.Namespace, rng: np.random.Generator) -> None:
    """Run and print an end-to-end inventory of device type 1.

    Devices are spread over 1.5 times the device's maximum range so that some
    of them are out of reach of the forward link.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed command-line arguments.
    rng : numpy.random.Generator
        Random generator for the run.
    """
    overrides = link_overrides(args, DEVICE_TYPES["1"])
    reach = AmbientLink.for_device("1", args.topology, args.scenario, **overrides).max_range_m()["range_m"]
    config = InventoryConfig(n_devices=args.devices, topology=args.topology, scenario=args.scenario,
                             fc_hz=args.fc, max_distance_m=max(2.0, 1.5 * reach), link_overrides=overrides)
    print(f"\nInventory workflow: {config.n_devices} devices of type 1 within {config.max_distance_m:.1f} m, "
          f"{config.payload_bytes}-byte data in segments of up to {config.max_segment_bytes} bytes")
    print(run_inventory(config, rng).summary())


def main(argv=None) -> None:
    """Run the command-line demonstration.

    Parameters
    ----------
    argv : list of str or None, optional
        Command-line arguments; ``None`` uses ``sys.argv``.
    """
    a = build_parser().parse_args(argv)
    rng = np.random.default_rng(a.seed)
    show_d2r_ber(rng)
    show_d2r_packet(rng)
    show_link_budget(a)
    show_bpsk_ber(rng)
    show_d2r_bler(rng)
    show_r2d(rng)
    show_device_link_budget(a)
    show_energy(a)
    show_workflow(a, rng)


if __name__ == "__main__":
    main()
