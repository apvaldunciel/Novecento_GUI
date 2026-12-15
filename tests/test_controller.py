"""
End-to-end test without GUI widgets: simulator -> worker thread -> controller
-> fixed-duration recording -> .mat and .pkl files -> reload and check format.

Run from the project root:  python tests/test_controller.py
"""

import os
import pickle
import sys
import tempfile

import numpy as np
from PyQt5 import QtCore

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from novecento_gui.config.acquisition_config import (AcquisitionConfig,  # noqa: E402
                                                      TRIGGER_SOURCE_AUX)
from novecento_gui.core.acquisition_controller import AcquisitionController  # noqa: E402
from novecento_gui.processing.evoked_potentials import (EvokedChannelSpec,  # noqa: E402
                                                        EvokedSettings)
from novecento_gui.processing.force_processing import TrapezoidParameters  # noqa: E402


def run_event_loop(app, seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec_()


def make_config(save_extras=True):
    cfg = AcquisitionConfig(simulate=True, sampling_frequency=2000)
    for p in cfg.probes[:3]:
        p.enabled = True
    cfg.probes[0].grid_name, cfg.probes[0].muscle = "GR08MM1305", "TA"
    cfg.aux_channels[0].enabled, cfg.aux_channels[0].label, cfg.aux_channels[0].unit = True, "Force", "V"
    cfg.aux_channels[3].enabled = True
    cfg.force_aux_index = 0
    cfg.trigger.source, cfg.trigger.aux_index, cfg.trigger.threshold = TRIGGER_SOURCE_AUX, 3, 2.0
    cfg.save_quaternions = cfg.save_probe_counters = cfg.save_device_accessory = save_extras
    return cfg


def test_record_mat_and_pkl():
    from scipy.io import loadmat
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    ctrl = AcquisitionController()
    saved, interrupted, responses = [], [], []
    ctrl.recording_saved.connect(lambda path, warn: saved.append(path))
    ctrl.stream_interrupted.connect(interrupted.append)
    ctrl.evoked_processor.response_ready.connect(responses.append)
    folder = tempfile.mkdtemp(prefix="novecento_test_")

    assert ctrl.start_streaming(make_config())
    ctrl.evoked_processor.configure(
        [EvokedChannelSpec(0, 32), EvokedChannelSpec(0, 30, 34)], EvokedSettings(), 2000)
    ctrl.evoked_processor.enabled = True
    ctrl.force_processor.offset = 0.25
    ctrl.force_processor.mvc = 3.0
    ctrl.force_processor.start_trajectory(TrapezoidParameters(20, 0.5, 0.5, 0.5, 0.5, 0.5))
    ctrl.start_recording(folder, "test_rec", ".mat", duration_s=3.0)
    run_event_loop(app, 4.5)
    assert len(saved) == 1, saved
    mat = loadmat(saved[0], squeeze_me=False, struct_as_record=False)
    assert mat["Data"].shape == (6000, 64 + 64 + 8)
    assert mat["Trigger"].shape == (6000, 1) and mat["Trigger"].max() == 1
    assert mat["ref_signal"].shape == (1, 6000)
    assert str(mat["gridname"][0, 0][0]) == "GR08MM1305"
    aux = mat["AUXchannels"][0, 0]
    assert aux.Aux1.shape == (6000, 1) and aux.Aux4.shape == (6000, 1)
    force = aux.force[0, 0][0, 0]
    assert force.path_target.shape == (1, 6000)
    assert aux.Quaternions.shape == (1, 3) and aux.Quaternions[0, 0].shape == (6000, 4)
    assert aux.DeviceAccessory.shape == (6000, 4)
    # Evoked responses: one trigger every 2 s in the simulator -> at least 1 in 4.5 s
    assert len(responses) >= 1
    assert responses[0].p2p[0] > 0.5        # simulated MEP ~1 mV

    # Second recording in .pkl, then a simulated stall during recording
    ctrl.start_recording(folder, "test_rec", ".pkl", duration_s=None)
    run_event_loop(app, 1.0)
    ctrl.simulate_stall()
    run_event_loop(app, ctrl.STALL_TIMEOUT_S + 1.5)
    assert len(interrupted) == 1 and "interrupted" in saved[-1]
    with open(saved[-1], "rb") as fh:
        data = pickle.load(fh)
    assert data["Data"].shape[1] == 136 and data["Info"]["interrupted"]
    assert not ctrl.is_streaming
    ctrl.disconnect_device()
    print("saved files:", saved)


if __name__ == "__main__":
    test_record_mat_and_pkl()
    print("PASSED test_record_mat_and_pkl")
