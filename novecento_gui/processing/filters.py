"""
filters.py
==========

Digital filters used for online processing.

* design_notch / design_bandpass / design_lowpass -> second-order sections (SOS)
* zero_phase_filter   -> offline, zero-phase (forward-backward) filtering of a
                         segment. Used for evoked potentials, where the shape and
                         latency of the response must not be distorted.
* CausalFilter        -> stateful streaming filter: filtering consecutive chunks
                         gives the same result as filtering the full signal.
                         Used for the display filter and the force low-pass.

Called by: processing/evoked_potentials.py, processing/force_processing.py,
           gui/streaming_tab.py
"""

from __future__ import annotations

import numpy as np
from scipy import signal as sps


def design_notch(sampling_frequency: float, notch_frequency: float = 50.0,
                 quality_factor: float = 30.0) -> np.ndarray:
    """IIR notch (power-line interference) as SOS."""
    b, a = sps.iirnotch(notch_frequency, quality_factor, fs=sampling_frequency)
    return sps.tf2sos(b, a)


def design_bandpass(sampling_frequency: float, low_hz: float = 10.0, high_hz: float = 500.0,
                    order: int = 4) -> np.ndarray:
    """Butterworth band-pass as SOS. ``high_hz`` is clipped below Nyquist.

    With Fs = 2000 Hz the default 10-500 Hz band is the classical sEMG band.
    """
    nyquist = sampling_frequency / 2.0
    high_hz = min(high_hz, 0.95 * nyquist)
    low_hz = max(0.1, min(low_hz, 0.9 * high_hz))
    return sps.butter(order, [low_hz, high_hz], btype="bandpass", fs=sampling_frequency, output="sos")


def design_lowpass(sampling_frequency: float, cutoff_hz: float, order: int = 2) -> np.ndarray:
    """Butterworth low-pass as SOS (e.g. 10 Hz to smooth force feedback)."""
    cutoff_hz = min(cutoff_hz, 0.45 * sampling_frequency)
    return sps.butter(order, cutoff_hz, btype="lowpass", fs=sampling_frequency, output="sos")


def combine_sos(*sos_list: np.ndarray | None) -> np.ndarray | None:
    """Cascade several SOS filters (ignores None)."""
    valid = [s for s in sos_list if s is not None]
    return np.vstack(valid) if valid else None


def zero_phase_filter(data: np.ndarray, sos: np.ndarray | None) -> np.ndarray:
    """Forward-backward filtering along axis 0 (samples). Returns data unchanged if sos is None."""
    if sos is None or data.shape[0] < 4:
        return data
    padlen = min(3 * (2 * sos.shape[0] + 1), data.shape[0] - 1)
    return sps.sosfiltfilt(sos, data, axis=0, padlen=padlen)


class CausalFilter:
    """Stateful SOS filter for streaming data of shape (n_samples, n_channels)."""

    def __init__(self, sos: np.ndarray, n_channels: int):
        self.sos = sos
        self.n_channels = n_channels
        self._state = None

    def reset(self) -> None:
        self._state = None

    def process(self, samples: np.ndarray) -> np.ndarray:
        """Filter one chunk, keeping the internal state for the next one."""
        if samples.shape[0] == 0:
            return samples
        if self._state is None:
            # Initialise to the steady state of the first sample (avoids a big transient)
            zi = sps.sosfilt_zi(self.sos)                          # (n_sections, 2)
            self._state = zi[:, :, None] * samples[0][None, None, :]
        out, self._state = sps.sosfilt(self.sos, samples, axis=0, zi=self._state)
        return out
