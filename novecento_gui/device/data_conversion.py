"""
data_conversion.py
==================

Convert the integer arrays produced by ``novecento_protocol.parse_blocks``
into physical units and package them into a ``DataChunk``.

* EMG          : raw * LSB(gain, resolution)        -> millivolts (saved 'Data' is in mV)
* AUX          : raw * AUX_RAW_TO_VOLTS * user scale -> user unit
* Quaternions  : raw / 2^14                         -> unit quaternion (only if requested)
* Probe counters / device accessory channels         -> kept as raw numbers (only if requested)
* TRIGGER BNC  : bit 0 of device accessory channel 2 (8 kHz) -> decimated to Fs,
                 taking the MAX in each group so that short pulses are never lost.

Called by: device/acquisition_worker.AcquisitionWorker (worker thread)
"""

from __future__ import annotations

import numpy as np

from ..config import device_constants as dc
from ..config.acquisition_config import AcquisitionConfig
from ..data.data_chunk import DataChunk
from .novecento_protocol import RawChunk


class RawToPhysicalConverter:
    """Pre-computes all conversion factors once per streaming session.

    Created by: acquisition_controller.start_streaming
    Used by   : acquisition_worker (method convert)
    """

    def __init__(self, config: AcquisitionConfig):
        self.config = config
        self.fs = int(config.sampling_frequency)
        # EMG: one factor per active probe
        self.emg_lsb_mv = {p.input_index: dc.emg_lsb_millivolts(p.gain_code, p.high_resolution)
                           for p in config.active_probes()}
        self.n_bio = {p.input_index: p.n_bio_channels for p in config.active_probes()}
        # AUX: device factor * user scale, one per channel (vector of 16)
        user_scale = np.array([a.scale for a in config.aux_channels], dtype=np.float64)
        self.aux_factor = (np.asarray(dc.AUX_RAW_TO_VOLTS) * user_scale).astype(np.float32)
        # Accessory channels: 8 kHz -> Fs
        self.accessory_decimation = dc.DEVICE_ACCESSORY_FS // self.fs
        self.next_sample_index = 0

    def reset(self) -> None:
        """Restart the sample counter (called when streaming restarts)."""
        self.next_sample_index = 0

    def convert(self, raw: RawChunk) -> DataChunk:
        """Convert one RawChunk into a DataChunk (physical units)."""
        cfg = self.config
        emg, quaternions, counters = {}, {}, {}
        n_samples = raw.aux.shape[0]
        for idx, values in raw.probes.items():
            n_bio = self.n_bio[idx]
            emg[idx] = values[:, :n_bio].astype(np.float32) * np.float32(self.emg_lsb_mv[idx])
            # Quaternions and probe counters are always transmitted; they are only
            # converted/kept if the user asked to save them (otherwise dropped here).
            if cfg.save_quaternions:
                q = values[:, n_bio:n_bio + dc.N_PROBE_IMU_CHANNELS]
                quaternions[idx] = q.astype(np.float32) / dc.QUATERNION_LSB_PER_UNIT
            if cfg.save_probe_counters:
                counters[idx] = values[:, n_bio + dc.N_PROBE_IMU_CHANNELS:].astype(np.float64)

        aux = raw.aux.astype(np.float32) * self.aux_factor

        # Device accessory channels at 8 kHz -> group per EMG sample
        acc = raw.accessory.reshape(n_samples, self.accessory_decimation, dc.N_DEVICE_ACCESSORY_CHANNELS)
        trigger_bits = (acc[:, :, 1] >> dc.ACC2_BIT_TRIGGER_INPUT) & 1
        trigger_bnc = trigger_bits.max(axis=1).astype(np.uint8)
        device_accessory = acc[:, 0, :].astype(np.float64) if cfg.save_device_accessory else None

        chunk = DataChunk(
            sampling_frequency=self.fs,
            first_sample_index=self.next_sample_index,
            n_samples=n_samples,
            emg=emg,
            aux=aux,
            trigger_bnc=trigger_bnc,
            quaternions=quaternions,
            probe_counters=counters,
            device_accessory=device_accessory,
        )
        self.next_sample_index += n_samples
        return chunk
