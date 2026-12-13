"""Synchronous OPC UA client used by desktop applications."""

from __future__ import annotations

from typing import Any

from asyncua import ua
from asyncua.sync import Client

from .models import LaserStatus, STATUS_NODE_NAMES


class LaserOpcUaSyncClient:
    def __init__(
        self,
        endpoint: str = "opc.tcp://localhost:4840/laser/",
        namespace_uri: str = "LaserEngravingModule",
        timeout_s: float = 10.0,
    ) -> None:
        self.endpoint = endpoint
        self.namespace_uri = namespace_uri
        self.timeout_s = timeout_s
        self.client: Client | None = None
        self.namespace_index: int | None = None

    @property
    def is_connected(self) -> bool:
        return self.client is not None and self.namespace_index is not None

    def connect(self) -> None:
        if self.is_connected:
            return
        client = Client(self.endpoint, timeout=self.timeout_s)
        try:
            client.connect()
            namespace_index = client.get_namespace_index(self.namespace_uri)
        except Exception:
            client.tloop.stop()
            raise
        self.client = client
        self.namespace_index = namespace_index

    def disconnect(self) -> None:
        client = self.client
        self.client = None
        self.namespace_index = None
        if client is None:
            return
        try:
            client.disconnect()
        except Exception:
            client.tloop.stop()
            raise

    def read_status(self) -> LaserStatus:
        client = self._require_client()
        values = client.read_values([self._node(name) for name in STATUS_NODE_NAMES])
        return LaserStatus.from_values(dict(zip(STATUS_NODE_NAMES, values)))

    def list_files(self) -> list[str]:
        values = self._node("ListOfFiles").read_value()
        return [str(value) for value in values if value]

    def run_file(self, filename: str) -> bool:
        return bool(self._call_string("Gcode", "RunFile", filename))

    def get_gcode(self, filename: str) -> str:
        return str(self._call_string("Gcode", "GetGcode", filename))

    def run_code(self, code: str) -> bool:
        return bool(self._call_string("Gcode", "RunCode", code))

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
        values = (variant, title, name, division, job_title, phone, fax, email)
        return bool(
            self._call(
                "Gcode",
                "GenerateGcode",
                *(ua.Variant(value, ua.VariantType.String) for value in values),
            )
        )

    def get_generated_gcode(self) -> str:
        return str(self._call("Gcode", "GetGeneratedGcode"))

    def run_generated_gcode(self) -> bool:
        return bool(self._call("Gcode", "RunGeneratedGcode"))

    def reference(self) -> bool:
        return bool(self._call("Control", "Reference"))

    def reset(self) -> bool:
        return bool(self._call("Control", "Reset"))

    def connect_hardware(self) -> bool:
        return bool(self._call("Control", "Connect"))

    def stop(self) -> bool:
        return bool(self._call("Control", "Stop"))

    def send_command(self, command: str) -> bool:
        return bool(self._call_string("Control", "SendCommand", command))

    def pointer(self, on: bool) -> bool:
        return bool(self._call_boolean("Control", "Pointer", on))

    def fan_control(self, on: bool) -> bool:
        return bool(self._call_boolean("Control", "FanControl", on))

    def set_card_offset(self, x: float, y: float) -> bool:
        return bool(
            self._call(
                "Control",
                "SetCardOffset",
                ua.Variant(float(x), ua.VariantType.Double),
                ua.Variant(float(y), ua.VariantType.Double),
            )
        )

    def move_relative(self, x: float, y: float) -> bool:
        return bool(
            self._call(
                "Move",
                "MoveRelative",
                ua.Variant(float(x), ua.VariantType.Double),
                ua.Variant(float(y), ua.VariantType.Double),
            )
        )

    def move_absolute(self, x: float, y: float, feed: float = 5000) -> bool:
        return bool(
            self._call(
                "Move",
                "MoveAbsolute",
                ua.Variant(float(x), ua.VariantType.Double),
                ua.Variant(float(y), ua.VariantType.Double),
                ua.Variant(float(feed), ua.VariantType.Double),
            )
        )

    def move_actuator_height(self, angle: int) -> bool:
        return bool(self._call_integer("Move", "MoveActuatorHeight", angle))

    def move_actuator_push(self, angle: int) -> bool:
        return bool(self._call_integer("Move", "MoveActuatorPush", angle))

    def push_card_in(self) -> bool:
        return bool(self._call("Move", "PushCardIn"))

    def push_card_out(self) -> bool:
        return bool(self._call("Move", "PushCardOut"))

    def _call_string(
        self,
        object_name: str,
        method_name: str,
        value: str,
    ) -> Any:
        return self._call(
            object_name,
            method_name,
            ua.Variant(str(value), ua.VariantType.String),
        )

    def _call_boolean(
        self,
        object_name: str,
        method_name: str,
        value: bool,
    ) -> Any:
        return self._call(
            object_name,
            method_name,
            ua.Variant(bool(value), ua.VariantType.Boolean),
        )

    def _call_integer(
        self,
        object_name: str,
        method_name: str,
        value: int,
    ) -> Any:
        return self._call(
            object_name,
            method_name,
            ua.Variant(int(value), ua.VariantType.Int64),
        )

    def _call(self, object_name: str, method_name: str, *args: Any) -> Any:
        return self._node(object_name).call_method(self._node(method_name), *args)

    def _node(self, name: str):
        if self.namespace_index is None:
            raise RuntimeError("The OPC UA client is not connected")
        return self._require_client().get_node(
            ua.NodeId(name, self.namespace_index)
        )

    def _require_client(self) -> Client:
        if self.client is None:
            raise RuntimeError("The OPC UA client is not connected")
        return self.client

