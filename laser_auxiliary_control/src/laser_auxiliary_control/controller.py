"""USB serial interface for the laser module ESP32 auxiliary controller."""

from __future__ import annotations

from dataclasses import dataclass
from threading import RLock
from time import monotonic
from typing import Any, Callable

import serial


class AuxiliaryControllerError(RuntimeError):
    """Base error for ESP32 auxiliary controller failures."""


class AuxiliaryConnectionError(AuxiliaryControllerError):
    """Raised when the ESP32 serial connection is unavailable."""


class AuxiliaryTimeoutError(AuxiliaryControllerError):
    """Raised when the ESP32 does not acknowledge a command in time."""


class AuxiliaryProtocolError(AuxiliaryControllerError):
    """Raised when the ESP32 returns an error or malformed response."""


class AuxiliaryValueError(AuxiliaryControllerError, ValueError):
    """Raised when an auxiliary command contains an invalid value."""


@dataclass(frozen=True)
class AuxiliaryState:
    connected: bool
    height_angle: int
    push_angle: int
    fan_on: bool


SerialFactory = Callable[..., Any]


class AuxiliaryController:
    """Control the card actuators and extraction fan over USB serial."""

    def __init__(
        self,
        *,
        port: str = "/dev/ttyUSB1",
        baudrate: int = 115200,
        timeout: float = 0.2,
        acknowledgement_timeout: float = 2.0,
        serial_factory: SerialFactory = serial.Serial,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.acknowledgement_timeout = acknowledgement_timeout
        self._serial_factory = serial_factory

        self._serial: Any | None = None
        self._lock = RLock()
        self._height_angle = 230
        self._push_angle = 0
        self._fan_on = False

    @property
    def is_connected(self) -> bool:
        return bool(self._serial is not None and self._serial.is_open)

    def connect(self) -> None:
        with self._lock:
            if self.is_connected:
                return

            try:
                self._serial = self._serial_factory(
                    port=self.port,
                    baudrate=self.baudrate,
                    timeout=self.timeout,
                )
            except (OSError, serial.SerialException) as exc:
                self._serial = None
                raise AuxiliaryConnectionError(
                    f"Could not open ESP32 serial port {self.port!r}: {exc}"
                ) from exc

    def disconnect(self) -> None:
        with self._lock:
            device = self._serial
            self._serial = None

            if device is not None:
                try:
                    device.close()
                except (OSError, serial.SerialException) as exc:
                    raise AuxiliaryConnectionError(
                        f"Could not close ESP32 serial port {self.port!r}: {exc}"
                    ) from exc

    def ping(self) -> bool:
        return self._send_command("PING") == "OK PONG"

    def set_height(self, angle: int) -> None:
        angle = self._validate_angle("height", angle)
        self._send_command(f"HEIGHT {angle}", expected_prefix="OK HEIGHT")
        self._height_angle = angle

    def set_push(self, angle: int) -> None:
        angle = self._validate_angle("push", angle)
        self._send_command(f"PUSH {angle}", expected_prefix="OK PUSH")
        self._push_angle = angle

    def set_fan(self, on: bool) -> None:
        value = 1 if bool(on) else 0
        self._send_command(f"FAN {value}", expected_prefix="OK FAN")
        self._fan_on = bool(on)

    def get_state(self, *, refresh: bool = False) -> AuxiliaryState:
        if refresh:
            response = self._send_command(
                "STATUS",
                expected_prefix="OK STATUS",
            )
            self._parse_status(response)

        return AuxiliaryState(
            connected=self.is_connected,
            height_angle=self._height_angle,
            push_angle=self._push_angle,
            fan_on=self._fan_on,
        )

    @staticmethod
    def _validate_angle(name: str, value: int) -> int:
        try:
            angle = int(value)
        except (TypeError, ValueError) as exc:
            raise AuxiliaryValueError(f"{name} angle must be an integer") from exc

        if not 0 <= angle <= 270:
            raise AuxiliaryValueError(
                f"{name} angle must be between 0 and 270 degrees"
            )

        return angle

    def _require_serial(self) -> Any:
        if not self.is_connected:
            raise AuxiliaryConnectionError(
                f"ESP32 serial port {self.port!r} is not connected"
            )
        return self._serial

    def _send_command(
        self,
        command: str,
        *,
        expected_prefix: str | None = None,
    ) -> str:
        if "\n" in command or "\r" in command:
            raise AuxiliaryValueError("Commands must contain exactly one line")

        with self._lock:
            device = self._require_serial()

            try:
                device.write(f"{command}\n".encode("ascii"))
                device.flush()
            except (OSError, serial.SerialException) as exc:
                raise AuxiliaryConnectionError(
                    f"Could not write to ESP32 serial port {self.port!r}: {exc}"
                ) from exc

            deadline = monotonic() + self.acknowledgement_timeout

            while monotonic() < deadline:
                try:
                    raw_line = device.readline()
                except (OSError, serial.SerialException) as exc:
                    raise AuxiliaryConnectionError(
                        f"Could not read ESP32 serial port {self.port!r}: {exc}"
                    ) from exc

                if not raw_line:
                    continue

                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line or line == "READY":
                    continue

                if line.startswith("ERR"):
                    raise AuxiliaryProtocolError(
                        f"ESP32 rejected {command!r}: {line}"
                    )

                if not line.startswith("OK"):
                    continue

                if expected_prefix is not None and not line.startswith(expected_prefix):
                    raise AuxiliaryProtocolError(
                        f"Unexpected ESP32 response for {command!r}: {line!r}"
                    )

                return line

        raise AuxiliaryTimeoutError(
            f"ESP32 did not acknowledge {command!r} within "
            f"{self.acknowledgement_timeout:.1f} seconds"
        )

    def _parse_status(self, response: str) -> None:
        values: dict[str, str] = {}

        for item in response.removeprefix("OK STATUS").strip().split():
            if "=" in item:
                key, value = item.split("=", 1)
                values[key] = value

        try:
            self._height_angle = self._validate_angle("height", int(values["HEIGHT"]))
            self._push_angle = self._validate_angle("push", int(values["PUSH"]))
            self._fan_on = bool(int(values["FAN"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise AuxiliaryProtocolError(
                f"Malformed ESP32 status response: {response!r}"
            ) from exc

