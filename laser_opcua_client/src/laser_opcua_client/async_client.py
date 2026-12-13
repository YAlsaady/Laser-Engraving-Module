"""Asynchronous client for service and order-execution integrations."""

from __future__ import annotations

from typing import Any

from asyncua import Client, ua

from .models import LaserStatus, STATUS_NODE_NAMES


class LaserOpcUaClient:
    def __init__(
        self,
        endpoint: str = "opc.tcp://localhost:4840/laser/",
        namespace_uri: str = "LaserEngravingModule",
    ) -> None:
        self.endpoint = endpoint
        self.namespace_uri = namespace_uri
        self.client = Client(url=endpoint)
        self.namespace_index: int | None = None

    async def connect(self) -> None:
        await self.client.connect()
        self.namespace_index = await self.client.get_namespace_index(
            self.namespace_uri
        )

    async def disconnect(self) -> None:
        await self.client.disconnect()
        self.namespace_index = None

    async def read_status(self) -> LaserStatus:
        nodes = [self._node(name) for name in STATUS_NODE_NAMES]
        values = await self.client.read_values(nodes)
        return LaserStatus.from_values(dict(zip(STATUS_NODE_NAMES, values)))

    async def list_files(self) -> list[str]:
        values = await self._node("ListOfFiles").read_value()
        return [str(value) for value in values if value]

    async def run_file(self, filename: str) -> bool:
        return bool(await self._call_string("Gcode", "RunFile", filename))

    async def get_gcode(self, filename: str) -> str:
        return str(await self._call_string("Gcode", "GetGcode", filename))

    async def run_code(self, code: str) -> bool:
        return bool(await self._call_string("Gcode", "RunCode", code))

    async def generate_gcode(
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
            await self._call(
                "Gcode",
                "GenerateGcode",
                *(ua.Variant(value, ua.VariantType.String) for value in values),
            )
        )

    async def get_generated_gcode(self) -> str:
        return str(await self._call("Gcode", "GetGeneratedGcode"))

    async def run_generated_gcode(self) -> bool:
        return bool(await self._call("Gcode", "RunGeneratedGcode"))

    async def reference(self) -> bool:
        return bool(await self._call("Control", "Reference"))

    async def reset(self) -> bool:
        return bool(await self._call("Control", "Reset"))

    async def connect_hardware(self) -> bool:
        return bool(await self._call("Control", "Connect"))

    async def stop(self) -> bool:
        return bool(await self._call("Control", "Stop"))

    async def send_command(self, command: str) -> bool:
        return bool(await self._call_string("Control", "SendCommand", command))

    async def pointer(self, on: bool) -> bool:
        return bool(await self._call_boolean("Control", "Pointer", on))

    async def fan_control(self, on: bool) -> bool:
        return bool(await self._call_boolean("Control", "FanControl", on))

    async def set_card_offset(self, x: float, y: float) -> bool:
        return bool(
            await self._call(
                "Control",
                "SetCardOffset",
                ua.Variant(float(x), ua.VariantType.Double),
                ua.Variant(float(y), ua.VariantType.Double),
            )
        )

    async def move_relative(self, x: float, y: float) -> bool:
        return bool(
            await self._call(
                "Move",
                "MoveRelative",
                ua.Variant(float(x), ua.VariantType.Double),
                ua.Variant(float(y), ua.VariantType.Double),
            )
        )

    async def move_absolute(self, x: float, y: float, feed: float = 5000) -> bool:
        return bool(
            await self._call(
                "Move",
                "MoveAbsolute",
                ua.Variant(float(x), ua.VariantType.Double),
                ua.Variant(float(y), ua.VariantType.Double),
                ua.Variant(float(feed), ua.VariantType.Double),
            )
        )

    async def move_actuator_height(self, angle: int) -> bool:
        return bool(await self._call_integer("Move", "MoveActuatorHeight", angle))

    async def move_actuator_push(self, angle: int) -> bool:
        return bool(await self._call_integer("Move", "MoveActuatorPush", angle))

    async def push_card_in(self) -> bool:
        return bool(await self._call("Move", "PushCardIn"))

    async def push_card_out(self) -> bool:
        return bool(await self._call("Move", "PushCardOut"))

    async def _call_string(
        self,
        object_name: str,
        method_name: str,
        value: str,
    ) -> Any:
        return await self._call(
            object_name,
            method_name,
            ua.Variant(str(value), ua.VariantType.String),
        )

    async def _call_boolean(
        self,
        object_name: str,
        method_name: str,
        value: bool,
    ) -> Any:
        return await self._call(
            object_name,
            method_name,
            ua.Variant(bool(value), ua.VariantType.Boolean),
        )

    async def _call_integer(
        self,
        object_name: str,
        method_name: str,
        value: int,
    ) -> Any:
        return await self._call(
            object_name,
            method_name,
            ua.Variant(int(value), ua.VariantType.Int64),
        )

    async def _call(self, object_name: str, method_name: str, *args: Any) -> Any:
        return await self._node(object_name).call_method(
            self._node(method_name),
            *args,
        )

    def _node(self, name: str):
        if self.namespace_index is None:
            raise RuntimeError("The OPC UA client is not connected")
        return self.client.get_node(ua.NodeId(name, self.namespace_index))

