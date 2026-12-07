# Ambient-IoT

[![CI](https://github.com/rajibdash/Ambient-IoT/actions/workflows/ci.yml/badge.svg)](https://github.com/rajibdash/Ambient-IoT/actions/workflows/ci.yml) 

**Ambient IoT** is the battery-less, ultra-low-power device class 3GPP studied in Rel-18 (TR 38.848), began
normative work on in Rel-19, and extends in Rel-20/6G. Devices harvest RF energy and talk back with
**backscatter**: they modulate the reflection of a carrier sent by an activator.

This repo models both halves of the link: the device-to-reader PHY and the two-hop link budget.

Pure NumPy.

## What it does

| Module | Contents |
|---|---|
| `ambient_iot.phy` | Manchester-coded OOK, CRC-16/CCITT framing with preamble, backscatter channel, coherent and envelope (non-coherent) detectors, Monte-Carlo BER and closed-form BER |
| `ambient_iot.link_budget` | Powering (forward) link vs. device sensitivity, backscatter (reverse) link with 40 dB/decade loss, monostatic and bistatic max range |

Closed-form BER (peak chip SNR γ = a²/σ²):

- coherent Manchester: `Q(√γ)`
- envelope comparison: `½·exp(−γ/2)`

## Quick start

```bash
pip install -e ".[dev]"
pytest -q
ambient-iot                        # 900 MHz, 30 dBm activator
ambient-iot --fc 2.4e9 --ptx 36 --sensitivity -18
```

Sample output:

```
BER, Manchester-OOK backscatter (peak chip SNR)
 SNR dB    coh sim  coh theory    env sim  env theory
      6   2.26e-02    2.30e-02   6.81e-02    6.83e-02
     10   7.40e-04    7.83e-04   3.70e-03    3.37e-03

Link budget @ 900 MHz, Ptx 30 dBm
  Device A (passive)         monostatic range    21.1 m (powering 21.1 m, backscatter 105.5 m)
  Device B (energy storage)  monostatic range   105.5 m (powering 132.9 m, backscatter 105.5 m)
```

The key Ambient IoT insight shows up directly: **pure passive devices are limited by powering, not by the
reader.** Devices with energy storage (lower activation threshold) shift the bottleneck to the backscatter link.
Bistatic deployments (activator near the device) then extend the reader range much further.

## Alignment with the reference document

The repository is aligned with [`Ambient IoT.pdf`](Ambient%20IoT.pdf), an overview of Ambient IoT (A-IoT) in the
3GPP RAN standards. The document describes Rel-19 as containing both the study of A-IoT solutions and the
concluded normative phase (physical layer and MAC specifications), and Rel-20 as extending them to outdoor
scenarios, active devices, device type C, topology 2 and device-originated traffic.

Everything in the sections above is unchanged. The table lists what the document describes and where it is now
modelled.

| Topic in the document | Status before | Now modelled in |
|---|---|---|
| D2R modulation: OOK **and BPSK** | OOK only | `ambient_iot.phy` (`modulate`, `ber_theory`, `simulate_ber`) |
| D2R line coding: Manchester | Present | `ambient_iot.phy` (unchanged) |
| D2R channel coding: convolutional code with the LTE generator polynomials | Missing | `ambient_iot.coding` (`conv_encode`, `conv_decode`) |
| D2R block-level repetition within one PDRCH transmission | Missing | `ambient_iot.coding` (`repeat_blocks`, `combine_repetitions`), `ambient_iot.phy` (`pdrch_encode`, `pdrch_decode`) |
| R2D link (PRDCH): OFDM-based OOK with several chips per OFDM symbol | Missing | `ambient_iot.r2d` (`ook_ofdm_modulate`) |
| R2D synchronisation on the preamble that follows the start indicator | Missing | `ambient_iot.r2d` (`acquire_timing`) |
| R2D Manchester coding for chip-level time tracking | Missing | `ambient_iot.r2d` (`r2d_demodulate`) |
| Device types 1, 2a, 2b and C | "Device A / B" only | `ambient_iot.devices` |
| Active transmission and Rel-20 transmit-power ranges | Backscatter only | `ambient_iot.link_budget` (`active_power_dbm`, `AmbientLink.for_device`) |
| Deployment scenarios D1 / D2 and topologies 1 / 2 | Missing | `ambient_iot.link_budget` (`deployment_overrides`) |
| Energy harvesting, ON/OFF cycle, no request beyond the accumulated energy | Static threshold only | `ambient_iot.energy` |
| MAC: A-IoT paging, transaction ID, duplicate-response avoidance | Missing | `ambient_iot.mac` (`PagingMessage`, `AIoTDevice`) |
| MAC: random access with access occasions, re-access, contention-free access | Missing | `ambient_iot.mac` (`run_random_access`) |
| MAC: D2R segmentation without sequence numbers, reader-triggered retransmission | Missing | `ambient_iot.mac` (`segment_d2r`, `transfer_d2r`) |
| Complete procedure from service request to data delivery | Missing | `ambient_iot.workflow` (`run_inventory`) |

## Device types

Classification from the document (its Fig. 2), plus the transmit-power ranges it gives for the Rel-20 evaluations.

| Device | Storage | Technology | Peak power consumption | R2D and/or D2R amplification | SFO | Scenario | Max. transmit power |
|---|---|---|---|---|---|---|---|
| 1 | Yes | Backscattering | 1 µW | No | up to 10⁵ ppm | Indoor | n/a (reflects the carrier) |
| 2a | Yes | Backscattering | Few hundred µW | Yes | up to 10⁵ ppm | Indoor / outdoor | n/a (reflects the carrier) |
| 2b | Yes | Active transmission | Few hundred µW | Yes | up to 10⁵ ppm | Indoor / outdoor | −20 to −10 dBm |
| C | Yes | Active transmission | 1 mW to 10 mW | Yes | up to 10⁵ ppm | Indoor / outdoor | −3 to 5 dBm |

`ambient_iot.devices` adds two representative modelling values per type that are **not** from the document: the
sensitivity (−20 dBm for device 1, −36 dBm for 2a, −50 dBm for 2b and C) and a 10 dB reflection-amplifier gain
for device 2a.

## Architecture and design

### Deployment topologies

In topology 1 the base station is the reader; in topology 2 an intermediate UE is. In both, the node that talks
directly to the device is called the *reader*.

```mermaid
flowchart TB
    subgraph T1["Topology 1"]
        direction LR
        BS1["gNB (reader)"] <-->|"R2D / D2R"| DEV1["Device"]
    end
    subgraph T2["Topology 2"]
        direction LR
        BS2["gNB"] <-->|"Uu"| UE["UE (reader)"] <-->|"R2D / D2R"| DEV2["Device"]
    end
```

### Package architecture

Each layer uses the layers to its right. `cli.py` also calls the other modules directly to print their sections.

```mermaid
flowchart LR
    CLI["cli.py"] --> WF["workflow.py"]
    WF --> MAC["mac.py"]
    WF --> R2D["r2d.py"]
    WF --> PHY["phy.py"]
    WF --> LB["link_budget.py"]
    WF --> EN["energy.py"]
    R2D --> PHY
    PHY --> COD["coding.py"]
    LB --> DEV["devices.py"]
```

### D2R link: PDRCH transmit and receive chain

```mermaid
flowchart TB
    subgraph TX["Device: pdrch_encode"]
        direction LR
        A["CRC-16"] --> B["Conv. code<br/>rate 1/3"] --> C["Repeat xR"] --> D["Manchester"] --> E["OOK / BPSK"]
    end
    subgraph RX["Reader: pdrch_decode"]
        direction LR
        F["Soft detect"] --> G["Combine xR"] --> H["Viterbi"] --> I["CRC check"]
    end
    TX -->|"backscatter channel"| RX
```

A known preamble is sent ahead of the coded block. The detector is coherent or, for OOK, an envelope detector.

### R2D link: PRDCH transmit and receive chain

```mermaid
flowchart TB
    subgraph TX["Reader: prdch_encode"]
        direction LR
        A["CRC-16"] --> B["Manchester"] --> C["Start indicator<br/>+ preamble"] --> D["OFDM-based OOK<br/>M chips / symbol"]
    end
    subgraph RX["Device: prdch_decode"]
        direction LR
        E["Envelope<br/>detector"] --> F["Timing<br/>acquisition"] --> G["Chip compare<br/>+ time tracking"] --> H["CRC check"]
    end
    TX -->|"delay, clock offset, noise"| RX
```

### MAC procedure

```mermaid
%%{init: {"sequence": {"mirrorActors": false, "messageMargin": 22, "height": 36, "boxMargin": 6}}}%%
sequenceDiagram
    participant CN as Core network
    participant R as Reader
    participant D as Device
    CN->>R: Service request
    R->>D: Paging (transaction ID, device or group ID)
    D->>R: Random ID in an access occasion
    alt One device in the occasion
        R->>D: Contention resolution
        D->>R: Device ID
    else Collision
        R->>D: Resources for re-access
    end
    loop Each D2R segment
        D->>R: Segment (segmented, last, data)
        R-->>D: Retransmit if the CRC fails
    end
```

A device answers the paging only if it is ON, is addressed, and has not already completed that transaction. The
reader never requests a segment that needs more than the device's accumulated energy.

### Energy harvesting: ON/OFF cycle

```mermaid
stateDiagram-v2
    direction LR
    [*] --> OFF
    OFF --> ON: charged
    ON --> OFF: depleted
    OFF: OFF (harvesting, unavailable)
    ON: ON (receives and transmits)
```

The device turns ON when its stored energy reaches the ON threshold and OFF when it falls to the OFF threshold.
The fraction of time it is available is `min(1, harvested power / consumed power)`.

### End-to-end workflow (`ambient_iot.workflow.run_inventory`)

```mermaid
flowchart LR
    A["Link budget:<br/>powered?"] --> B["Energy:<br/>ON?"] --> C["Paging<br/>(PRDCH)"] --> D["Random<br/>access"] --> E["Segments<br/>(PDRCH)"] --> F["Data<br/>delivered"]
```

A segment that fails its CRC is retransmitted. A device that fails any step (not powered, OFF, paging not
decoded, or a segment lost after the allowed attempts) is not served; the report records the last stage it
reached.

## Module reference for the added functionality

| Module | Contents |
|---|---|
| `ambient_iot.coding` | LTE rate-1/3 tail-biting convolutional encoder (generators 133, 171, 165 octal), soft-input Viterbi decoder, block-level repetition and soft combining |
| `ambient_iot.phy` (extended) | BPSK next to OOK, soft Manchester detection, the coded PDRCH chain (`pdrch_encode`, `pdrch_decode`) and its Monte-Carlo BLER (`simulate_bler`) |
| `ambient_iot.r2d` | PRDCH: OFDM-based OOK waveform with M chips per OFDM symbol, frame with start indicator and preamble, timing acquisition, envelope detection with Manchester-based time tracking, R2D BER |
| `ambient_iot.devices` | Device types 1, 2a, 2b and C |
| `ambient_iot.link_budget` (extended) | Active (one-way) D2R link, reflection amplifier, deployment scenarios D1 / D2, topologies 1 / 2, `AmbientLink.for_device` |
| `ambient_iot.energy` | RF and multi-source harvesting, storage with ON/OFF hysteresis, duty cycle, energy check before a transmission |
| `ambient_iot.mac` | Paging, contention-based and contention-free random access, D2R segmentation, reader-triggered retransmission |
| `ambient_iot.workflow` | One service request through every layer, with a per-device report |
| `ambient_iot.cli` (extended) | The original output followed by sections for every module above |

Additional closed-form BER (peak chip SNR γ = a²/σ²):

- coherent Manchester-BPSK: `Q(2√γ)`, 6 dB better than OOK at equal peak amplitude

Every module, class and function carries a docstring that describes its parameters, return values and errors, so
`help(ambient_iot.phy.pdrch_encode)` (or any other name) prints the full API description.

## Repository structure

```
Ambient-IoT/
├── .github/
│   └── workflows/
│       └── ci.yml               # CI: tests on Python 3.10-3.13, CLI smoke runs, package build
├── docs/
│   └── TEST_RESULTS.md          # test report: summary, full pytest output, CLI output
├── src/
│   └── ambient_iot/
│       ├── __init__.py          # package description, version, author
│       ├── __main__.py          # python -m ambient_iot
│       ├── cli.py               # ambient-iot command-line demonstration
│       ├── coding.py            # LTE convolutional code and block repetition
│       ├── devices.py           # device types 1, 2a, 2b, C
│       ├── energy.py            # energy harvesting and ON/OFF cycle
│       ├── link_budget.py       # forward and D2R link budget, scenarios, topologies
│       ├── mac.py               # paging, random access, segmentation
│       ├── phy.py               # D2R physical layer (PDRCH)
│       ├── r2d.py               # R2D physical layer (PRDCH)
│       └── workflow.py          # end-to-end inventory workflow
├── tests/
│   ├── test_ambient_iot.py      # original tests: uncoded OOK PHY and backscatter link budget
│   ├── test_cli.py              # command-line demonstration
│   ├── test_coding.py           # convolutional code and repetition
│   ├── test_documentation.py    # author line and docstrings in every Python file
│   ├── test_energy.py           # energy harvesting
│   ├── test_link_budget.py      # device types and extended link budget
│   ├── test_mac.py              # paging, random access, segmentation
│   ├── test_phy.py              # BPSK and the coded PDRCH chain
│   ├── test_r2d.py              # PRDCH waveform, synchronisation, time tracking
│   └── test_workflow.py         # end-to-end workflow
├── .gitignore
├── Ambient IoT.pdf              # reference document
├── LICENSE
├── README.md
├── pyproject.toml               # package metadata, dependencies, pytest configuration
└── requirements.txt
```

The layout is the original one: source code under `src/ambient_iot/`, tests under `tests/`. The only new folder is
`docs/`, which holds the test report.

## Extended usage

Additional command-line options:

```bash
ambient-iot --topology 2                 # an intermediate UE is the reader (23 dBm, 0 dBi)
ambient-iot --scenario D2                # outdoor base station, 20 dB penetration loss per hop
ambient-iot --devices 50 --seed 7        # size and seed of the inventory run
python -m ambient_iot --help
```

Output that follows the original sections shown under *Quick start* (BPSK rows abbreviated):

```
D2R (PDRCH) uncoded BER, Manchester-BPSK, coherent (peak chip SNR)
 SNR dB        sim      theory  OOK theory
     -4   1.04e-01    1.03e-01    2.64e-01
      0   2.32e-02    2.28e-02    1.59e-01
      4   7.30e-04    7.63e-04    5.65e-02

D2R (PDRCH) BLER, 96-bit payload + CRC16, LTE convolutional code, coherent OOK
 SNR dB   uncoded  coded x1  coded x2  coded x4   (xR = block repetitions)
     -6     1.000     1.000     0.930     0.060
     -4     1.000     0.990     0.320     0.000
     -2     1.000     0.730     0.000     0.000
      0     1.000     0.050     0.000     0.000
      2     1.000     0.000     0.000     0.000

R2D (PRDCH) OFDM-based OOK, 4 chips per OFDM symbol, envelope detector
  32-bit frame at 10 dB, unknown delay, 1 % clock offset -> CRC OK
  SFO      0 ppm: BER 0.0e+00 with Manchester time tracking, 0.0e+00 without
  SFO  10000 ppm: BER 0.0e+00 with Manchester time tracking, 5.1e-01 without
  SFO  20000 ppm: BER 0.0e+00 with Manchester time tracking, 5.4e-01 without

Device types 1 / 2a / 2b / C @ 900 MHz, reader 30 dBm
  topology 1: base station (gNB) is the reader; scenario D1: indoor devices, indoor base station
  Device 1  backscatter               monostatic range     21.1 m (forward 21.1 m, D2R 105.5 m)
  Device 2a backscatter + amplifier   monostatic range    132.9 m (forward 132.9 m, D2R 187.5 m)
  Device 2b active, -10 dBm           monostatic range    665.8 m (forward 665.8 m, D2R 3333.1 m)
  Device C  active, 5 dBm             monostatic range    665.8 m (forward 665.8 m, D2R 18743.6 m)

Energy harvesting, RF only, 5 m from the reader (incident -7.5 dBm, harvested 53.2 uW)
  Device 1   peak load        1 uW  available 100.000%  always ON
  Device 2a  peak load      500 uW  available  10.640%  ON 9.0 ms, then OFF 75.2 ms
  Device 2b  peak load      500 uW  available  10.640%  ON 9.0 ms, then OFF 75.2 ms
  Device C   peak load    10000 uW  available   0.532%  ON 0.4 ms, then OFF 75.2 ms

Inventory workflow: 20 devices of type 1 within 31.6 m, 12-byte data in segments of up to 8 bytes
  powered by the forward link    13 / 20
  ON when paged                  13 / 20
  decoded paging (PRDCH)         13 / 20
  identified by random access    13 / 20  (4 rounds, 28 occasions, 4 collisions)
  data delivered (PDRCH)         13 / 20  (26 D2R transmissions)
```

What the added sections show:

- **Channel coding and repetition extend D2R coverage.** An uncoded 112-bit block is lost at every SNR in the
  table; the convolutional code delivers it from about 0 dB, and each doubling of the block repetitions buys
  roughly another 3 dB.
- **Manchester coding is what keeps the R2D link alive.** With a clock offset of 1 % the device decodes noise
  unless it uses the mid-bit transitions to track chip timing.
- **Coverage follows device capability.** Device 1 is limited by powering; the amplified and active types reach
  further, and the active types close the link at the 50 to 500 m distances of the Rel-20 evaluations.
- **Higher-power devices are rarely available on RF energy alone**, which is why they rely on energy storage
  and on other ambient sources.

Python API:

```python
import numpy as np
from ambient_iot.phy import backscatter_channel, pdrch_decode, pdrch_encode
from ambient_iot.r2d import prdch_decode, prdch_encode, r2d_channel
from ambient_iot.link_budget import AmbientLink
from ambient_iot.energy import on_off_cycle
from ambient_iot.mac import AIoTDevice, PagingMessage, run_random_access
from ambient_iot.workflow import InventoryConfig, run_inventory

payload = np.random.default_rng(0).integers(0, 2, 96).astype(np.uint8)

# D2R: coded PDRCH, two block repetitions, BPSK, coherent reader at 0 dB
rx, h = backscatter_channel(pdrch_encode(payload, repetitions=2, modulation="bpsk"), snr_db=0.0, rng=1)
decoded, crc_ok = pdrch_decode(rx, payload_len=96, repetitions=2, h=h, modulation="bpsk")

# R2D: OFDM-based OOK received with an unknown delay and a 1 % clock offset
rx = r2d_channel(prdch_encode(payload[:32]), snr_db=10.0, rng=1, delay=200, sfo_ppm=10_000)
decoded, crc_ok = prdch_decode(rx, payload_len=32)

# Link budget of device type C served by a UE reader (topology 2)
print(AmbientLink.for_device("C", topology=2).max_range_m())

# Energy: availability of a 500 uW device harvesting 50 uW
print(on_off_cycle(harvest_w=50e-6, load_w=500e-6, on_threshold_j=5e-6, off_threshold_j=1e-6))

# MAC: contention-based random access of 50 devices
result = run_random_access([AIoTDevice(i) for i in range(50)], PagingMessage(transaction_id=1, n_occasions=32), rng=0)
print(len(result.identified), result.rounds, result.collisions)

# All layers together
print(run_inventory(InventoryConfig(n_devices=20, max_distance_m=15.0), rng=1).summary())
```

## Testing and test report

```bash
pytest -q                      # whole suite
pytest -v tests/test_r2d.py    # one module, verbose
```

The full report is in [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md): the complete `pytest -v` output, a table
mapping each topic of the reference document to the tests that verify it, and the complete CLI output.

Latest run: **242 passed, 0 failed** (Python 3.12.10, NumPy 1.26.4, pytest 9.2.0, about 14 s).

| Test file | What it verifies | Tests |
|---|---|---:|
| `tests/test_ambient_iot.py` | Original tests: CRC-16, Manchester coding, uncoded OOK BER, backscatter link budget | 8 |
| `tests/test_coding.py` | LTE convolutional code, Viterbi decoding, block repetition | 15 |
| `tests/test_phy.py` | BPSK, coded PDRCH chain, coding and repetition gain | 23 |
| `tests/test_r2d.py` | OFDM-based OOK waveform, timing acquisition, Manchester time tracking | 31 |
| `tests/test_link_budget.py` | Device types, active link, scenarios D1 / D2, topologies 1 / 2 | 29 |
| `tests/test_energy.py` | Harvesting, ON/OFF hysteresis, duty cycle, energy check | 13 |
| `tests/test_mac.py` | Paging, random access, duplicate avoidance, segmentation, retransmission | 28 |
| `tests/test_workflow.py` | End-to-end inventory across all layers | 20 |
| `tests/test_cli.py` | Command-line sections, preserved original output, options | 21 |
| `tests/test_documentation.py` | Author line and docstrings in every Python file | 54 |
| **Total** | | **242** |

## Continuous integration workflow

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push to `main`, on every pull request, and
on manual dispatch.

```mermaid
flowchart LR
    T["Push, pull request<br/>or manual run"] --> J1["test<br/>Python 3.10 to 3.13"] --> J2["build<br/>sdist + wheel"]
```

| Job | Steps |
|---|---|
| `test` | Install the package with its test dependencies, run `pytest -v`, publish the test summary, run `ambient-iot`, run `python -m ambient_iot` in topology 2 / scenario D2 |
| `build` | Build the sdist and wheel, install the wheel in a clean environment and run `ambient-iot` from it |

## Assumptions and limitations

- Free-space propagation by default. Use `extra_loss_db` for shadowing, body or penetration margins, since indoor
  ranges are much shorter.
- Static channel with perfect carrier-leakage (DC) removal at the reader.
- The sensitivity and modulation-loss defaults are representative values, not spec numbers.

### Additional assumptions of the added models

- **Coding.** The convolutional code uses the LTE generator polynomials and is encoded tail-biting as in LTE.
  Rate matching and the exact CRC lengths of the specification are not modelled; a CRC-16 is used throughout.
- **D2R receiver.** The coherent receiver knows the channel phase; the preamble is transmitted but is not used
  for synchronisation or channel estimation.
- **R2D waveform.** The start-indicator and preamble chip patterns and the numerology (256-point FFT,
  144 subcarriers, 4 chips per OFDM symbol) are illustrative. The time-tracking loop follows a residual clock
  offset of about 2 %; a device with a larger initial offset would first calibrate its clock on the preamble.
- **Device and deployment values.** Sensitivities, the reflection-amplifier gain, the UE-reader parameters of
  topology 2 and the 20 dB penetration loss of scenario D2 are representative values. "Few hundred µW" is
  modelled as 100 to 500 µW.
- **Energy.** Harvesting efficiency is constant, and in the workflow a device is assumed to recharge between two
  reader-triggered transmissions.
- **MAC.** A collision is always lost (no capture effect), access occasions are abstract time/frequency
  resources, and there is one reader.
- **Workflow.** The peak chip SNR of the PDRCH is taken from the link budget, and the R2D SNR from the margin of
  the incident power over the device sensitivity.

## Improvements needed

Open items, grouped by area. The first group lists what the reference document itself names as Rel-20 scope or
as challenges beyond it; none of it is modelled yet.

**From the reference document**

- Device-originated autonomous (DO-A) traffic, including its paging and random access design.
- Topology 2 procedures: selection of UE readers, radio resource allocation in the different RRC states,
  handling of A-IoT data during handover and radio link failure, and power control and collision handling
  between the intermediate UE and the gNB.
- Paging by multiple readers for the same transaction ID, multiplexing of information with the paging message,
  and device behaviour when a new service request arrives during an ongoing one.
- Segmentation on the R2D link and the corresponding retransmissions.
- FDM and CDM multiplexing of devices on the D2R link (only TDM-like access occasions are modelled).
- Reader mechanisms that inform about device unavailability and assist proximity determination.
- Coexistence of devices 2b and C with NR/LTE UEs outdoors, and the interference caused by the carrier-wave
  source, which also needs to be under network control.
- Achievable cell-edge data rates for the Rel-20 evaluation assumptions with realistic channels.
- Authentication and security of low-cost devices.
- RF and RRM requirements for the supported device types.

**Physical layer**

- 3GPP path-loss and fading models (indoor factory, urban micro) in place of free space.
- D2R synchronisation and channel estimation from the preamble, carrier and sampling frequency offsets on the
  D2R link, and residual carrier leakage at the reader.
- Clock calibration on the R2D preamble for the full initial SFO of up to 10⁵ ppm.
- Specification-accurate R2D numerology, start indicator, preamble, CRC lengths and rate matching.
- Log-likelihood ratios for the envelope detector in place of the amplitude-difference metric.

**MAC and energy**

- Capture effect and backlog estimation for the size of re-access rounds.
- Non-linear harvester efficiency, time-varying ambient sources, and energy drawn across consecutive
  transmissions without full recharge.

**Repository**

- `pyproject.toml` still names the original author and project URLs; they should be reviewed.
- `pyproject.toml` declares Python 3.9 support, but CI starts at 3.10.
- The `license = {text = "MIT"}` form in `pyproject.toml` triggers a setuptools deprecation warning at build time.
- Linting, type checking and coverage measurement are not part of CI.
- BER/BLER plots: `.gitignore` excludes `*.png`, so figures would need an exception or another format.

## References

- 3GPP TR 38.848, *Study on Ambient IoT in RAN* (Rel-18)
- 3GPP TR 22.840, *Study on Ambient power-enabled IoT*
- EPC Gen2 / ISO 18000-63 (backscatter RFID baseline)

### Additional references

- [`Ambient IoT.pdf`](Ambient%20IoT.pdf), *Ambient IoT in 3GPP RAN Standards: Status and Way Forward* (reference
  document of this repository), and the sources it cites:
  - 3GPP TSG SA, *Study on ambient power-enabled internet of things*
  - 3GPP TSG RAN, *Study on solutions for ambient IoT (internet of things) in NR*
  - 3GPP TSG RAN, *Ambient IoT physical layer*
  - 3GPP TSG RAN, *Ambient IoT Medium Access Control Protocol*
  - 3GPP TSG RAN, *New SID on enhancements for solutions for Ambient IoT in NR outdoor for active devices*
  - 3GPP TSG RAN, *New WID on solutions for Ambient IoT in NR Phase 2*
- 3GPP TS 36.212, *Multiplexing and channel coding* (LTE tail-biting convolutional code)

## License

MIT
