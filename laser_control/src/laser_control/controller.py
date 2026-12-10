"""High-level coordination and state management for the laser module."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from threading import Event, RLock, Thread
from time import monotonic, sleep
from typing import Any

from laser_auxiliary_control import AuxiliaryController

from .errors import (
    GCodeError,
    LaserBusyError,
    LaserConnectionError,
    LaserControlError,
    LaserOperationCancelled,
)
from .gcode import GCodeGenerator
from .grbl import GrblController
from .preview import GCodePreview


HEIGHT_UP = 210
HEIGHT_DOWN = 230
PUSH_IN = 50
PUSH_OUT = 215


@dataclass(frozen=True)
class LaserSnapshot:
    is_connected: bool
    is_mcu_connected: bool
    is_busy: bool
    is_fan_on: bool
    has_error: bool
    error_message: str
    progress: int
    count_finished_card: int
    card_ready_for_engraving: bool
    card_ready_for_removal: bool
    last_job_duration_s: float
    machine_on_duration_s: float
    total_engraving_duration_s: float
    current_job_name: str
    current_job_source: str
    current_operation: str


class LaserController:
    """Own all mutable laser state and allow one protected operation at a time."""

    def __init__(
        self,
        *,
        grbl_port: str = "/dev/ttyUSB2",
        auxiliary_port: str = "/dev/ttyUSB1",
        baudrate: int = 115200,
        gcode_dir: str | Path | None = None,
        asset_dir: str | Path | None = None,
        dummy: bool = False,
        post_job_delay_s: float = 5.0,
        grbl: GrblController | None = None,
        auxiliary: AuxiliaryController | None = None,
        sleeper: Callable[[float], None] = sleep,
    ) -> None:
        module_root = Path(__file__).resolve().parents[3]
        self.gcode_dir = Path(
            gcode_dir or module_root / "gcode" / "shared"
        ).expanduser().resolve()
        resolved_asset_dir = Path(
            asset_dir or module_root / "gcode" / "generation"
        ).expanduser().resolve()

        self.dummy = bool(dummy)
        self.post_job_delay_s = max(0.0, float(post_job_delay_s))
        self.grbl = grbl or GrblController(
            port=grbl_port,
            baudrate=baudrate,
        )
        self.auxiliary = auxiliary or AuxiliaryController(
            port=auxiliary_port,
            baudrate=baudrate,
        )
        self.generator = GCodeGenerator(resolved_asset_dir)
        self.preview = GCodePreview()
        self._sleep = sleeper

        self._state_lock = RLock()
        self._cancel = Event()
        self._worker: Thread | None = None
        self._dummy_connected = False
        self._started_at = monotonic()

        self._is_busy = False
        self._is_fan_on = False
        self._has_error = False
        self._error_message = ""
        self._progress = 0
        self._count_finished_card = 0
        self._card_ready_for_engraving = False
        self._card_ready_for_removal = False
        self._last_job_duration_s = 0.0
        self._total_engraving_duration_s = 0.0
        self._current_job_name = ""
        self._current_job_source = ""
        self._current_operation = ""
        self._generated_code = ""
        self._generated_name = ""

    def snapshot(self) -> LaserSnapshot:
        with self._state_lock:
            return LaserSnapshot(
                is_connected=self._grbl_connected(),
                is_mcu_connected=self._auxiliary_connected(),
                is_busy=self._is_busy,
                is_fan_on=self._is_fan_on,
                has_error=self._has_error,
                error_message=self._error_message,
                progress=self._progress,
                count_finished_card=self._count_finished_card,
                card_ready_for_engraving=self._card_ready_for_engraving,
                card_ready_for_removal=self._card_ready_for_removal,
                last_job_duration_s=self._last_job_duration_s,
                machine_on_duration_s=max(0.0, monotonic() - self._started_at),
                total_engraving_duration_s=self._total_engraving_duration_s,
                current_job_name=self._current_job_name,
                current_job_source=self._current_job_source,
                current_operation=self._current_operation,
            )

    def connect(self) -> bool:
        if self.dummy:
            self._dummy_connected = True
            return True

        errors: list[str] = []
        try:
            self.grbl.connect()
        except Exception as exc:
            errors.append(str(exc))
        try:
            self.auxiliary.connect()
            if not self.auxiliary.ping():
                errors.append("The ESP32 did not return the expected PING response")
        except Exception as exc:
            errors.append(str(exc))

        if errors:
            self._record_error(LaserConnectionError("; ".join(errors)))
            return False
        return True

    def disconnect(self) -> bool:
        if self.snapshot().is_busy:
            self.stop()
            self.wait_until_idle(2.0)
        errors: list[str] = []
        if self.dummy:
            self._dummy_connected = False
            with self._state_lock:
                self._is_fan_on = False
            return True

        try:
            if self.auxiliary.is_connected:
                self.auxiliary.set_fan(False)
        except Exception as exc:
            errors.append(str(exc))
        try:
            self.auxiliary.disconnect()
        except Exception as exc:
            errors.append(str(exc))
        try:
            self.grbl.disconnect()
        except Exception as exc:
            errors.append(str(exc))

        with self._state_lock:
            self._is_fan_on = False
        if errors:
            self._record_error(LaserConnectionError("; ".join(errors)))
            return False
        return True

    def reset(self) -> bool:
        """Cancel motion, switch off the fan, and clear the latched error."""

        self._cancel.set()
        try:
            if self._grbl_connected() and not self.dummy:
                self.grbl.emergency_stop()
            if not self.wait_until_idle(2.0):
                raise LaserBusyError(
                    "The active operation did not stop within two seconds"
                )
            if self._auxiliary_connected() and not self.dummy:
                self.auxiliary.set_fan(False)
            with self._state_lock:
                self._is_fan_on = False
                self._has_error = False
                self._error_message = ""
                self._progress = 0
                self._cancel.clear()
            return True
        except Exception as exc:
            self._record_error(exc)
            return False

    def reference(self) -> bool:
        if not self._require_connections(require_auxiliary=True):
            return False

        def operation() -> None:
            self._set_height(HEIGHT_UP)
            self._send_grbl("$H", timeout=60.0)

        return self._start_background("Reference", operation)

    def send_command(self, command: str) -> bool:
        if not self._require_connections():
            return False
        return self._start_background(
            "SendCommand",
            lambda: self._send_grbl(str(command)),
        )

    def run_file(self, filename: str) -> bool:
        try:
            path = self._safe_gcode_path(filename)
            code = path.read_text(encoding="utf-8")
        except Exception as exc:
            self._record_error(
                exc if isinstance(exc, LaserControlError) else GCodeError(str(exc))
            )
            return False
        return self._start_gcode(code, job_name=path.name, source="file")

    def get_gcode(self, filename: str) -> str:
        try:
            return self._safe_gcode_path(filename).read_text(encoding="utf-8")
        except Exception as exc:
            self._record_error(
                exc if isinstance(exc, LaserControlError) else GCodeError(str(exc))
            )
            return ""

    def run_code(self, code: str | Iterable[str]) -> bool:
        if isinstance(code, str):
            text = code
        else:
            text = "\n".join(str(line).rstrip("\r\n") for line in code)
        return self._start_gcode(text, job_name="direct_code", source="manual")

    def generate_gcode(
        self,
        variant: str,
        title: str,
        name: str,
        division: str,
        job_title: str,
        phone: str,
        fax: str,
        email: str,
    ) -> bool:
        try:
            generated = self.generator.generate(
                variant=str(variant),
                title=str(title),
                name=str(name),
                division=str(division),
                job_title=str(job_title),
                phone=str(phone),
                fax=str(fax),
                email=str(email),
            )
            with self._state_lock:
                self._generated_code = generated
                self._generated_name = f"{variant}, {name}".strip(", ")
            return True
        except Exception as exc:
            self._record_error(exc)
            return False

    def get_generated_gcode(self) -> str:
        with self._state_lock:
            return self._generated_code

    def run_generated_gcode(self) -> bool:
        with self._state_lock:
            code = self._generated_code
            name = self._generated_name or "generated_gcode"
        if not code:
            self._record_error(GCodeError("No generated G-code is available"))
            return False
        return self._start_gcode(code, job_name=name, source="generated")

    def stop(self) -> bool:
        self._cancel.set()
        was_busy = self.snapshot().is_busy
        errors: list[str] = []
        try:
            if self._grbl_connected() and not self.dummy:
                self.grbl.emergency_stop()
        except Exception as exc:
            errors.append(str(exc))
        try:
            if self._auxiliary_connected() and not self.dummy:
                self.auxiliary.set_fan(False)
        except Exception as exc:
            errors.append(str(exc))
        with self._state_lock:
            self._is_fan_on = False
            if not was_busy:
                self._cancel.clear()
        if errors:
            self._record_error(LaserControlError("; ".join(errors)))
            return False
        return True

    def pointer(self, on: bool) -> bool:
        if not self._require_connections():
            return False

        def operation() -> None:
            if bool(on):
                self._send_grbl("M3 S5")
                self._send_grbl("G1 F1000")
            else:
                self._send_grbl("M5 S0")
                self._send_grbl("G0")

        return self._start_background("Pointer", operation)

    def fan_control(self, on: bool = True) -> bool:
        if not self._require_idle():
            return False
        if not self._require_connections(require_auxiliary=True, require_grbl=False):
            return False
        try:
            self._set_fan(bool(on))
            return True
        except Exception as exc:
            self._record_error(exc)
            return False

    def move_actuator_height(self, angle: int) -> bool:
        if not self._require_idle():
            return False
        if not self._require_connections(require_auxiliary=True, require_grbl=False):
            return False
        try:
            self._set_height(int(angle))
            return True
        except Exception as exc:
            self._record_error(exc)
            return False

    def move_actuator_hight(self, angle: int) -> bool:
        """Alias matching the published OPC UA method name ``MoveActuatorHight``."""

        return self.move_actuator_height(angle)

    def move_actuator_push(self, angle: int) -> bool:
        if not self._require_idle():
            return False
        if not self._require_connections(require_auxiliary=True, require_grbl=False):
            return False
        try:
            self._set_push(int(angle))
            return True
        except Exception as exc:
            self._record_error(exc)
            return False

    def move_relative(self, x: float = 0, y: float = 0) -> bool:
        return self._move(x, y, 5000, relative=True)

    def move_absolute(self, x: float = 0, y: float = 0, feed: float = 5000) -> bool:
        return self._move(x, y, feed, relative=False)

    def move_relativ(self, x: float = 0, y: float = 0) -> bool:
        """Alias matching the published OPC UA method name ``MoveRelativ``."""

        return self.move_relative(x, y)

    def move_absolut(self, x: float = 0, y: float = 0, feed: float = 5000) -> bool:
        """Alias matching the published OPC UA method name ``MoveAbsolus``."""

        return self.move_absolute(x, y, feed)

    def set_card_offset(self, x: float, y: float) -> bool:
        try:
            x_value = self._finite_number("X offset", x)
            y_value = self._finite_number("Y offset", y)
            self.generator.set_offset(x_value, y_value)
            self.preview.set_offset(x_value, y_value)
            return True
        except Exception as exc:
            self._record_error(exc)
            return False

    def push_card_in(self) -> bool:
        if not self._require_connections(require_auxiliary=True):
            return False
        return self._start_background("PushCardIn", self._push_card_in_sequence)

    def push_card_out(self) -> bool:
        if not self._require_connections(require_auxiliary=True):
            return False
        return self._start_background("PushCardOut", self._push_card_out_sequence)

    def list_files(self) -> list[str]:
        try:
            return sorted(
                path.name
                for path in self.gcode_dir.iterdir()
                if path.is_file() and path.suffix.lower() in {".gc", ".gcode", ".nc"}
            )
        except OSError as exc:
            self._record_error(GCodeError(f"Could not list {self.gcode_dir}: {exc}"))
            return []

    def wait_until_idle(self, timeout: float = 10.0) -> bool:
        """Wait for tests and orderly shutdown; operational calls stay non-blocking."""

        worker = self._worker
        if worker is not None:
            worker.join(timeout=max(0.0, timeout))
        return not self.snapshot().is_busy

    def _start_gcode(self, code: str, *, job_name: str, source: str) -> bool:
        if not code.strip():
            self._record_error(GCodeError("The G-code is empty"))
            return False
        if not self._require_connections(require_auxiliary=True):
            return False
        return self._start_background(
            "Engrave",
            lambda: self._execute_gcode(code),
            job_name=job_name,
            job_source=source,
        )

    def _execute_gcode(self, code: str) -> None:
        lines = ["G90", *code.splitlines()]
        preview_path = self.gcode_dir / "img" / "tmp.png"
        try:
            preview_path.parent.mkdir(parents=True, exist_ok=True)
            self.preview.generate(code).save(preview_path)
        except Exception as exc:
            raise GCodeError(f"Could not create G-code preview: {exc}") from exc

        with self._state_lock:
            self._card_ready_for_engraving = False
            self._card_ready_for_removal = False
            self._progress = 0

        started_at = monotonic()
        completed = False
        fan_started = False
        operation_error: Exception | None = None
        fan_error: Exception | None = None
        try:
            self._set_fan(True)
            fan_started = True
            if self.dummy:
                executable = [line for line in lines if self._is_executable(line)]
                for index, _line in enumerate(executable, start=1):
                    self._raise_if_cancelled()
                    self._pause(0.001)
                    self._set_progress(index, len(executable))
            else:
                self.grbl.run_lines(
                    lines,
                    cancelled=self._cancel.is_set,
                    progress=self._set_progress,
                )
            self._pause(self.post_job_delay_s)
            completed = True
        except Exception as exc:
            operation_error = exc
        finally:
            duration = max(0.0, monotonic() - started_at)
            with self._state_lock:
                self._last_job_duration_s = duration
                self._total_engraving_duration_s += duration
                if completed:
                    self._progress = 100
                    self._count_finished_card += 1
                    self._card_ready_for_removal = True
            if fan_started or self._is_fan_on:
                try:
                    self._set_fan(False)
                except Exception as exc:
                    fan_error = exc

        if operation_error is not None and fan_error is not None:
            raise LaserControlError(
                f"{operation_error}; extraction shutdown also failed: {fan_error}"
            ) from operation_error
        if operation_error is not None:
            raise operation_error
        if fan_error is not None:
            raise fan_error

    def _push_card_in_sequence(self) -> None:
        self._send_grbl("M5 S0")
        self._set_height(HEIGHT_UP)
        self._set_push(PUSH_IN)
        self._jog_to(x=101.2, y=75)  # Front left entrance
        self._jog_to(x=101.2, y=374)  # Grab the card from the back
        self._pause(3)
        self._set_push(PUSH_OUT)
        self._pause(1)
        self._set_height(HEIGHT_DOWN)
        self._pause(2)
        self._jog_to(x=101.2, y=135)  # Move the card to the engraving position
        self._jog_to(x=101.2, y=170)  # Go back a bit for clearance
        self._pause(3)
        self._set_height(HEIGHT_UP)
        self._pause(2)
        with self._state_lock:
            self._card_ready_for_engraving = True
            self._card_ready_for_removal = False

    def _push_card_out_sequence(self) -> None:
        self._send_grbl("M5 S0")
        self._set_height(HEIGHT_UP)
        self._jog_to(x=20, y=129.7)  # Left side entrance
        self._pause(2)
        self._set_height(HEIGHT_DOWN)
        self._pause(2)
        self._jog_to(x=223, y=129.7)  # Move the card to the right side for extraction
        self._pause(2)
        self._set_height(HEIGHT_UP)
        self._pause(1)
        self._jog_to(x=274.5, y=75)  # Right side entrance
        self._pause(1)
        self._set_height(HEIGHT_DOWN)
        self._pause(2)
        self._jog_to(x=274.5, y=383)  # Move the card to the back for extraction
        self._pause(3)
        self._set_height(HEIGHT_UP)
        self._jog_to(x=274.5, y=350)  # Go back a bit for clearance
        with self._state_lock:
            self._card_ready_for_engraving = False
            self._card_ready_for_removal = False
            self._current_job_name = ""
            self._current_job_source = ""

    def _jog_to(self, x: float, y: float, feed: float = 10000) -> None:
        self._send_grbl(f"$J=G90X{x:g}Y{y:g}F{feed:g}")

    def _move(self, x: float, y: float, feed: float, *, relative: bool) -> bool:
        if not self._require_connections():
            return False
        try:
            x_value = self._finite_number("X", x)
            y_value = self._finite_number("Y", y)
            feed_value = self._finite_number("feed", feed)
            if feed_value <= 0:
                raise ValueError("Feed must be greater than zero")
        except Exception as exc:
            self._record_error(exc)
            return False

        mode = "G91" if relative else "G90"
        command = f"$J={mode}X{x_value:g}Y{y_value:g}F{feed_value:g}"

        def operation() -> None:
            self._send_grbl("M5 S0")
            self._send_grbl(command)

        return self._start_background(
            "MoveRelative" if relative else "MoveAbsolute",
            operation,
        )

    def _start_background(
        self,
        name: str,
        operation: Callable[[], None],
        *,
        job_name: str | None = None,
        job_source: str | None = None,
    ) -> bool:
        with self._state_lock:
            if self._is_busy:
                self._record_error(LaserBusyError("The laser module is busy"))
                return False
            self._is_busy = True
            self._current_operation = name
            if job_name is not None:
                self._current_job_name = job_name
            if job_source is not None:
                self._current_job_source = job_source
            self._cancel.clear()

        def run() -> None:
            try:
                operation()
            except LaserOperationCancelled:
                pass
            except Exception as exc:
                self._record_error(exc)
            finally:
                with self._state_lock:
                    self._is_busy = False
                    self._current_operation = ""
                    self._cancel.clear()

        worker = Thread(
            target=run,
            name=f"laser-{name.lower()}",
            daemon=True,
        )
        self._worker = worker
        try:
            worker.start()
        except Exception as exc:
            with self._state_lock:
                self._is_busy = False
                self._current_operation = ""
                self._cancel.clear()
            self._record_error(exc)
            return False
        return True

    def _send_grbl(self, command: str, *, timeout: float | None = None) -> None:
        self._raise_if_cancelled()
        if self.dummy:
            self._pause(0.001)
            return
        try:
            self.grbl.send_line(
                command,
                timeout=timeout,
                cancelled=self._cancel.is_set,
            )
        except Exception as exc:
            if self._cancel.is_set():
                raise LaserOperationCancelled("The operation was stopped") from exc
            raise

    def _set_height(self, angle: int) -> None:
        self._raise_if_cancelled()
        if not self.dummy:
            self.auxiliary.set_height(angle)

    def _set_push(self, angle: int) -> None:
        self._raise_if_cancelled()
        if not self.dummy:
            self.auxiliary.set_push(angle)

    def _set_fan(self, on: bool) -> None:
        if on:
            self._raise_if_cancelled()
        if not self.dummy:
            self.auxiliary.set_fan(on)
        with self._state_lock:
            self._is_fan_on = bool(on)

    def _set_progress(self, current: int, total: int) -> None:
        with self._state_lock:
            self._progress = int(round((current / max(1, total)) * 100))

    def _pause(self, duration_s: float) -> None:
        duration = max(0.0, duration_s)
        if self.dummy:
            duration = min(duration, 0.01)
        deadline = monotonic() + duration
        while monotonic() < deadline:
            self._raise_if_cancelled()
            remaining = deadline - monotonic()
            self._sleep(min(0.1, max(0.0, remaining)))

    def _raise_if_cancelled(self) -> None:
        if self._cancel.is_set():
            raise LaserOperationCancelled("The operation was stopped")

    def _require_connections(
        self,
        *,
        require_auxiliary: bool = False,
        require_grbl: bool = True,
    ) -> bool:
        missing: list[str] = []
        if require_grbl and not self._grbl_connected():
            missing.append("GRBL")
        if require_auxiliary and not self._auxiliary_connected():
            missing.append("ESP32")
        if missing:
            self._record_error(
                LaserConnectionError(
                    f"Required connection is not available: {', '.join(missing)}"
                )
            )
            return False
        return True

    def _require_idle(self) -> bool:
        if self.snapshot().is_busy:
            self._record_error(LaserBusyError("The laser module is busy"))
            return False
        return True

    def _grbl_connected(self) -> bool:
        return self._dummy_connected if self.dummy else self.grbl.is_connected

    def _auxiliary_connected(self) -> bool:
        return self._dummy_connected if self.dummy else self.auxiliary.is_connected

    def _safe_gcode_path(self, filename: str) -> Path:
        if not str(filename).strip():
            raise GCodeError("A G-code file name is required")
        candidate = (self.gcode_dir / str(filename)).resolve()
        try:
            candidate.relative_to(self.gcode_dir)
        except ValueError as exc:
            raise GCodeError("The G-code file must be inside the configured directory") from exc
        if not candidate.is_file():
            raise GCodeError(f"G-code file does not exist: {candidate.name}")
        return candidate

    def _record_error(self, error: Exception) -> None:
        message = str(error).strip() or error.__class__.__name__
        with self._state_lock:
            self._has_error = True
            self._error_message = f"{error.__class__.__name__}: {message}"

    @staticmethod
    def _finite_number(name: str, value: Any) -> float:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{name} must be a finite number")
        return number

    @staticmethod
    def _is_executable(line: str) -> bool:
        stripped = line.strip()
        return bool(stripped and not stripped.startswith(";"))

