# Ambient-IoT

<!--[![CI](https://github.com/sunnyarelli/-ambient-iot/actions/workflows/ci.yml/badge.svg)](https://github.com/sunnyarelli/-ambient-iot/actions/workflows/ci.yml) 
-->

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

## Assumptions and limitations

- Free-space propagation by default. Use `extra_loss_db` for shadowing, body or penetration margins, since indoor
  ranges are much shorter.
- Static channel with perfect carrier-leakage (DC) removal at the reader.
- The sensitivity and modulation-loss defaults are representative values, not spec numbers.

## References

- 3GPP TR 38.848, *Study on Ambient IoT in RAN* (Rel-18)
- 3GPP TR 22.840, *Study on Ambient power-enabled IoT*
- EPC Gen2 / ISO 18000-63 (backscatter RFID baseline)

## License

MIT
