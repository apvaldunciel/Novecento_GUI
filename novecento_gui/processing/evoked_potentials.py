"""
evoked_potentials.py
====================

Online analysis of stimulus-evoked responses (MEPs, M-waves, H-reflexes).

For every trigger (rising edge of the binary trigger):
  1. a segment of the selected EMG channels is cut from a continuous history
     buffer, from (pre + padding) before to (post + padding) after the trigger;
  2. optional zero-phase notch (50 Hz) and band-pass (10-500 Hz) filtering
     (the padding absorbs the filter edge effects and is then removed);
  3. optional baseline removal (mean of the pre-trigger part);
  4. peak-to-peak amplitude inside a user-defined window;
  5. running average of all responses since the last reset.

Channels can be monopolar (one grid channel / bipolar probe channel) or
*virtual bipolar*: the difference between two channels of the same grid
(channel A - channel B), computed before filtering.

Classes and their callers
-------------------------
EvokedChannelSpec, EvokedSettings -> created by gui/evoked_potentials_tab.py
EvokedPotentialProcessor          -> configured by gui/evoked_potentials_tab.py,
                                     fed by core/acquisition_controller._on_chunk_received,
                                     emits response_ready -> evoked_potentials_tab plots
compute_peak_to_peak              -> EvokedPotentialProcessor (and tests)
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np
from PyQt5 import QtCore

from ..data.data_chunk import ProcessedChunk
from . import filters
from .ring_buffer import RingBuffer
from .trigger_detection import RisingEdgeDetector


# ===========================================================================
@dataclass
class EvokedChannelSpec:
    """One signal displayed in the evoked-potentials tab."""
    input_index: int            # probe (0 = IN1)
    channel_a: int              # 1-based channel inside the probe
    channel_b: int | None = None  # 1-based; if given -> virtual bipolar A - B
    probe_label: str = ""

    @property
    def is_virtual_bipolar(self) -> bool:
        return self.channel_b is not None

    @property
    def label(self) -> str:
        probe = self.probe_label or f"IN{self.input_index + 1}"
        if self.is_virtual_bipolar:
            return f"{probe}  ch{self.channel_a}-ch{self.channel_b}"
        return f"{probe}  ch{self.channel_a}"


@dataclass
class EvokedSettings:
    """User settings of the evoked-potentials analysis (times in ms)."""
    pre_trigger_ms: float = 5.0
    post_trigger_ms: float = 50.0
    p2p_start_ms: float = 10.0
    p2p_end_ms: float = 45.0
    notch_enabled: bool = True
    notch_frequency_hz: float = 50.0
    bandpass_enabled: bool = True
    bandpass_low_hz: float = 10.0
    bandpass_high_hz: float = 500.0
    remove_baseline: bool = True
    refractory_ms: float = 200.0            # ignore triggers closer than this
    filter_padding_ms: float = 200.0        # extra data around the epoch for filtering


def compute_peak_to_peak(epoch: np.ndarray, time_ms: np.ndarray, start_ms: float,
                         end_ms: float) -> tuple[float, int, int]:
    """Peak-to-peak amplitude of a 1-D epoch inside [start_ms, end_ms].

    Returns (p2p, index_of_min, index_of_max); NaN and -1 if the window is empty.
    Simpler and more robust than the findpeaks approach of fcn_compute_M_H_p2p.m
    (max - min inside the window).
    """
    mask = (time_ms >= start_ms) & (time_ms <= end_ms)
    if not np.any(mask):
        return float("nan"), -1, -1
    indices = np.flatnonzero(mask)
    segment = epoch[indices]
    i_min, i_max = int(np.argmin(segment)), int(np.argmax(segment))
    return float(segment[i_max] - segment[i_min]), int(indices[i_min]), int(indices[i_max])


@dataclass
class EvokedResponse:
    """Everything the GUI needs to plot one new stimulus (emitted by response_ready)."""
    stimulus_number: int              # 1, 2, 3 ... since last reset
    trigger_sample_index: int         # absolute sample index of the trigger
    time_ms: np.ndarray               # (n_samples,)
    epochs: np.ndarray                # (n_samples, n_channels) current response, mV
    average: np.ndarray               # (n_samples, n_channels) running average, mV
    p2p: np.ndarray                   # (n_channels,) p2p of current response
    p2p_average: np.ndarray           # (n_channels,) p2p of the average
    p2p_min_max_index: list           # [(i_min, i_max)] per channel for markers
    history: list                     # list of previous epochs (n_samples, n_channels)
    p2p_history: np.ndarray           # (n_stimuli, n_channels)


# ===========================================================================
class EvokedPotentialProcessor(QtCore.QObject):
    """Detect triggers, cut epochs, filter, measure, average."""

    response_ready = QtCore.pyqtSignal(object)   # EvokedResponse
    averages_reset = QtCore.pyqtSignal()

    HISTORY_SECONDS = 3.0
    MAX_OVERLAY = 10                              # previous responses kept for overlay

    def __init__(self, parent=None):
        super().__init__(parent)
        self.enabled = False
        self.fs = 2000
        self.specs: list[EvokedChannelSpec] = []
        self.settings = EvokedSettings()
        self._buffer: RingBuffer | None = None
        self._detector = RisingEdgeDetector()
        self._pending_triggers: list[int] = []
        self._stream_offset: int | None = None
        self._expected_next_index: int | None = None
        self._sos = None
        self.reset_averages()

    # -- configuration (called by gui/evoked_potentials_tab.py) --------------
    def configure(self, specs: list[EvokedChannelSpec], settings: EvokedSettings, fs: int) -> None:
        """Set channels / windows / filters. Resets the averages."""
        self.specs = list(specs)
        self.settings = settings
        self.fs = int(fs)
        self._buffer = RingBuffer(int(self.HISTORY_SECONDS * self.fs), max(1, len(self.specs)))
        self._detector = RisingEdgeDetector(int(settings.refractory_ms * self.fs / 1000))
        self._pending_triggers = []          # trigger positions in buffer numbering
        self._stream_offset = None           # absolute index of buffer sample 0
        self._expected_next_index = None
        notch = filters.design_notch(self.fs, settings.notch_frequency_hz) if settings.notch_enabled else None
        band = filters.design_bandpass(self.fs, settings.bandpass_low_hz, settings.bandpass_high_hz) \
            if settings.bandpass_enabled else None
        self._sos = filters.combine_sos(notch, band)
        self.reset_averages()

    def reset_averages(self) -> None:
        """Clear averages, stimulus counter and overlay history ('Reset' button)."""
        self.stimulus_count = 0
        self._sum = None
        self._history = deque(maxlen=self.MAX_OVERLAY)
        self._p2p_history: list[np.ndarray] = []
        self.averages_reset.emit()

    # -- helpers ---------------------------------------------------------------
    def _time_axis_ms(self) -> np.ndarray:
        s = self.settings
        n_pre = int(round(s.pre_trigger_ms * self.fs / 1000))
        n_post = int(round(s.post_trigger_ms * self.fs / 1000))
        return (np.arange(-n_pre, n_post + 1)) * 1000.0 / self.fs

    def _selected_signals(self, chunk: ProcessedChunk) -> np.ndarray | None:
        """Build (n, n_specs) matrix of the selected (monopolar or virtual bipolar) signals."""
        columns = []
        for spec in self.specs:
            emg = chunk.chunk.emg.get(spec.input_index)
            if emg is None or spec.channel_a > emg.shape[1] or (
                    spec.channel_b is not None and spec.channel_b > emg.shape[1]):
                columns.append(np.full(chunk.n_samples, np.nan, dtype=np.float32))
                continue
            sig = emg[:, spec.channel_a - 1]
            if spec.channel_b is not None:
                sig = sig - emg[:, spec.channel_b - 1]
            columns.append(sig)
        return np.column_stack(columns) if columns else None

    # -- main entry point ----------------------------------------------------
    def process(self, chunk: ProcessedChunk) -> None:
        """Called for every chunk by core/acquisition_controller._on_chunk_received."""
        if not self.enabled or not self.specs or self._buffer is None:
            return
        # The history buffer has its own sample numbering (0 = first sample stored
        # after configure()). Keep the offset to the absolute stream index, and
        # start again if the stream restarted (sample counter not continuous).
        if self._stream_offset is None or chunk.first_sample_index != self._expected_next_index:
            self._buffer.clear()
            self._detector.reset()
            self._pending_triggers = []
            self._stream_offset = chunk.first_sample_index
        self._expected_next_index = chunk.first_sample_index + chunk.n_samples
        signals = self._selected_signals(chunk)
        self._buffer.append(signals)
        local_first = chunk.first_sample_index - self._stream_offset
        self._pending_triggers += self._detector.detect(chunk.trigger, local_first)
        self._process_pending_triggers()

    def _process_pending_triggers(self) -> None:
        """Analyse every trigger whose post-trigger window is already in the buffer."""
        s = self.settings
        n_pre = int(round(s.pre_trigger_ms * self.fs / 1000))
        n_post = int(round(s.post_trigger_ms * self.fs / 1000))
        n_pad = int(round(s.filter_padding_ms * self.fs / 1000))
        oldest_available = self._buffer.total_written - self._buffer.n_valid
        remaining = []
        for trig in self._pending_triggers:
            if trig + n_post + n_pad >= self._buffer.total_written:
                remaining.append(trig)            # post-trigger data not received yet
                continue
            # Segment = [padding | pre | trigger | post | padding]; the padding before
            # is shortened if the trigger happened right after streaming started.
            first = max(trig - n_pre - n_pad, oldest_available)
            last = trig + n_post + n_pad          # inclusive
            if trig - n_pre < first:
                continue                          # not enough pre-trigger data, skip
            segment = self._buffer.get_range(first, last - first + 1)
            if segment is None:
                continue
            pad_before = trig - n_pre - first
            segment = np.nan_to_num(segment.astype(np.float64))
            filtered = filters.zero_phase_filter(segment, self._sos)
            epoch = filtered[pad_before:pad_before + n_pre + n_post + 1]
            self._add_response(trig, epoch)
        self._pending_triggers = remaining

    def _add_response(self, trigger_index: int, epoch: np.ndarray) -> None:
        """Baseline, p2p, running average, then emit response_ready."""
        s = self.settings
        time_ms = self._time_axis_ms()[:epoch.shape[0]]
        if s.remove_baseline:
            pre = time_ms < 0
            if np.any(pre):
                epoch = epoch - epoch[pre].mean(axis=0, keepdims=True)
        self.stimulus_count += 1
        self._sum = epoch.copy() if self._sum is None or self._sum.shape != epoch.shape else self._sum + epoch
        average = self._sum / self.stimulus_count

        p2p, p2p_avg, markers = [], [], []
        for ch in range(epoch.shape[1]):
            value, i_min, i_max = compute_peak_to_peak(epoch[:, ch], time_ms, s.p2p_start_ms, s.p2p_end_ms)
            p2p.append(value)
            markers.append((i_min, i_max))
            p2p_avg.append(compute_peak_to_peak(average[:, ch], time_ms, s.p2p_start_ms, s.p2p_end_ms)[0])
        p2p = np.asarray(p2p)
        self._p2p_history.append(p2p)

        response = EvokedResponse(
            stimulus_number=self.stimulus_count,
            trigger_sample_index=trigger_index + (self._stream_offset or 0),   # absolute index
            time_ms=time_ms,
            epochs=epoch,
            average=average,
            p2p=p2p,
            p2p_average=np.asarray(p2p_avg),
            p2p_min_max_index=markers,
            history=list(self._history),
            p2p_history=np.vstack(self._p2p_history),
        )
        self._history.append(epoch)
        self.response_ready.emit(response)
