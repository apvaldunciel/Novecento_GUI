"""
Tests of the protocol layer (no GUI needed).

Run from the project root:
    python -m pytest tests          (or)    python tests/test_protocol.py
"""

import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from novecento_gui.config import device_constants as dc                  # noqa: E402
from novecento_gui.config.acquisition_config import AcquisitionConfig    # noqa: E402
from novecento_gui.device import novecento_protocol as protocol          # noqa: E402
from novecento_gui.device.crc8 import compute_crc8                       # noqa: E402
from novecento_gui.device.data_conversion import RawToPhysicalConverter  # noqa: E402
from novecento_gui.device.simulated_device import SimulatedNovecentoDevice  # noqa: E402


# Reference CRC8 values computed with OT Bioelettronica's own CRC8 function
# (crc8.py from their Python example, not redistributed in this repository).
CRC8_REFERENCE = [
    ([0], 0), ([1], 94), ([2], 188), ([3], 226), ([255], 53),
    ([128, 16, 7, 34, 1, 9, 9, 9, 9, 9, 9, 9, 9, 9], 240),
    ([22, 198], 81), ([167, 112, 110, 219, 22], 160),
    ([178, 51, 24, 134, 249, 188, 194, 183, 201], 176),
    ([131, 32, 214, 115, 128, 94, 46, 237, 200, 164, 103, 210, 139, 113], 145),
]


def test_crc8_matches_manufacturer_reference():
    for data, expected in CRC8_REFERENCE:
        assert compute_crc8(data) == expected, data


def test_configuration_string_matches_example_script():
    """Same settings as Read_Novecento.py: IN1-3 active, 2 kHz, HPF on, AUX 500 Hz."""
    cfg = AcquisitionConfig(sampling_frequency=2000)
    for i in range(3):
        cfg.probes[i].enabled = True
        cfg.probes[i].probe_type_code = 5
    cfg.analog_out.source_input, cfg.analog_out.channel, cfg.analog_out.gain = 2, 1, 4
    conf = protocol.build_configuration_string(cfg)
    assert conf[1] == 0b00000111
    assert conf[2] == 0b00100000 + 2 and conf[3] == 1
    assert conf[4] == 8 + 1                      # HPF=1, Fs code 1
    assert conf[14] == compute_crc8(list(conf[:14]), 14)
    decoded = protocol.decode_configuration_string(conf)
    assert decoded.crc_ok and decoded.sampling_frequency == 2000
    assert decoded.active_inputs[:4] == [True, True, True, False]


def test_packet_sizes_match_manual_tables():
    cfg = AcquisitionConfig(sampling_frequency=2000)
    cfg.probes[0].enabled, cfg.probes[0].probe_type_code = True, 5     # 64 ch -> 560 B (Table 8.5)
    cfg.probes[1].enabled, cfg.probes[1].probe_type_code = True, 6     # 96 ch -> 816 B (Table 8.4)
    # 8 bipolar: Table 8.7 says 56 B, but that contradicts the formula of Read_Novecento.py
    # (Size_IN = (HRES+1) * Fs/500 * NumChan words) that matches Tables 8.4/8.5/8.6:
    # (8+6) ch * 2 B * 4 samples = 112 B. We follow the example-code formula.
    cfg.probes[2].enabled, cfg.probes[2].probe_type_code = True, 1
    layout = protocol.compute_packet_layout(cfg)
    assert [s.byte_size for s in layout.probes.values()] == [560, 816, 112]
    assert layout.aux.byte_size == 128 and layout.accessory.byte_size == 256   # Tables 8.2, 8.3


def test_simulator_round_trip():
    cfg = AcquisitionConfig(sampling_frequency=2000)
    sim = SimulatedNovecentoDevice()
    sim.connect()
    for probe, code in zip(cfg.probes, sim.get_probe_types()):
        probe.probe_type_code = code
        probe.enabled = code > 0
    sim.start_acquisition(protocol.build_configuration_string(cfg))
    layout = protocol.compute_packet_layout(cfg)
    assert layout.block_size == sim.layout.block_size
    time.sleep(0.3)
    data = sim.read(1 << 20)
    assert len(data) % layout.block_size == 0 and len(data) > 0
    chunk = RawToPhysicalConverter(cfg).convert(protocol.parse_blocks(data, layout))
    assert set(chunk.emg) == {0, 1, 2}
    assert chunk.emg[0].shape[1] == 64 and chunk.emg[2].shape[1] == 8
    assert chunk.aux.shape == (chunk.n_samples, dc.N_AUX_CHANNELS)
    # Force on AUX1 is between 0.2 and 3.5 V, trigger on AUX4 is 0 or 4.8 V
    assert 0.2 < float(np.median(chunk.aux[:, 0])) < 3.5
    assert chunk.trigger_bnc[0] == 1        # first samples are inside the first trigger pulse


if __name__ == "__main__":
    for name, func in list(globals().items()):
        if name.startswith("test_"):
            func()
            print("PASSED", name)
