"""
data_chunk.py
=============

Containers that travel through the application every ~40 ms.

DataChunk       Physical-unit data of a group of 2 ms blocks, produced by the
                acquisition thread (device/data_conversion.convert_raw_chunk).
ProcessedChunk  A DataChunk plus signals derived on the main thread
                (binary trigger, force normalised to MVC, force target).
                Produced by core/acquisition_controller._on_chunk_received and
                consumed by every GUI tab and by the RecordingBuffer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class DataChunk:
    """Signals of N consecutive samples, already converted to physical units.

    All arrays share the same time base (``sampling_frequency``) and have
    ``n_samples`` rows. Sample ``k`` of this chunk is sample number
    ``first_sample_index + k`` since streaming started.
    """
    sampling_frequency: int
    first_sample_index: int
    n_samples: int
    emg: dict[int, np.ndarray]                    # input index -> (n, n_bio) float32, mV
    aux: np.ndarray                               # (n, 16) float32, user units (Volts * scale)
    trigger_bnc: np.ndarray                       # (n,) uint8, digital TRIGGER BNC level
    quaternions: dict[int, np.ndarray] = field(default_factory=dict)     # (n, 4) float32 (only if requested)
    probe_counters: dict[int, np.ndarray] = field(default_factory=dict)  # (n, 2) float64 (only if requested)
    device_accessory: np.ndarray | None = None    # (n, 4) float64 decimated to fs (only if requested)

    @property
    def duration_s(self) -> float:
        return self.n_samples / float(self.sampling_frequency)


@dataclass
class ProcessedChunk:
    """DataChunk + signals derived by the controller.

    trigger         : (n,) uint8 binary trigger (0/1) from the configured source
    force_raw       : (n,) float, force AUX channel in user units (None if no force channel)
    force_normalized: (n,) float, (force_raw - offset) / MVC * 100  [%MVC]
                      (offset removed only, if MVC is not set yet)
    force_target    : (n,) float, trapezoidal target in %MVC, NaN when no trajectory is running
    """
    chunk: DataChunk
    trigger: np.ndarray
    force_raw: np.ndarray | None = None
    force_normalized: np.ndarray | None = None
    force_target: np.ndarray | None = None

    # Convenience pass-through properties
    @property
    def n_samples(self) -> int:
        return self.chunk.n_samples

    @property
    def first_sample_index(self) -> int:
        return self.chunk.first_sample_index

    @property
    def sampling_frequency(self) -> int:
        return self.chunk.sampling_frequency
