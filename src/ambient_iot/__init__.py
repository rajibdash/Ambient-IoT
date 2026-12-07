#!/usr/bin/env python3

"""Ambient IoT (3GPP Rel-19/20) physical layer, MAC, energy and link-budget toolkit.

Author: Rajib Dash

Modules
-------
``ambient_iot.devices``
    Device types 1, 2a, 2b and C.
``ambient_iot.coding``
    LTE convolutional code and block-level repetition.
``ambient_iot.phy``
    Device-to-reader link (PDRCH): OOK/BPSK, Manchester coding, framing, BER/BLER.
``ambient_iot.r2d``
    Reader-to-device link (PRDCH): OFDM-based OOK, synchronisation, time tracking.
``ambient_iot.link_budget``
    Forward and D2R link budget, deployment scenarios and topologies.
``ambient_iot.energy``
    Energy harvesting and the ON/OFF availability cycle.
``ambient_iot.mac``
    Paging, random access, segmentation and retransmission.
``ambient_iot.workflow``
    End-to-end inventory run across all layers.
``ambient_iot.cli``
    The ``ambient-iot`` command-line demonstration.
"""

__author__ = "Rajib Dash"
__version__ = "0.1.0"
