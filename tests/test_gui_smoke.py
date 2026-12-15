"""
GUI smoke test (runs headless): opens the main window with the simulator,
streams, measures offset/MVC, runs a trajectory with recording, enables the
evoked potentials, and saves screenshots of every tab to ``tests/screenshots``.

Run from the project root:   python tests/test_gui_smoke.py

By default it runs off-screen (Qt "offscreen" platform: no text is drawn in the
screenshots). To see the windows and get screenshots with text, run it with the
normal platform, e.g. in cmd:   set QT_QPA_PLATFORM=windows && python tests/test_gui_smoke.py
"""

import os
import sys
import tempfile
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PyQt5 import QtCore, QtWidgets  # noqa: E402

from novecento_gui.gui import style  # noqa: E402
from novecento_gui.gui.main_window import MainWindow  # noqa: E402

ERRORS = []


def excepthook(exc_type, exc, tb):
    ERRORS.append("".join(traceback.format_exception(exc_type, exc, tb)))
    sys.__excepthook__(exc_type, exc, tb)


def wait(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec_()


def main():
    sys.excepthook = excepthook
    # Same attributes as main.py: needed for correct drawing on mixed-DPI monitors
    # (e.g. the feedback panel detached to a 300 % scaled second screen)
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)
    app = QtWidgets.QApplication(sys.argv)
    style.configure_pyqtgraph()
    shots = os.path.join(ROOT, "tests", "screenshots")
    os.makedirs(shots, exist_ok=True)
    # Never block on message boxes in the headless test
    QtWidgets.QMessageBox.warning = staticmethod(lambda *a, **k: ERRORS.append(f"warning dialog: {a[1:3]}"))
    QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
    # QMessageBox.show() crashes on Qt's headless platforms (offscreen/minimal) on Windows,
    # so the dialog is created normally but not shown; its text is checked below.
    QtWidgets.QMessageBox.show = lambda self: None

    win = MainWindow(start_simulated=True)
    win.resize(1600, 1000)
    win.show()
    # Record into ./recordings of a temporary working folder: the panel then shows
    # a neutral relative path (these screenshots are also used in the README)
    os.chdir(tempfile.mkdtemp(prefix="novecento_gui_"))
    folder = "recordings"
    win.recording_panel.edit_folder.setText(folder)
    wait(0.3)
    win.setup_tab.check_quaternions.setChecked(True)
    win._start_streaming()
    wait(0.5)
    assert win.controller.is_streaming, "streaming did not start"
    wait(3.0)
    win.tabs.setCurrentWidget(win.streaming_tab)
    win.streaming_tab._auto_spacing()
    wait(0.5)
    win.grab().save(os.path.join(shots, "2_streaming.png"))

    # Force: offset and MVC (simulated contraction), then trajectory + recording
    win.tabs.setCurrentWidget(win.force_tab)
    ft = win.force_tab
    ft.spin_offset.setValue(0.25)
    ft.spin_mvc.setValue(1.8)
    ft.spin_rest_start.setValue(1)
    ft.spin_ramp_up.setValue(1)
    ft.spin_plateau.setValue(1)
    ft.spin_ramp_down.setValue(1)
    ft.spin_rest_end.setValue(1)
    ft.spin_half_window.setValue(2.0)            # scrolling view +/-2 s (default 5 s)
    ft._start_trajectory()
    assert ft.panel.plot.mode == "scroll"
    wait(2.0)
    win.grab().save(os.path.join(shots, "3_force_feedback_docked.png"))
    # Detach the feedback panel into its own window, keep operating the GUI
    ft.detach_feedback()
    assert ft.is_detached and ft.panel.window() is ft.feedback_window
    wait(1.5)
    ft.feedback_window.grab().save(os.path.join(shots, "3b_feedback_detached.png"))
    win.grab().save(os.path.join(shots, "3c_force_tab_while_detached.png"))
    wait(2.1)
    assert not win.controller.is_recording, "trajectory recording did not stop automatically"
    # Closing the detached window docks the panel back
    ft.feedback_window.close()
    assert not ft.is_detached and ft.panel.window() is win and ft.panel.isVisible()

    # Evoked potentials
    win.tabs.setCurrentWidget(win.evoked_tab)
    et = win.evoked_tab
    et._add_channel_row()
    et._rows[-1]["type"].setCurrentIndex(1)
    et._rows[-1]["a"].setValue(30)
    et._rows[-1]["b"].setValue(34)
    et.check_enable.setChecked(True)
    wait(10.5)                                   # 5 stimuli -> the 5th overwrites subplot 1
    win.grab().save(os.path.join(shots, "4_evoked.png"))
    ep = et.processor
    assert len(et._slots) == 4 and len(et._average_curves) == 2
    assert et._next_slot == ep.stimulus_count % 4, (et._next_slot, ep.stimulus_count)
    assert ep.stimulus_count >= 5, (f"stimuli: {ep.stimulus_count} enabled={ep.enabled} specs={ep.specs} "
                                    f"buf={ep._buffer.total_written} pending={ep._pending_triggers} "
                                    f"trigger={win.controller.config.trigger} streaming={win.controller.is_streaming}")

    # Interruption warning during a manual recording
    win.recording_panel.button_record.click()
    wait(1.0)
    win.controller.simulate_stall()
    wait(win.controller.STALL_TIMEOUT_S + 1.0)
    assert not win.controller.is_streaming
    box = getattr(win, "_interruption_box", None)
    assert box is not None and "saved" in box.text(), "no interruption warning"
    print("Interruption warning text:", box.text(), sep="\n")
    win.tabs.setCurrentWidget(win.setup_tab)
    wait(0.2)
    win.grab().save(os.path.join(shots, "1_setup.png"))
    saved = sorted(os.listdir(folder))
    print("Saved files:", saved)
    assert len(saved) == 2, saved
    win.close()
    if ERRORS:
        print("\n".join(ERRORS))
        raise SystemExit("ERRORS during GUI test")
    print("GUI smoke test PASSED. Screenshots in", shots)


if __name__ == "__main__":
    main()
