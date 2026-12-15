"""
crc8.py
=======

Eight-bit CRC appended to every command sent to the Novecento+.

This is a faster, integer-only version of the ``CRC8`` function provided by
OT Bioelettronica in their Python example (``crc8.py``). The algorithm is the
reflected CRC-8 with polynomial 0x8C (Dallas/Maxim): for each bit, the LSB of
the CRC is XOR-ed with the LSB of the data; the CRC is shifted right and, if
the XOR was 1, XOR-ed with 0x8C. ``tests/test_protocol.py`` checks it against
reference values produced by OT's implementation.

Used by: device/novecento_protocol.build_command,
         device/novecento_protocol.build_configuration_string
"""

from __future__ import annotations

_POLYNOMIAL_REFLECTED = 0x8C


def compute_crc8(data: bytes | bytearray | list[int], length: int | None = None) -> int:
    """Return the CRC8 of the first ``length`` bytes of ``data``.

    Parameters
    ----------
    data : bytes-like or list of int (0-255)
    length : number of bytes to include (default: all)
    """
    if length is None:
        length = len(data)
    crc = 0
    for byte in list(data)[:length]:
        extract = int(byte) & 0xFF
        for _ in range(8):
            mix = (crc ^ extract) & 0x01
            crc >>= 1
            if mix:
                crc ^= _POLYNOMIAL_REFLECTED
            extract >>= 1
    return crc
