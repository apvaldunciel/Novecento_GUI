"""
ring_buffer.py
==============

Fixed-capacity circular buffer for multichannel signals. Appending is O(n)
in the number of new samples and never re-allocates memory, which keeps the
GUI smooth during long sessions.

Used by
-------
* gui/streaming_tab.py         -> last N seconds of decimated EMG / AUX for display
* gui/force_feedback_tab.py    -> recent force samples for the feedback plot
* processing/evoked_potentials -> continuous history to cut epochs around triggers
"""

from __future__ import annotations

import numpy as np


class RingBuffer:
    """Circular buffer of shape (capacity, n_channels).

    ``total_written`` counts every sample ever appended, so the absolute
    sample index of the most recent sample is ``total_written - 1``.
    """

    def __init__(self, capacity: int, n_channels: int, dtype=np.float32, fill_value=np.nan):
        self.capacity = int(max(1, capacity))
        self.n_channels = int(n_channels)
        self._data = np.full((self.capacity, self.n_channels), fill_value, dtype=dtype)
        self._write_pos = 0
        self.total_written = 0
        self._fill_value = fill_value

    def clear(self) -> None:
        """Remove all samples."""
        self._data[:] = self._fill_value
        self._write_pos = 0
        self.total_written = 0

    @property
    def n_valid(self) -> int:
        """Number of samples currently stored (<= capacity)."""
        return min(self.total_written, self.capacity)

    def append(self, samples: np.ndarray) -> None:
        """Append samples of shape (n, n_channels) (or (n,) for a single channel)."""
        samples = np.asarray(samples)
        if samples.ndim == 1:
            samples = samples[:, None]
        n = samples.shape[0]
        if n == 0:
            return
        if n >= self.capacity:                     # keep only the newest samples
            self._data[:] = samples[-self.capacity:]
            self._write_pos = 0
        else:
            end = self._write_pos + n
            if end <= self.capacity:
                self._data[self._write_pos:end] = samples
            else:
                first = self.capacity - self._write_pos
                self._data[self._write_pos:] = samples[:first]
                self._data[:n - first] = samples[first:]
            self._write_pos = end % self.capacity
        self.total_written += n

    def get_last(self, n: int) -> np.ndarray:
        """Return the newest ``n`` samples in chronological order (copy)."""
        n = int(min(n, self.n_valid))
        if n <= 0:
            return np.empty((0, self.n_channels), dtype=self._data.dtype)
        start = (self._write_pos - n) % self.capacity
        if start + n <= self.capacity:
            return self._data[start:start + n].copy()
        return np.concatenate((self._data[start:], self._data[:(start + n) % self.capacity]))

    def get_range(self, first_absolute_index: int, n: int) -> np.ndarray | None:
        """Return samples [first, first+n) using absolute indices, or None if not available."""
        oldest = self.total_written - self.n_valid
        if first_absolute_index < oldest or first_absolute_index + n > self.total_written:
            return None
        offset_from_end = self.total_written - first_absolute_index
        data = self.get_last(offset_from_end)
        return data[:n]
