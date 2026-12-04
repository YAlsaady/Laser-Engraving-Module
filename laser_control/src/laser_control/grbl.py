"""Reliable line-based communication with a GRBL motion controller."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from threading import RLock
from time import monotonic, sleep
from typing import Any

import serial

from .errors import (
    LaserCommandError,
    LaserConnectionError,
    LaserOperationCancelled,
    LaserTimeoutError,
)


class GrblController:
    """Send commands to GRBL and require one terminal response per line."""

    def __init__(
        self,
        *,
        port: str = "/dev/ttyUSB2",
        baudrate: int = 115200,
        read_timeout: float = 0.2,
        command_timeout: float = 5.0,
        startup_delay: float = 2.0,
        serial_factory: Callable[..., Any] = serial.Serial,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.read_timeout = read_timeout
        self.command_timeout = command_timeout
        self.startup_delay = startup_delay
        self._serial_factory = serial_factory
        self._serial: Any | None = None
        self._command_lock = RLock()
        self._write_lock = RLock()

    @property
    def is_connected(self) -> bool:
        return bool(self._serial is not None and self._serial.is_open)

    def connect(self) -> None:
        with self._command_lock:
            if self.is_connected:
                return

            try:
                device = self._serial_factory(
                    port=self.port,
                    baudrate=self.baudrate,
                    timeout=self.read_timeout,
                )
                self._serial = device
                if self.startup_delay > 0:
                    sleep(self.startup_delay)
                if hasattr(device, "reset_input_buffer"):
                    device.reset_input_buffer()
            except (OSError, serial.SerialException) as exc:
                self._serial = None
                raise LaserConnectionError(
                    f"Could not open GRBL serial port {self.port!r}: {exc}"
                ) from exc

    def disconnect(self) -> None:
        with self._command_lock:
            device = self._serial
            self._serial = None
            if device is None:
                return
            try:
                device.close()
            except (OSError, serial.SerialException) as exc:
                raise LaserConnectionError(
                    f"Could not close GRBL serial port {self.port!r}: {exc}"
                ) from exc

    def send_line(
        self,
        command: str,
        *,
        timeout: float | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> list[str]:
        """Send one command and return informational lines preceding `ok`."""

        command = command.strip()
        if not command:
            raise LaserCommandError("A GRBL command must not be empty")
        if "\n" in command or "\r" in command:
            raise LaserCommandError("A GRBL command must contain exactly one line")

        with self._command_lock:
            device = self._require_serial()
            try:
                with self._write_lock:
                    # GRBL interprets CRLF as two line endings and acknowledges
                    # the extra empty line, leaving a stale ok for the next command.
                    device.write(f"{command}\n".encode("ascii"))
                    device.flush()
            except (UnicodeEncodeError, OSError, serial.SerialException) as exc:
                raise LaserConnectionError(
                    f"Could not write GRBL command on {self.port!r}: {exc}"
                ) from exc

            deadline = monotonic() + (
                self.command_timeout if timeout is None else float(timeout)
            )
            messages: list[str] = []

            while monotonic() < deadline:
                if cancelled is not None and cancelled():
                    raise LaserOperationCancelled("The GRBL command was stopped")
                try:
                    raw_line = device.readline()
                except (OSError, serial.SerialException) as exc:
                    raise LaserConnectionError(
                        f"Could not read GRBL response on {self.port!r}: {exc}"
                    ) from exc

                if not raw_line:
                    continue

                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                if line.lower() == "ok":
                    return messages
                if line.lower().startswith("error:") or line.upper().startswith("ALARM:"):
                    raise LaserCommandError(
                        f"GRBL rejected {command!r}: {line}"
                    )
                messages.append(line)

        raise LaserTimeoutError(
            f"GRBL did not acknowledge {command!r} within "
            f"{(self.command_timeout if timeout is None else timeout):.1f} seconds"
        )

    def run_lines(
        self,
        lines: Iterable[str],
        *,
        cancelled: Callable[[], bool],
        progress: Callable[[int, int], None] | None = None,
    ) -> None:
        commands = [line.strip() for line in lines if self._is_executable(line)]
        if not commands:
            raise LaserCommandError("The G-code contains no executable commands")

        total = len(commands)
        for index, command in enumerate(commands, start=1):
            if cancelled():
                raise LaserOperationCancelled("The G-code operation was stopped")
            try:
                self.send_line(
                    command,
                    timeout=60.0 if command == "$H" else None,
                    cancelled=cancelled,
                )
            except Exception as exc:
                if cancelled():
                    raise LaserOperationCancelled(
                        "The G-code operation was stopped"
                    ) from exc
                raise
            if progress is not None:
                progress(index, total)

    def feed_hold(self) -> None:
        self._send_realtime(b"!")

    def soft_reset(self) -> None:
        self._send_realtime(b"\x18")

    def emergency_stop(self) -> None:
        """Hold motion and reset GRBL so queued motion cannot continue."""

        self.feed_hold()
        self.soft_reset()

    def _send_realtime(self, command: bytes) -> None:
        device = self._require_serial()
        try:
            with self._write_lock:
                device.write(command)
                device.flush()
        except (OSError, serial.SerialException) as exc:
            raise LaserConnectionError(
                f"Could not send a real-time GRBL command on {self.port!r}: {exc}"
            ) from exc

    def _require_serial(self) -> Any:
        if not self.is_connected:
            raise LaserConnectionError(
                f"GRBL serial port {self.port!r} is not connected"
            )
        return self._serial

    @staticmethod
    def _is_executable(line: str) -> bool:
        stripped = line.strip()
        return bool(stripped and not stripped.startswith(";"))

