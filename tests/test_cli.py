#!/usr/bin/env python3

"""Tests of the ``ambient-iot`` command-line demonstration.

Author: Rajib Dash
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ambient_iot.cli import build_parser, format_duration, link_overrides, main
from ambient_iot.devices import DEVICE_TYPES

__author__ = "Rajib Dash"

SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.fixture(scope="module")
def default_output():
    """Output of one default CLI run, shared by the tests that only read it."""
    with pytest.MonkeyPatch.context() as patch:
        lines = []
        patch.setattr("builtins.print", lambda *args, **kwargs: lines.append(" ".join(map(str, args))))
        main([])
    return "\n".join(lines)


@pytest.mark.parametrize("heading", [
    "BER, Manchester-OOK backscatter (peak chip SNR)",
    "Packet: 120 bits",
    "Link budget @ 900 MHz, Ptx 30 dBm",
    "D2R (PDRCH) uncoded BER, Manchester-BPSK",
    "D2R (PDRCH) BLER",
    "R2D (PRDCH) OFDM-based OOK",
    "Device types 1 / 2a / 2b / C @ 900 MHz, reader 30 dBm",
    "Energy harvesting, RF only",
    "Inventory workflow: 20 devices",
])
def test_default_run_prints_every_section(default_output, heading):
    """The default run covers the PHY, link budget, energy and workflow sections."""
    assert heading in default_output


def test_original_output_is_preserved(default_output):
    """The first three sections still print exactly what the README's sample output shows."""
    # These lines are quoted from the README; seed 1 makes the simulated values reproducible.
    for line in (
        "      6   2.26e-02    2.30e-02   6.81e-02    6.83e-02",
        "     10   7.40e-04    7.83e-04   3.70e-03    3.37e-03",
        "  Device A (passive)         monostatic range    21.1 m (powering 21.1 m, backscatter 105.5 m)",
        "  Device B (energy storage)  monostatic range   105.5 m (powering 132.9 m, backscatter 105.5 m)",
    ):
        assert line in default_output


def test_default_run_reports_all_device_types(default_output):
    """The device link budget and energy sections list device types 1, 2a, 2b and C."""
    for name in DEVICE_TYPES:
        assert default_output.count(f"Device {name} ") == 2


def test_default_run_shows_expected_results(default_output):
    """Headline results: CRCs pass, device 1 reaches 21.1 m, and tracking fixes the clock offset."""
    assert "at 12 dB -> CRC OK" in default_output
    assert "1 % clock offset -> CRC OK" in default_output
    assert "monostatic range     21.1 m (forward 21.1 m, D2R 105.5 m)" in default_output
    assert "topology 1: base station (gNB) is the reader" in default_output


def test_deployment_options_change_the_link_budget(capsys):
    """Topology 2 selects the 23 dBm UE reader and the device count is configurable."""
    main(["--topology", "2", "--scenario", "D2", "--devices", "5", "--seed", "2"])
    out = capsys.readouterr().out
    assert "Device types 1 / 2a / 2b / C @ 900 MHz, reader 23 dBm" in out
    assert "topology 2: intermediate UE is the reader" in out
    assert "scenario D2: indoor devices, outdoor base station" in out
    assert "Inventory workflow: 5 devices" in out


def test_reader_power_and_frequency_options(capsys):
    """--fc and --ptx override the carrier frequency and the reader power in both link budgets."""
    main(["--fc", "2.4e9", "--ptx", "36", "--sensitivity", "-18", "--devices", "3"])
    out = capsys.readouterr().out
    assert "Link budget @ 2400 MHz, Ptx 36 dBm" in out
    assert "Device types 1 / 2a / 2b / C @ 2400 MHz, reader 36 dBm" in out


def test_sensitivity_option_shifts_every_device_type():
    """--sensitivity sets device 1's threshold and moves the other types by the same amount."""
    args = build_parser().parse_args(["--sensitivity", "-18"])
    assert link_overrides(args, DEVICE_TYPES["1"])["tag_sensitivity_dbm"] == -18.0
    assert link_overrides(args, DEVICE_TYPES["2a"])["tag_sensitivity_dbm"] == -34.0
    assert "tx_power_dbm" not in link_overrides(args, DEVICE_TYPES["1"])


def test_invalid_option_values_are_rejected():
    """Unknown topologies and scenarios stop the parser."""
    for argv in (["--topology", "3"], ["--scenario", "D9"]):
        with pytest.raises(SystemExit):
            build_parser().parse_args(argv)


@pytest.mark.parametrize("seconds,text", [
    (0.009, "9.0 ms"), (75.2, "75.2 s"), (7200.0, "2.0 h"), (float("inf"), "never"),
])
def test_format_duration(seconds, text):
    """Durations are printed in ms, s or h, and infinity as 'never'."""
    assert format_duration(seconds) == text


def test_module_entry_point_runs():
    """``python -m ambient_iot`` exits successfully and prints the demonstration."""
    # The subprocess does not inherit pytest's ``pythonpath`` setting.
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(SRC), os.environ.get("PYTHONPATH", "")]))
    result = subprocess.run([sys.executable, "-m", "ambient_iot", "--devices", "3"],
                            capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 0, result.stderr
    assert "Inventory workflow: 3 devices" in result.stdout
