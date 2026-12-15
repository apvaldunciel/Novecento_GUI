"""
novecento_device.py
===================

TCP connection to the real Novecento+ amplifier.

``BaseDevice`` defines the interface shared with the software simulator
(``simulated_device.SimulatedNovecentoDevice``) so the rest of the program
does not care which one is in use.

Typical sequence (driven by core/acquisition_controller.py)
-----------------------------------------------------------
    device.connect()
    device.get_firmware_version(); device.get_battery_level()
    types = device.get_probe_types()             # what is plugged into IN1..IN10
    device.start_acquisition(config_string)      # 15 bytes, ACQ bit = 1
    while streaming: data = device.read(n)       # called from AcquisitionWorker thread
    device.stop_acquisition(stop_string)         # 15 bytes, ACQ bit = 0
    device.disconnect()

Thread safety: commands with an answer must NOT be sent while streaming,
because the answer would be mixed with the data stream. Commands without an
answer (trigger OUT high/low) are safe to send while the worker is reading.
"""

from __future__ import annotations

import socket
import threading
import time

from ..config import device_constants as dc
from . import novecento_protocol as protocol


class DeviceError(RuntimeError):
    """Raised for any communication problem with the amplifier."""


class BaseDevice:
    """Common interface of the real device and the simulator."""

    is_simulated = False

    def connect(self) -> None: ...
    def disconnect(self) -> None: ...
    def is_connected(self) -> bool: ...
    def get_probe_types(self) -> list[int]: ...
    def get_firmware_version(self) -> str: ...
    def get_battery_level(self) -> int: ...
    def start_acquisition(self, configuration_string: bytes) -> None: ...
    def stop_acquisition(self, stop_string: bytes) -> None: ...
    def set_trigger_out(self, high: bool) -> None: ...
    def read(self, max_bytes: int) -> bytes: ...


class NovecentoDevice(BaseDevice):
    """Real amplifier over TCP/IP (port 23456)."""

    def __init__(self, ip: str = dc.DEFAULT_DEVICE_IP, port: int = dc.DEFAULT_DEVICE_PORT,
                 connect_timeout_s: float = 3.0, read_timeout_s: float = 0.2):
        self.ip = ip
        self.port = int(port)
        self.connect_timeout_s = connect_timeout_s
        self.read_timeout_s = read_timeout_s
        self._socket: socket.socket | None = None
        self._send_lock = threading.Lock()   # send() may be called from GUI and worker threads

    # -- connection ----------------------------------------------------------
    def connect(self) -> None:
        """Open the TCP socket. Raises DeviceError if the device is unreachable."""
        if self._socket is not None:
            return
        try:
            sock = socket.create_connection((self.ip, self.port), timeout=self.connect_timeout_s)
        except OSError as exc:
            raise DeviceError(
                f"Cannot connect to Novecento+ at {self.ip}:{self.port} ({exc}).\n"
                "Check the Ethernet cable, that the device is ON and that the PC "
                "network adapter is in the 169.254.x.x range.") from exc
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, dc.SOCKET_RECEIVE_BUFFER_BYTES)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(self.read_timeout_s)
        self._socket = sock

    def disconnect(self) -> None:
        """Close the socket (safe to call twice)."""
        if self._socket is not None:
            try:
                self._socket.close()
            finally:
                self._socket = None

    def is_connected(self) -> bool:
        return self._socket is not None

    # -- low level -----------------------------------------------------------
    def _require_socket(self) -> socket.socket:
        if self._socket is None:
            raise DeviceError("Device not connected")
        return self._socket

    def _send(self, payload: bytes) -> None:
        with self._send_lock:
            try:
                self._require_socket().sendall(payload)
            except OSError as exc:
                raise DeviceError(f"Error sending data to the device: {exc}") from exc

    def _receive_exactly(self, n_bytes: int, timeout_s: float = 2.0) -> bytes:
        """Read exactly n bytes (used for the 20-byte command answers)."""
        sock = self._require_socket()
        data = bytearray()
        deadline = time.monotonic() + timeout_s
        while len(data) < n_bytes:
            if time.monotonic() > deadline:
                raise DeviceError(f"Timeout waiting for device answer ({len(data)}/{n_bytes} bytes)")
            try:
                part = sock.recv(n_bytes - len(data))
            except socket.timeout:
                continue
            if not part:
                raise DeviceError("Connection closed by the device")
            data += part
        return bytes(data)

    def send_command(self, command_code: int) -> bytes | None:
        """Send a 2-byte command; return the 20-byte answer when the command has one."""
        self._send(protocol.build_command(command_code))
        if command_code not in dc.COMMANDS_WITH_ANSWER:
            return None
        answer = self._receive_exactly(dc.COMMAND_ANSWER_LENGTH)
        if protocol.answer_has_crc_error(answer):
            raise DeviceError(f"Device reported CRC error for command {command_code}")
        return answer

    # -- information ---------------------------------------------------------
    def get_probe_types(self) -> list[int]:
        """Probe type code connected to each input (see device_constants.PROBE_TYPES)."""
        return protocol.parse_probe_configuration_answer(
            self.send_command(dc.CMD_GET_PROBE_CONFIGURATION))

    def get_firmware_version(self) -> str:
        return protocol.parse_firmware_answer(self.send_command(dc.CMD_GET_FIRMWARE_VERSION))

    def get_battery_level(self) -> int:
        return protocol.parse_battery_answer(self.send_command(dc.CMD_GET_BATTERY_LEVEL))

    # -- acquisition ---------------------------------------------------------
    def start_acquisition(self, configuration_string: bytes) -> None:
        """Send the 15-byte configuration with the ACQ bit set -> data starts flowing."""
        self._send(configuration_string)

    def stop_acquisition(self, stop_string: bytes) -> None:
        """Send the configuration with ACQ = 0 and discard pending data."""
        if self._socket is None:
            return
        try:
            self._send(stop_string)
        except DeviceError:
            return
        # Drain whatever is still in the socket buffer so the next command
        # answer is not polluted by old data.
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            try:
                if not self._socket.recv(65536):
                    break
            except (socket.timeout, OSError):
                break

    def set_trigger_out(self, high: bool) -> None:
        """Drive the TRIGGER BNC (when used as output) high or low. No answer."""
        self.send_command(dc.CMD_SET_TRIGGER_OUT_HIGH if high else dc.CMD_SET_TRIGGER_OUT_LOW)

    def read(self, max_bytes: int) -> bytes:
        """Read up to ``max_bytes``. Returns b'' on timeout; raises on disconnection.

        Called by: acquisition_worker.AcquisitionWorker.run (worker thread).
        """
        sock = self._require_socket()
        try:
            data = sock.recv(max_bytes)
        except socket.timeout:
            return b""
        except OSError as exc:
            raise DeviceError(f"Connection lost: {exc}") from exc
        if not data:
            raise DeviceError("Connection closed by the device")
        return data
