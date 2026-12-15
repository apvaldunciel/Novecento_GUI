"""
acquisition_worker.py
=====================

Background thread that continuously reads the device, splits the byte stream
into 2 ms blocks, converts them to physical units and sends ``DataChunk``
objects to the main (GUI) thread via a Qt signal.

Why a thread? Reading the socket must never wait for the GUI (plots can take
tens of ms to redraw). The operating system socket buffer plus this thread
guarantee no data is lost while the GUI is busy.

Watchdog: if no byte arrives for ``stall_timeout_s`` seconds the worker emits
``stream_stalled``. The controller then saves whatever was being recorded and
the main window shows a warning (requirement: "warning prompt if data stops
streaming and saves current data").

Created and started by: core/acquisition_controller.AcquisitionController.start_streaming
Signals connected in  : core/acquisition_controller.AcquisitionController._start_worker
"""

from __future__ import annotations

import time

from PyQt5 import QtCore

from . import novecento_protocol as protocol
from .data_conversion import RawToPhysicalConverter
from .novecento_device import BaseDevice


class AcquisitionWorker(QtCore.QThread):
    """Reads -> parses -> converts -> emits. One instance per streaming session."""

    chunk_ready = QtCore.pyqtSignal(object)        # DataChunk
    stream_stalled = QtCore.pyqtSignal(float)      # seconds without data
    stream_error = QtCore.pyqtSignal(str)          # connection lost, parsing error...
    statistics = QtCore.pyqtSignal(dict)           # bytes/s, blocks received (status bar)

    def __init__(self, device: BaseDevice, layout: protocol.PacketLayout,
                 converter: RawToPhysicalConverter, chunk_duration_s: float = 0.04,
                 stall_timeout_s: float = 2.0, parent=None):
        super().__init__(parent)
        self.device = device
        self.layout = layout
        self.converter = converter
        # Emit a chunk every ~40 ms (20 blocks); at least one block.
        self.blocks_per_chunk = max(1, int(round(chunk_duration_s / 0.002)))
        self.stall_timeout_s = stall_timeout_s
        self._stop_requested = False

    def request_stop(self) -> None:
        """Ask the loop to finish (called from the GUI thread)."""
        self._stop_requested = True

    def run(self) -> None:  # noqa: D401 - Qt entry point
        """Thread main loop."""
        block_size = self.layout.block_size
        buffer = bytearray()
        last_data_time = time.monotonic()
        last_stats_time = last_data_time
        bytes_since_stats = 0
        total_blocks = 0
        stalled = False

        while not self._stop_requested:
            # 1) read whatever is available (returns b'' after a short timeout)
            try:
                data = self.device.read(max(65536, block_size * self.blocks_per_chunk))
            except Exception as exc:  # noqa: BLE001 - any device error ends the session
                if not self._stop_requested:
                    self.stream_error.emit(str(exc))
                return
            now = time.monotonic()

            # 2) watchdog
            if data:
                buffer += data
                bytes_since_stats += len(data)
                last_data_time = now
                stalled = False
            elif not stalled and now - last_data_time > self.stall_timeout_s:
                stalled = True
                self.stream_stalled.emit(now - last_data_time)

            # 3) parse complete blocks
            n_blocks = len(buffer) // block_size
            if n_blocks >= self.blocks_per_chunk or (n_blocks > 0 and not data):
                n_bytes = n_blocks * block_size
                try:
                    raw = protocol.parse_blocks(bytes(buffer[:n_bytes]), self.layout)
                    chunk = self.converter.convert(raw)
                except Exception as exc:  # noqa: BLE001
                    self.stream_error.emit(f"Error parsing data: {exc}")
                    return
                del buffer[:n_bytes]
                total_blocks += n_blocks
                self.chunk_ready.emit(chunk)

            # 4) statistics once per second
            if now - last_stats_time >= 1.0:
                self.statistics.emit({
                    "bytes_per_s": bytes_since_stats / (now - last_stats_time),
                    "blocks_received": total_blocks,
                    "seconds_streamed": total_blocks * 0.002,
                })
                bytes_since_stats = 0
                last_stats_time = now
