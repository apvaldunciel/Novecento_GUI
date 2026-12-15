"""
downsampling.py
===============

Decimation of the continuous stream for *visualisation only* (the recorded
data always keeps the full sampling frequency).

At 2000 Hz a 64-channel grid produces 128 000 points per second; drawing
5 s of 2-3 grids at full rate would make the GUI sluggish. Displaying at
500 Hz (one sample out of four) is visually equivalent for EMG inspection.

Used by: gui/streaming_tab.py, gui/force_feedback_tab.py
"""

from __future__ import annotations

import numpy as np


class StreamDecimator:
    """Keeps one sample every ``factor`` samples, continuously across chunks.

    The phase is remembered between calls, so the output is exactly the same
    as decimating the whole recording at once (no jitter at chunk borders).
    """

    def __init__(self, factor: int):
        self.factor = max(1, int(factor))
        self._phase = 0          # index (within the next chunk) of the next sample to keep

    def reset(self) -> None:
        self._phase = 0

    def process(self, samples: np.ndarray) -> np.ndarray:
        """Return the decimated samples of a chunk (rows = samples)."""
        n = samples.shape[0]
        if self.factor == 1:
            return samples
        kept = samples[self._phase::self.factor]
        # Number of samples consumed after the last kept sample determines the new phase
        self._phase = (self._phase - n) % self.factor
        return kept


def decimation_factor(sampling_frequency: int, display_frequency: int) -> int:
    """Integer factor so that fs / factor is as close as possible to display_frequency."""
    return max(1, int(round(sampling_frequency / float(display_frequency))))
