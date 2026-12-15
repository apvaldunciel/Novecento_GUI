"""
novecento_protocol.py
=====================

Pure functions implementing the Novecento+ communication protocol
(Configuration-protocol-Novecento.pdf v2.3 and User Manual 8.9-8.12).
No sockets and no Qt here: these functions only transform bytes <-> numbers,
which makes them easy to test (tests/test_protocol.py).

Main functions and who calls them
---------------------------------
build_command(...)                 -> novecento_device.NovecentoDevice.send_command
build_configuration_string(...)    -> acquisition_controller.start_streaming (via device.start_acquisition)
decode_configuration_string(...)   -> simulated_device (to know what the "PC" asked for)
compute_packet_layout(...)         -> acquisition_controller.start_streaming
parse_blocks(...)                  -> acquisition_worker.AcquisitionWorker.run
pack_blocks(...)                   -> simulated_device (inverse of parse_blocks)
parse_*_answer(...)                -> novecento_device / acquisition_controller

Data layout reminder (Manual Fig. 8.15)
---------------------------------------
One 2 ms block = [IN1 packet][IN2 packet]...[IN10 packet][AUX packet][ACC packet]
(only active inputs are present). Inside each packet samples are interleaved
with the channel index running fastest:
    s0ch0 s0ch1 ... s0chN-1  s1ch0 s1ch1 ...
(confirmed by the Fortran-order reshape used in Read_Novecento.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..config import device_constants as dc
from ..config.acquisition_config import AcquisitionConfig
from .crc8 import compute_crc8


# ===========================================================================
# Commands
# ===========================================================================
def build_command(command_code: int) -> bytes:
    """Build the 2-byte command [COMMAND_BYTE, CRC8].

    Example: build_command(CMD_GET_BATTERY_LEVEL) -> b'\\x03' + crc.
    """
    command_byte = command_code & 0b00111111
    return bytes([command_byte, compute_crc8([command_byte], 1)])


def build_configuration_string(config: AcquisitionConfig, start_acquisition: bool = True) -> bytes:
    """Build the 15-byte configuration string sent to start (or stop) the acquisition.

    Byte layout (protocol pages 4-8):
        0  ACQ_SETT_A : ACQ | 0 | AUXFS1 AUXFS0 | 0 0 | IN10ON IN9ON
        1  ACQ_SETT_B : IN8ON ... IN1ON
        2  AN_OUT_A   : 0 0 | AN_GAIN1 AN_GAIN0 | AN_IN3..AN_IN0
        3  AN_OUT_B   : 0 | AN_CH6..AN_CH0
        4-13 INX_CONF : MODE1 MODE0 | GAIN1 GAIN0 | HPF | HRES | FSAMP1 FSAMP0
        14 CRC8 of bytes 0-13

    Only probes that are enabled AND detected are switched on: switching on
    an empty input would make the packet layout unpredictable.
    The AUX channels use the same sampling frequency as the probes, so that all
    signals saved in the file share a single time base.
    """
    fs_code = dc.SAMPLING_FREQUENCY_CODE[int(config.sampling_frequency)]
    active = [p.is_active for p in config.probes]

    conf = [0] * dc.CONFIGURATION_STRING_LENGTH
    # ACQ_SETT_A
    conf[0] = ((1 << 7) if start_acquisition else 0) | (fs_code << 4) \
        | (int(active[9]) << 1) | int(active[8])
    # ACQ_SETT_B
    conf[1] = sum(int(active[i]) << i for i in range(8))
    # AN_OUT_A / AN_OUT_B
    an_gain = dc.ANALOG_OUT_GAIN_CODE.get(int(config.analog_out.gain), 0)
    an_source = dc.ANALOG_OUT_SOURCE_CODE.get(int(config.analog_out.source_input), 0)
    conf[2] = (an_gain << 4) | an_source
    conf[3] = int(config.analog_out.channel) & 0x7F
    # INX_CONF
    for i, probe in enumerate(config.probes):
        conf[4 + i] = ((probe.detection_mode & 0b11) << 6) | ((probe.gain_code & 0b11) << 4) \
            | (int(probe.high_pass_filter) << 3) | (int(probe.high_resolution) << 2) | fs_code
    conf[14] = compute_crc8(conf, 14)
    return bytes(conf)


@dataclass
class DecodedConfiguration:
    """Result of decode_configuration_string (used by the simulator)."""
    acquisition_on: bool
    sampling_frequency: int
    aux_sampling_frequency: int
    active_inputs: list[bool]
    high_resolution: list[bool]
    gain_code: list[int]
    detection_mode: list[int]
    crc_ok: bool


def decode_configuration_string(conf: bytes) -> DecodedConfiguration:
    """Inverse of build_configuration_string.

    Called by: simulated_device.SimulatedNovecentoDevice.start_acquisition
    """
    conf = list(conf)
    aux_fs = dc.SAMPLING_FREQUENCIES[(conf[0] >> 4) & 0b11]
    active = [bool((conf[1] >> i) & 1) for i in range(8)] + [bool(conf[0] & 1), bool((conf[0] >> 1) & 1)]
    in_conf = conf[4:14]
    return DecodedConfiguration(
        acquisition_on=bool(conf[0] >> 7),
        sampling_frequency=dc.SAMPLING_FREQUENCIES[in_conf[0] & 0b11],
        aux_sampling_frequency=aux_fs,
        active_inputs=active,
        high_resolution=[bool((b >> 2) & 1) for b in in_conf],
        gain_code=[(b >> 4) & 0b11 for b in in_conf],
        detection_mode=[(b >> 6) & 0b11 for b in in_conf],
        crc_ok=compute_crc8(conf, 14) == conf[14],
    )


# ===========================================================================
# Answers to GET commands (20 bytes each)
# ===========================================================================
def answer_has_crc_error(answer: bytes) -> bool:
    """True when the device flagged a CRC error (last byte = 0xFF)."""
    return len(answer) == dc.COMMAND_ANSWER_LENGTH and answer[-1] == dc.ANSWER_CRC_ERROR_FLAG


def parse_probe_configuration_answer(answer: bytes) -> list[int]:
    """Probe type code (0-15) of each input IN1..IN10 (answer to command 000001)."""
    return [int(b) for b in answer[1:1 + dc.N_INPUTS]]


def parse_firmware_answer(answer: bytes) -> str:
    """Firmware string, e.g. 'Novecento+ v1-02' (answer to command 000010)."""
    return bytes(answer[1:]).split(b"\x00")[0].decode("ascii", errors="replace").strip()


def parse_battery_answer(answer: bytes) -> int:
    """Battery level in % (answer to command 000011)."""
    return int(answer[1])


# ===========================================================================
# Packet layout
# ===========================================================================
@dataclass
class SourceLayout:
    """Position and format of one source inside a 2 ms block."""
    name: str                   # 'IN1' ... 'IN10', 'AUX', 'ACC'
    byte_offset: int            # first byte inside the block
    byte_size: int              # number of bytes per block
    n_channels: int             # channels transmitted by this source
    samples_per_block: int      # samples per 2 ms
    dtype: str                  # numpy dtype used to read it ('<i2', '<i4', '<u4')


@dataclass
class PacketLayout:
    """Complete description of a 2 ms block for the current configuration."""
    sampling_frequency: int
    probes: dict[int, SourceLayout] = field(default_factory=dict)   # key: input index 0..9
    aux: SourceLayout | None = None
    accessory: SourceLayout | None = None
    block_size: int = 0                                             # bytes per 2 ms block

    def describe(self) -> str:
        """Human-readable description, logged at the start of streaming."""
        parts = [f"{s.name}: {s.byte_size} B" for s in self.probes.values()]
        parts += [f"AUX: {self.aux.byte_size} B", f"ACC: {self.accessory.byte_size} B"]
        return f"2 ms block = {self.block_size} bytes  (" + ", ".join(parts) + ")"


def compute_packet_layout(config: AcquisitionConfig) -> PacketLayout:
    """Compute the byte layout of a 2 ms block from the configuration.

    Packet size of a probe = (n_bio + 6) channels * bytes_per_sample * Fs/500,
    the formula used in OT's Read_Novecento.py (Size_IN). It reproduces Manual
    Tables 8.2-8.6 (e.g. 64 ch, 2000 Hz, 16 bit -> 70 * 2 * 4 = 560 bytes).
    NOTE: Tables 8.7 (Bio8-BP) and 8.8 (Bio40-IM) of the manual give smaller
    numbers that contradict this formula; if those probes produce garbled data,
    check this function first.
    """
    fs = int(config.sampling_frequency)
    spb = dc.samples_per_block(fs)
    layout = PacketLayout(sampling_frequency=fs)
    offset = 0
    for probe in config.probes:
        if not probe.is_active:
            continue
        bytes_per_sample = 4 if probe.high_resolution else 2
        n_ch = probe.n_total_channels
        size = n_ch * bytes_per_sample * spb
        layout.probes[probe.input_index] = SourceLayout(
            probe.name, offset, size, n_ch, spb, "<i4" if probe.high_resolution else "<i2")
        offset += size
    aux_size = dc.N_AUX_CHANNELS * dc.AUX_BYTES_PER_SAMPLE * spb
    layout.aux = SourceLayout("AUX", offset, aux_size, dc.N_AUX_CHANNELS, spb, "<i2")
    offset += aux_size
    acc_spb = dc.samples_per_block(dc.DEVICE_ACCESSORY_FS)
    acc_size = dc.N_DEVICE_ACCESSORY_CHANNELS * dc.DEVICE_ACCESSORY_BYTES_PER_SAMPLE * acc_spb
    layout.accessory = SourceLayout("ACC", offset, acc_size, dc.N_DEVICE_ACCESSORY_CHANNELS, acc_spb, "<u4")
    offset += acc_size
    layout.block_size = offset
    return layout


# ===========================================================================
# Parsing raw bytes
# ===========================================================================
@dataclass
class RawChunk:
    """Integer data of N consecutive 2 ms blocks, split by source.

    probes    : {input_index: int array (n_samples, n_total_channels)}
    aux       : int16 array (n_samples, 16)
    accessory : uint32 array (n_samples_8kHz, 4)
    """
    n_blocks: int
    probes: dict[int, np.ndarray]
    aux: np.ndarray
    accessory: np.ndarray


def _extract_source(blocks: np.ndarray, source: SourceLayout) -> np.ndarray:
    """Cut the bytes of one source out of every block and reshape to (samples, channels)."""
    n_blocks = blocks.shape[0]
    raw = np.ascontiguousarray(blocks[:, source.byte_offset:source.byte_offset + source.byte_size])
    values = raw.view(source.dtype)                     # (n_blocks, spb * n_channels)
    return values.reshape(n_blocks * source.samples_per_block, source.n_channels)


def parse_blocks(data: bytes | bytearray | memoryview, layout: PacketLayout) -> RawChunk:
    """Split a byte buffer containing an integer number of 2 ms blocks.

    Called by: acquisition_worker.AcquisitionWorker.run (every ~40 ms).
    """
    n_blocks = len(data) // layout.block_size
    blocks = np.frombuffer(data, dtype=np.uint8, count=n_blocks * layout.block_size)
    blocks = blocks.reshape(n_blocks, layout.block_size)
    probes = {idx: _extract_source(blocks, src) for idx, src in layout.probes.items()}
    return RawChunk(
        n_blocks=n_blocks,
        probes=probes,
        aux=_extract_source(blocks, layout.aux),
        accessory=_extract_source(blocks, layout.accessory),
    )


def pack_blocks(chunk: RawChunk, layout: PacketLayout) -> bytes:
    """Inverse of parse_blocks: build the byte stream the device would send.

    Called by: simulated_device (and tests) to generate realistic traffic.
    """
    n_blocks = chunk.n_blocks
    blocks = np.zeros((n_blocks, layout.block_size), dtype=np.uint8)

    def _insert(values: np.ndarray, source: SourceLayout) -> None:
        typed = np.ascontiguousarray(values.astype(source.dtype))
        as_bytes = typed.reshape(n_blocks, -1).view(np.uint8)
        blocks[:, source.byte_offset:source.byte_offset + source.byte_size] = as_bytes

    for idx, src in layout.probes.items():
        _insert(chunk.probes[idx], src)
    _insert(chunk.aux, layout.aux)
    _insert(chunk.accessory, layout.accessory)
    return blocks.tobytes()
