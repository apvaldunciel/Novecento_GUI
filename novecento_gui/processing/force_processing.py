"""
force_processing.py
===================

Everything related to the force signal used for visual feedback:

* Offset removal      : offset measured as the mean during a rest period, or typed in.
* MVC normalisation   : force_norm[%MVC] = 100 * (force - offset) / MVC
* MVC measurement     : "Record MVC" -> during N seconds (default 5 s) the maximum of
                        the offset-removed force (smoothed with a 50 ms moving
                        average to reject spikes) is stored as MVC.
* Trapezoidal target  : rest -> ramp up -> plateau -> ramp down -> rest (repeatable).

The time base is the *sample counter* of the stream, not the PC clock, so the
target saved in the file is exactly aligned with the recorded force.

Classes / functions and their callers
-------------------------------------
TrapezoidParameters, build_trapezoid_breakpoints  -> gui/force_feedback_tab.py (preview)
ForceProcessor                                     -> core/acquisition_controller.py
                                                      (process() for every chunk)
                                                      gui/force_feedback_tab.py (buttons)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from PyQt5 import QtCore


# ===========================================================================
# Trapezoidal trajectory
# ===========================================================================
@dataclass
class TrapezoidParameters:
    """Parameters of the trapezoidal force target (times in seconds, level in %MVC)."""
    target_level: float = 20.0      # plateau level, %MVC
    rest_start_s: float = 5.0       # rest before the ramp
    ramp_up_s: float = 5.0          # time to go from 0 to target
    plateau_s: float = 10.0         # time at target
    ramp_down_s: float = 5.0        # time to go back to 0
    rest_end_s: float = 5.0         # rest at the end
    repetitions: int = 1            # number of consecutive trapezoids

    @property
    def single_duration_s(self) -> float:
        return self.rest_start_s + self.ramp_up_s + self.plateau_s + self.ramp_down_s + self.rest_end_s

    @property
    def total_duration_s(self) -> float:
        return self.single_duration_s * max(1, int(self.repetitions))

    def to_dict(self) -> dict:
        return asdict(self)


def build_trapezoid_breakpoints(params: TrapezoidParameters) -> tuple[np.ndarray, np.ndarray]:
    """Return (time, level) breakpoints of the full trajectory.

    The trajectory between breakpoints is linear, so it can be evaluated at any
    time with np.interp (see trajectory_values). Equivalent to Matlab
    fcn_get_force_profile_v01.m but without rounding problems.
    """
    times, levels = [0.0], [0.0]
    t = 0.0
    for _ in range(max(1, int(params.repetitions))):
        for duration, level in ((params.rest_start_s, 0.0),
                                (params.ramp_up_s, params.target_level),
                                (params.plateau_s, params.target_level),
                                (params.ramp_down_s, 0.0),
                                (params.rest_end_s, 0.0)):
            t += max(0.0, duration)
            times.append(t)
            levels.append(level)
    return np.asarray(times), np.asarray(levels)


def trajectory_values(params: TrapezoidParameters, time_s: np.ndarray) -> np.ndarray:
    """Target level (%MVC) at the given times (s from trajectory start). NaN outside."""
    bp_t, bp_y = build_trapezoid_breakpoints(params)
    values = np.interp(time_s, bp_t, bp_y)
    values[(time_s < 0) | (time_s > bp_t[-1])] = np.nan
    return values


# ===========================================================================
# Force processor
# ===========================================================================
class ForceProcessor(QtCore.QObject):
    """Online force processing. Lives in the main thread.

    Signals
    -------
    offset_measured(float)   -> force_feedback_tab updates the offset box
    mvc_measured(float)      -> force_feedback_tab updates the MVC box
    measurement_progress(str, float)  -> ('offset'|'mvc', remaining seconds) for the countdown
    trajectory_started(float) / trajectory_finished()  -> tab + feedback window
    """

    offset_measured = QtCore.pyqtSignal(float)
    mvc_measured = QtCore.pyqtSignal(float)
    measurement_progress = QtCore.pyqtSignal(str, float)
    trajectory_started = QtCore.pyqtSignal(float)
    trajectory_finished = QtCore.pyqtSignal()

    SMOOTHING_WINDOW_S = 0.05     # moving average used for the MVC peak

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sampling_frequency = 2000
        self.offset = 0.0
        self.mvc = 0.0                       # in the force unit, offset removed; 0 = not set
        self.invert_polarity = False
        # measurement state
        self._measuring = None               # None | 'offset' | 'mvc'
        self._measure_samples_needed = 0
        self._measure_buffer: list[np.ndarray] = []
        # trajectory state
        self.trajectory: TrapezoidParameters | None = None
        self.last_trajectory: TrapezoidParameters | None = None
        self._trajectory_pending = False
        self._trajectory_start_index = 0
        self.trajectory_was_used = False     # True if a trajectory ran during the session

    # -- configuration -------------------------------------------------------
    def set_sampling_frequency(self, fs: int) -> None:
        self.sampling_frequency = int(fs)

    @property
    def is_normalized(self) -> bool:
        """True once a valid MVC is available (output in %MVC)."""
        return self.mvc > 0

    @property
    def output_unit(self) -> str:
        return "%MVC" if self.is_normalized else "offset removed"

    # -- measurements --------------------------------------------------------
    def start_offset_measurement(self, duration_s: float = 1.0) -> None:
        """Average the raw force for ``duration_s`` -> new offset (subject at rest)."""
        self._start_measurement("offset", duration_s)

    def start_mvc_measurement(self, duration_s: float = 5.0) -> None:
        """Track the maximum offset-removed force for ``duration_s`` -> new MVC."""
        self._start_measurement("mvc", duration_s)

    def _start_measurement(self, kind: str, duration_s: float) -> None:
        self._measuring = kind
        self._measure_samples_needed = int(round(duration_s * self.sampling_frequency))
        self._measure_buffer = []

    def cancel_measurement(self) -> None:
        self._measuring = None
        self._measure_buffer = []

    @property
    def measuring(self) -> str | None:
        return self._measuring

    def _update_measurement(self, raw: np.ndarray) -> None:
        """Feed samples to the running measurement; finish it when enough samples."""
        self._measure_buffer.append(raw.copy())
        collected = sum(b.size for b in self._measure_buffer)
        remaining = max(0, self._measure_samples_needed - collected) / self.sampling_frequency
        self.measurement_progress.emit(self._measuring, remaining)
        if collected < self._measure_samples_needed:
            return
        values = np.concatenate(self._measure_buffer)[:self._measure_samples_needed]
        kind = self._measuring
        self._measuring = None
        self._measure_buffer = []
        if kind == "offset":
            self.offset = float(np.mean(values))
            self.offset_measured.emit(self.offset)
        else:
            corrected = self._signed(values) - self._signed_offset()
            window = max(1, int(self.SMOOTHING_WINDOW_S * self.sampling_frequency))
            smoothed = np.convolve(corrected, np.ones(window) / window, mode="valid") \
                if corrected.size >= window else corrected
            self.mvc = float(np.max(smoothed))
            self.mvc_measured.emit(self.mvc)

    # -- trajectory ----------------------------------------------------------
    def start_trajectory(self, params: TrapezoidParameters) -> None:
        """Arm the trajectory; it starts with the next received sample.

        Called by: force_feedback_tab (Start trajectory button), possibly together
        with AcquisitionController.start_recording so both begin on the same sample.
        """
        self.trajectory = params
        self.last_trajectory = params        # kept after it finishes (saved in the file)
        self._trajectory_pending = True
        self.trajectory_was_used = True

    def stop_trajectory(self) -> None:
        if self.trajectory is not None:
            self.trajectory = None
            self._trajectory_pending = False
            self.trajectory_finished.emit()

    @property
    def trajectory_running(self) -> bool:
        return self.trajectory is not None

    @property
    def trajectory_start_index(self) -> int:
        return self._trajectory_start_index

    def _target_for_chunk(self, first_index: int, n: int) -> np.ndarray:
        """Target (%MVC) for each sample of the chunk (NaN when no trajectory)."""
        if self.trajectory is None:
            return np.full(n, np.nan)
        if self._trajectory_pending:
            self._trajectory_pending = False
            self._trajectory_start_index = first_index
            self.trajectory_started.emit(self.trajectory.total_duration_s)
        t = (first_index + np.arange(n) - self._trajectory_start_index) / self.sampling_frequency
        target = trajectory_values(self.trajectory, t)
        if t[-1] >= self.trajectory.total_duration_s:
            self.trajectory = None
            self.trajectory_finished.emit()
        return target

    # -- main entry point ----------------------------------------------------
    def _signed(self, values: np.ndarray) -> np.ndarray:
        return -values if self.invert_polarity else values

    def _signed_offset(self) -> float:
        return -self.offset if self.invert_polarity else self.offset

    def normalize(self, raw: np.ndarray) -> np.ndarray:
        """Offset removal (+ polarity) and, if MVC is known, scaling to %MVC."""
        corrected = self._signed(raw) - self._signed_offset()
        if self.mvc > 0:
            return 100.0 * corrected / self.mvc
        return corrected

    def process(self, raw: np.ndarray, first_sample_index: int) -> tuple[np.ndarray, np.ndarray]:
        """Process one chunk of raw force. Returns (normalized, target).

        Called by: core/acquisition_controller._on_chunk_received
        """
        if self._measuring is not None:
            self._update_measurement(raw)
        normalized = self.normalize(raw).astype(np.float64)
        target = self._target_for_chunk(first_sample_index, raw.size)
        return normalized, target
