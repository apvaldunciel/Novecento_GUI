"""
recording_buffer.py
===================

Accumulates the ProcessedChunk objects received while "Recording" is active
and, when the recording stops, concatenates them into a ``RecordedData``
object ready to be saved.

Memory: chunks are kept as lists of float32 arrays and concatenated only once
at the end (fast, no re-allocation). 4 x 64 channels at 2 kHz ~ 2 MB/s.

Fixed-duration recordings: ``append`` trims the last chunk so that exactly
``duration_s * fs`` samples are kept and returns True to tell the controller
that the recording is complete (sample-accurate, independent of PC timing).

Created by : core/acquisition_controller.start_recording
Fed by     : core/acquisition_controller._on_chunk_received
Read by    : data/data_saver.build_output_structure
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field

import numpy as np

from ..config.acquisition_config import (AcquisitionConfig, AuxChannelConfig,
                                         ProbeConfig, TRIGGER_SOURCE_AUX,
                                         TRIGGER_SOURCE_NONE)
from .data_chunk import ProcessedChunk


@dataclass
class RecordedData:
    """Complete recording, all arrays with N rows (samples)."""
    sampling_frequency: int
    start_datetime: _dt.datetime
    probes: list[ProbeConfig]                     # recorded probes, column order of emg
    emg: np.ndarray                               # (N, total_channels) float32, mV
    aux_configs: list[AuxChannelConfig]           # enabled AUX channels
    aux: np.ndarray                               # (N, n_enabled_aux), user units
    trigger: np.ndarray | None                    # (N,) uint8 or None if no trigger source
    trigger_analog: np.ndarray | None             # (N,) analog AUX used as trigger (if any)
    force_raw: np.ndarray | None                  # (N,) raw force (user unit) or None
    force_normalized: np.ndarray | None           # (N,) %MVC (or offset removed)
    force_target: np.ndarray | None               # (N,) %MVC, NaN outside trajectory
    quaternions: dict[int, np.ndarray] = field(default_factory=dict)
    probe_counters: dict[int, np.ndarray] = field(default_factory=dict)
    device_accessory: np.ndarray | None = None

    @property
    def n_samples(self) -> int:
        return int(self.emg.shape[0]) if self.emg.size else (int(self.aux.shape[0]) if self.aux.size else 0)

    @property
    def duration_s(self) -> float:
        return self.n_samples / float(self.sampling_frequency)


class RecordingBuffer:
    """Collects chunks during one recording."""

    def __init__(self, config: AcquisitionConfig, duration_s: float | None = None):
        self.config = config
        self.fs = int(config.sampling_frequency)
        self.max_samples = int(round(duration_s * self.fs)) if duration_s else None
        self.probes = config.active_probes()
        self.aux_configs = config.enabled_aux_channels()
        self._aux_columns = [a.index for a in self.aux_configs]
        self.start_datetime = _dt.datetime.now()
        self.n_samples = 0
        self._emg: list[np.ndarray] = []
        self._aux: list[np.ndarray] = []
        self._trigger: list[np.ndarray] = []
        self._trigger_analog: list[np.ndarray] = []
        self._force_raw: list[np.ndarray] = []
        self._force_norm: list[np.ndarray] = []
        self._force_target: list[np.ndarray] = []
        self._quaternions: dict[int, list] = {p.input_index: [] for p in self.probes}
        self._counters: dict[int, list] = {p.input_index: [] for p in self.probes}
        self._device_acc: list[np.ndarray] = []

    @property
    def duration_s(self) -> float:
        return self.n_samples / float(self.fs)

    @property
    def target_duration_s(self) -> float | None:
        return None if self.max_samples is None else self.max_samples / float(self.fs)

    def append(self, processed: ProcessedChunk) -> bool:
        """Store one chunk. Returns True when the fixed duration has been reached."""
        n = processed.n_samples
        if self.max_samples is not None:
            n = min(n, self.max_samples - self.n_samples)
        if n <= 0:
            return True
        chunk = processed.chunk
        if self.probes:
            self._emg.append(np.hstack([chunk.emg[p.input_index][:n] for p in self.probes]))
        self._aux.append(chunk.aux[:n, self._aux_columns])
        self._trigger.append(processed.trigger[:n])
        if self.config.trigger.source == TRIGGER_SOURCE_AUX:
            self._trigger_analog.append(chunk.aux[:n, self.config.trigger.aux_index])
        if processed.force_raw is not None:
            self._force_raw.append(processed.force_raw[:n])
            self._force_norm.append(processed.force_normalized[:n])
            self._force_target.append(processed.force_target[:n])
        for idx, q in chunk.quaternions.items():
            if idx in self._quaternions:
                self._quaternions[idx].append(q[:n])
        for idx, c in chunk.probe_counters.items():
            if idx in self._counters:
                self._counters[idx].append(c[:n])
        if chunk.device_accessory is not None:
            self._device_acc.append(chunk.device_accessory[:n])
        self.n_samples += n
        return self.max_samples is not None and self.n_samples >= self.max_samples

    @staticmethod
    def _cat(parts: list[np.ndarray]) -> np.ndarray | None:
        return np.concatenate(parts) if parts else None

    def finalize(self) -> RecordedData:
        """Concatenate everything into a RecordedData object."""
        total_ch = sum(p.n_bio_channels for p in self.probes)
        emg = self._cat(self._emg)
        if emg is None:
            emg = np.zeros((self.n_samples, total_ch), dtype=np.float32)
        aux = self._cat(self._aux)
        if aux is None:
            aux = np.zeros((self.n_samples, len(self.aux_configs)), dtype=np.float32)
        has_trigger = self.config.trigger.source != TRIGGER_SOURCE_NONE
        return RecordedData(
            sampling_frequency=self.fs,
            start_datetime=self.start_datetime,
            probes=self.probes,
            emg=emg,
            aux_configs=self.aux_configs,
            aux=aux,
            trigger=self._cat(self._trigger) if has_trigger else None,
            trigger_analog=self._cat(self._trigger_analog),
            force_raw=self._cat(self._force_raw),
            force_normalized=self._cat(self._force_norm),
            force_target=self._cat(self._force_target),
            quaternions={k: np.concatenate(v) for k, v in self._quaternions.items() if v},
            probe_counters={k: np.concatenate(v) for k, v in self._counters.items() if v},
            device_accessory=self._cat(self._device_acc),
        )
