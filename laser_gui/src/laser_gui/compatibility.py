"""Adapters between the operator GUI and the laser OPC UA client."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Callable

from asyncua import ua
from asyncua.sync import Client

from laser_control import GCodeGenerator
from laser_control import GCodePreview as _GCodePreview
from laser_opcua_client import LaserOpcUaSyncClient, LaserStatus


DEFAULT_ENDPOINT = os.getenv(
    "LASER_OPCUA_ENDPOINT",
    "opc.tcp://localhost:4840/laser/",
)
MODULE_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ASSET_DIR = Path(
    os.getenv(
        "LASER_GCODE_ASSET_DIR",
        str(MODULE_ROOT / "gcode" / "generation"),
    )
)


class Laser:
    """Provide the GUI client API on top of the laser OPC UA client."""

    def __init__(self, endpoint: str = DEFAULT_ENDPOINT) -> None:
        self.endpoint = endpoint
        self._client: LaserOpcUaSyncClient | None = None
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._connected = False
        self._status = _disconnected_status()
        self._files: list[str] = []
        self.last_error = ""
        self.connect()
        self._poll_thread = threading.Thread(
            target=self._poll,
            name="laser-gui-status",
            daemon=True,
        )
        self._poll_thread.start()

    def connect(self) -> bool:
        with self._lock:
            if self._connected and self._client is not None:
                return self._invoke(self._client.connect_hardware, default=False)

            client = LaserOpcUaSyncClient(endpoint=self.endpoint)
            try:
                client.connect()
            except Exception as exc:
                self.last_error = str(exc)
                try:
                    client.disconnect()
                except Exception:
                    pass
                return False

            self._client = client
            self._connected = True
            self.last_error = ""
            return True

    def exit(self) -> None:
        self._stop_event.set()
        if hasattr(self, "_poll_thread"):
            self._poll_thread.join(timeout=2.0)
        with self._lock:
            self._disconnect_locked()

    def reference(self) -> bool:
        return self._client_call("reference", default=False)

    def move_actuator_height(self, angle: int = 0) -> bool:
        return self._client_call(
            "move_actuator_height",
            int(angle),
            default=False,
        )

    def move_actuator_push(self, angle: int = 0) -> bool:
        return self._client_call(
            "move_actuator_push",
            int(angle),
            default=False,
        )

    def move_relative(self, xval: float = 0, yval: float = 0) -> bool:
        return self._client_call(
            "move_relative",
            float(xval),
            float(yval),
            default=False,
        )

    def move_absolute(
        self,
        xval: float = 0,
        yval: float = 0,
        feed: float = 10000,
    ) -> bool:
        return self._client_call(
            "move_absolute",
            float(xval),
            float(yval),
            float(feed),
            default=False,
        )

    def push_card_in(self) -> bool:
        return self._client_call("push_card_in", default=False)

    def push_card_out(self) -> bool:
        return self._client_call("push_card_out", default=False)

    def list_files(self) -> list[str]:
        with self._lock:
            return list(self._files)

    def generate_gcode(
        self,
        variant: str,
        title: str,
        name: str,
        division: str,
        job_title: str,
        phone: str,
        fax: str,
        mail: str,
    ) -> bool:
        return self._client_call(
            "generate_gcode",
            variant,
            title,
            name,
            division,
            job_title,
            phone,
            fax,
            mail,
            default=False,
        )

    def get_generated_gcode(self) -> str:
        return self._client_call("get_generated_gcode", default="")

    def run_generated_gcode(self) -> bool:
        return self._client_call("run_generated_gcode", default=False)

    def run_file(self, filename: str) -> bool:
        return self._client_call("run_file", filename, default=False)

    def get_gcode(self, filename: str) -> str:
        return self._client_call("get_gcode", filename, default="")

    def stop(self) -> bool:
        return self._client_call("stop", default=False)

    def send_command(self, command: str) -> bool:
        return self._client_call("send_command", command, default=False)

    def set_card_offset(self, x: float, y: float) -> bool:
        return self._client_call(
            "set_card_offset",
            float(x),
            float(y),
            default=False,
        )

    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def is_laser_connected(self) -> bool:
        with self._lock:
            return self._connected and self._status.is_connected

    def is_mcu_connected(self) -> bool:
        with self._lock:
            return self._connected and self._status.is_mcu_connected

    def get_progress(self) -> int:
        with self._lock:
            return self._status.progress if self._connected else 0

    def get_last_job_duration_s(self) -> float:
        with self._lock:
            return self._status.last_job_duration_s if self._connected else 0.0

    def is_running(self) -> bool:
        with self._lock:
            return self._connected and self._status.is_busy

    def pointer(self, on: bool) -> bool:
        return self._client_call("pointer", bool(on), default=False)

    def fan_control(self, on: bool) -> bool:
        return self._client_call("fan_control", bool(on), default=False)

    def _client_call(self, name: str, *args: Any, default: Any) -> Any:
        with self._lock:
            if not self._connected or self._client is None:
                return default
            function = getattr(self._client, name)
            return self._invoke(function, *args, default=default)

    def _invoke(
        self,
        function: Callable[..., Any],
        *args: Any,
        default: Any,
    ) -> Any:
        try:
            result = function(*args)
        except Exception as exc:
            self.last_error = str(exc)
            self._disconnect_locked()
            return default
        self.last_error = ""
        return result

    def _poll(self) -> None:
        file_poll_counter = 0
        while not self._stop_event.wait(0.25):
            with self._lock:
                if not self._connected or self._client is None:
                    continue
                try:
                    self._status = self._client.read_status()
                    if file_poll_counter == 0:
                        self._files = self._client.list_files()
                    file_poll_counter = (file_poll_counter + 1) % 4
                except Exception as exc:
                    self.last_error = str(exc)
                    self._disconnect_locked()

    def _disconnect_locked(self) -> None:
        client = self._client
        self._client = None
        self._connected = False
        self._status = _disconnected_status()
        self._files = []
        if client is not None:
            try:
                client.disconnect()
            except Exception:
                pass


class Generate_Gcode:
    """G-code generation interface used by the GUI preview."""

    def __init__(self) -> None:
        self._generator = GCodeGenerator(DEFAULT_ASSET_DIR)

    def set_offset(self, x: float, y: float) -> None:
        self._generator.set_offset(x, y)

    def generate_gcode(self, info: dict[str, str]) -> bool:
        self._generator.generate(
            variant=info.get("variant", "hs"),
            title=info.get("title", ""),
            name=info.get("name", ""),
            division=info.get("division", ""),
            job_title=info.get("job_title", ""),
            phone=info.get("phone", ""),
            fax=info.get("fax", ""),
            email=info.get("mail", ""),
        )
        return True

    def get_gcode(self) -> str:
        return self._generator.generated_code


class GCodePreview(_GCodePreview):
    """Provide the preview method name used by the GUI."""

    def generate_preview(self, gcode: str):
        return self.generate(gcode)


class Ur5:
    """Material-handling buttons; inactive unless LASER_GUI_MATERIAL_ENDPOINT is set."""

    def __init__(self) -> None:
        self.endpoint = os.getenv("LASER_GUI_MATERIAL_ENDPOINT", "").strip()
        self.ur: Client | None = None
        self._is_connected = False
        if not self.endpoint:
            return
        client = Client(self.endpoint, timeout=10.0)
        try:
            client.connect()
        except Exception:
            client.tloop.stop()
            return
        self.ur = client
        self._is_connected = True

    def exit(self) -> None:
        client = self.ur
        self.ur = None
        self._is_connected = False
        if client is not None:
            try:
                client.disconnect()
            except Exception:
                pass

    def pick_from(self, modul_num: int = 0):
        return self._write_node("pick_from_mod_1", modul_num)

    def place_to(self, modul_num: int = 0):
        return self._write_node("place_to_mod_1", modul_num)

    def pick_one_card(self, modul_num: int = 0):
        return self._write_node("pick_from_mod_5", modul_num)

    def _write_node(self, node_id: str, value: int):
        if not self._is_connected or self.ur is None:
            return None
        try:
            node = self.ur.get_node(f"ns=2;s={node_id}")
            return node.write_value(int(value), ua.VariantType.Int32)
        except Exception:
            return None


def _disconnected_status() -> LaserStatus:
    return LaserStatus(
        is_connected=False,
        is_mcu_connected=False,
        is_busy=False,
        is_fan_on=False,
        has_error=False,
        error_message="",
        progress=0,
        count_finished_card=0,
        card_ready_for_engraving=False,
        card_ready_for_removal=False,
        last_job_duration_s=0.0,
        machine_on_duration_s=0.0,
        total_engraving_duration_s=0.0,
    )
