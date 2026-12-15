"""
trigger_detection.py
====================

1) ``compute_binary_trigger``: converts the configured trigger source
   (digital TRIGGER BNC or an analog AUX channel + threshold) into a 0/1
   vector. This vector is saved as ``Trigger`` in the output file.
   Called by: core/acquisition_controller._on_chunk_received

2) ``RisingEdgeDetector``: finds the samples where the binary trigger goes
   0 -> 1, across chunk borders, ignoring new edges during a refractory
   period (e.g. stimulator bursts). Equivalent to the Matlab functions
   fcn_quattrocento_online_trigger_detection.m / *_slope_detection_v01.m.
   Called by: processing/evoked_potentials.EvokedPotentialProcessor
"""

from __future__ import annotations

import numpy as np

from ..config.acquisition_config import (TRIGGER_SOURCE_AUX, TRIGGER_SOURCE_BNC,
                                         TriggerConfig)
from ..data.data_chunk import DataChunk


def compute_binary_trigger(chunk: DataChunk, trigger: TriggerConfig) -> np.ndarray:
    """Return the binary trigger (uint8, 0/1) of a chunk for the configured source."""
    if trigger.source == TRIGGER_SOURCE_BNC:
        return chunk.trigger_bnc.astype(np.uint8)
    if trigger.source == TRIGGER_SOURCE_AUX:
        analog = chunk.aux[:, trigger.aux_index]
        above = analog > trigger.threshold if trigger.rising_edge else analog < trigger.threshold
        return above.astype(np.uint8)
    return np.zeros(chunk.n_samples, dtype=np.uint8)


class RisingEdgeDetector:
    """Detects 0 -> 1 transitions in a streamed binary signal."""

    def __init__(self, refractory_samples: int = 0):
        self.refractory_samples = int(refractory_samples)
        self._previous_value = 0
        self._last_trigger_index = -10 ** 12

    def reset(self) -> None:
        self._previous_value = 0
        self._last_trigger_index = -10 ** 12

    def detect(self, binary: np.ndarray, first_sample_index: int) -> list[int]:
        """Return the ABSOLUTE sample indices of the rising edges in this chunk."""
        if binary.size == 0:
            return []
        values = np.concatenate(([self._previous_value], binary.astype(np.int8)))
        edges = np.flatnonzero(np.diff(values) > 0) + first_sample_index
        self._previous_value = int(binary[-1])
        accepted = []
        for index in edges:
            if index - self._last_trigger_index >= self.refractory_samples:
                accepted.append(int(index))
                self._last_trigger_index = int(index)
        return accepted
