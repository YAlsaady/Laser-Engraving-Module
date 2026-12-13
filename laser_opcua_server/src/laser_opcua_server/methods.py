"""OPC UA method bindings for the laser controller."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from asyncua import ua
from asyncua.common.methods import uamethod

from laser_control import LaserController

from .nodes import LaserNodes, set_description


logger = logging.getLogger(__name__)


def _argument(name: str, data_type: int, description: str) -> ua.Argument:
    # Construct OPC UA dataclasses atomically. Some asyncua releases reject
    # field assignment after an instance has been created.
    return ua.Argument(
        Name=name,
        DataType=ua.NodeId(data_type),
        ValueRank=-1,
        Description=ua.LocalizedText(Text=description, Locale="en"),
    )


def _success_output(description: str) -> ua.Argument:
    return _argument("Success", ua.ObjectIds.Boolean, description)


async def _run_bool(function: Callable, *args: Any) -> bool:
    try:
        return bool(await asyncio.to_thread(function, *args))
    except Exception as exc:
        logger.exception("Laser OPC UA method failed: %s", exc)
        return False


async def _run_string(function: Callable, *args: Any) -> str:
    try:
        return str(await asyncio.to_thread(function, *args))
    except Exception as exc:
        logger.exception("Laser OPC UA method failed: %s", exc)
        return ""


async def _add_method(
    parent: Any,
    namespace_index: int,
    name: str,
    method: Callable,
    input_arguments: list[ua.Argument],
    output_arguments: list[ua.Argument],
    description: str,
) -> Any:
    node = await parent.add_method(
        ua.NodeId(name, namespace_index),
        ua.QualifiedName(name, namespace_index),
        method,
        input_arguments,
        output_arguments,
    )
    await set_description(node, description)
    return node


async def register_methods(
    nodes: LaserNodes,
    controller: LaserController,
    namespace_index: int,
) -> None:
    @uamethod
    async def reference(parent) -> bool:
        return await _run_bool(controller.reference)

    @uamethod
    async def reset(parent) -> bool:
        return await _run_bool(controller.reset)

    @uamethod
    async def send_command(parent, command: str) -> bool:
        return await _run_bool(controller.send_command, str(command))

    @uamethod
    async def set_card_offset(parent, x: float, y: float) -> bool:
        return await _run_bool(controller.set_card_offset, float(x), float(y))

    @uamethod
    async def connect(parent) -> bool:
        return await _run_bool(controller.connect)

    @uamethod
    async def stop(parent) -> bool:
        return await _run_bool(controller.stop)

    @uamethod
    async def pointer(parent, on: bool) -> bool:
        return await _run_bool(controller.pointer, bool(on))

    @uamethod
    async def fan_control(parent, on: bool) -> bool:
        return await _run_bool(controller.fan_control, bool(on))

    @uamethod
    async def run_file(parent, filename: str) -> bool:
        return await _run_bool(controller.run_file, str(filename))

    @uamethod
    async def get_gcode(parent, filename: str) -> str:
        return await _run_string(controller.get_gcode, str(filename))

    @uamethod
    async def run_code(parent, code: str) -> bool:
        return await _run_bool(controller.run_code, str(code))

    @uamethod
    async def generate_gcode(
        parent,
        variant: str,
        title: str,
        name: str,
        division: str,
        job_title: str,
        phone: str,
        fax: str,
        email: str,
    ) -> bool:
        return await _run_bool(
            controller.generate_gcode,
            str(variant),
            str(title),
            str(name),
            str(division),
            str(job_title),
            str(phone),
            str(fax),
            str(email),
        )

    @uamethod
    async def get_generated_gcode(parent) -> str:
        return await _run_string(controller.get_generated_gcode)

    @uamethod
    async def run_generated_gcode(parent) -> bool:
        return await _run_bool(controller.run_generated_gcode)

    @uamethod
    async def move_actuator_height(parent, angle: int) -> bool:
        return await _run_bool(controller.move_actuator_height, int(angle))

    @uamethod
    async def move_actuator_push(parent, angle: int) -> bool:
        return await _run_bool(controller.move_actuator_push, int(angle))

    @uamethod
    async def move_relative(parent, x: float, y: float) -> bool:
        return await _run_bool(controller.move_relative, float(x), float(y))

    @uamethod
    async def move_absolute(parent, x: float, y: float, feed: float) -> bool:
        return await _run_bool(
            controller.move_absolute,
            float(x),
            float(y),
            float(feed),
        )

    @uamethod
    async def push_card_in(parent) -> bool:
        return await _run_bool(controller.push_card_in)

    @uamethod
    async def push_card_out(parent) -> bool:
        return await _run_bool(controller.push_card_out)

    boolean_output = [_success_output("True if the operation was accepted.")]
    string_output = [
        _argument("Gcode", ua.ObjectIds.String, "The requested G-code text.")
    ]

    await _add_method(
        nodes.groups.control,
        namespace_index,
        "Reference",
        reference,
        [],
        boolean_output,
        "Raise the card actuator and start GRBL homing.",
    )
    await _add_method(
        nodes.groups.control,
        namespace_index,
        "Reset",
        reset,
        [],
        boolean_output,
        "Stop queued motion, disable the fan, and clear the latched error.",
    )
    await _add_method(
        nodes.groups.control,
        namespace_index,
        "SendCommand",
        send_command,
        [_argument("Command", ua.ObjectIds.String, "One GRBL command line.")],
        boolean_output,
        "Send one command to GRBL in the protected background worker.",
    )
    await _add_method(
        nodes.groups.control,
        namespace_index,
        "SetCardOffset",
        set_card_offset,
        [
            _argument("X", ua.ObjectIds.Double, "Card origin X offset."),
            _argument("Y", ua.ObjectIds.Double, "Card origin Y offset."),
        ],
        boolean_output,
        "Set the card origin used by generation and preview rendering.",
    )
    await _add_method(
        nodes.groups.control,
        namespace_index,
        "Connect",
        connect,
        [],
        boolean_output,
        "Open and verify the GRBL and ESP32 USB serial connections.",
    )
    await _add_method(
        nodes.groups.control,
        namespace_index,
        "Stop",
        stop,
        [],
        boolean_output,
        "Cancel the current operation, stop GRBL motion, and disable extraction.",
    )
    await _add_method(
        nodes.groups.control,
        namespace_index,
        "Pointer",
        pointer,
        [_argument("On", ua.ObjectIds.Boolean, "Requested pointer state.")],
        boolean_output,
        "Enable or disable the low-power positioning pointer.",
    )
    await _add_method(
        nodes.groups.control,
        namespace_index,
        "FanControl",
        fan_control,
        [_argument("State", ua.ObjectIds.Boolean, "Requested extraction fan state.")],
        boolean_output,
        "Control the fan output through the USB-connected ESP32.",
    )

    await _add_method(
        nodes.groups.gcode,
        namespace_index,
        "RunFile",
        run_file,
        [_argument("FileName", ua.ObjectIds.String, "File inside the shared G-code directory.")],
        boolean_output,
        "Validate and execute a G-code file.",
    )
    await _add_method(
        nodes.groups.gcode,
        namespace_index,
        "GetGcode",
        get_gcode,
        [_argument("FileName", ua.ObjectIds.String, "File inside the shared G-code directory.")],
        string_output,
        "Read a G-code file without executing it.",
    )
    await _add_method(
        nodes.groups.gcode,
        namespace_index,
        "RunCode",
        run_code,
        [_argument("Gcode", ua.ObjectIds.String, "Complete G-code text.")],
        boolean_output,
        "Execute directly supplied G-code.",
    )
    await _add_method(
        nodes.groups.gcode,
        namespace_index,
        "GenerateGcode",
        generate_gcode,
        [
            _argument("Variant", ua.ObjectIds.String, "Card template name."),
            _argument("Title", ua.ObjectIds.String, "Person title."),
            _argument("Name", ua.ObjectIds.String, "Person name."),
            _argument("Division", ua.ObjectIds.String, "Organisation division."),
            _argument("JobTitle", ua.ObjectIds.String, "Job title."),
            _argument("Phone", ua.ObjectIds.String, "Phone text."),
            _argument("Fax", ua.ObjectIds.String, "Fax text."),
            _argument("Email", ua.ObjectIds.String, "Email address."),
        ],
        boolean_output,
        "Generate personalised G-code from a stored card template.",
    )
    await _add_method(
        nodes.groups.gcode,
        namespace_index,
        "GetGeneratedGcode",
        get_generated_gcode,
        [],
        string_output,
        "Return the most recently generated G-code.",
    )
    await _add_method(
        nodes.groups.gcode,
        namespace_index,
        "RunGeneratedGcode",
        run_generated_gcode,
        [],
        boolean_output,
        "Execute the most recently generated G-code.",
    )

    await _add_method(
        nodes.groups.move,
        namespace_index,
        "MoveActuatorHeight",
        move_actuator_height,
        [_argument("Angle", ua.ObjectIds.Int64, "Height actuator angle from 0 to 270 degrees.")],
        boolean_output,
        "Move the height actuator.",
    )
    await _add_method(
        nodes.groups.move,
        namespace_index,
        "MoveActuatorPush",
        move_actuator_push,
        [_argument("Angle", ua.ObjectIds.Int64, "Push actuator angle from 0 to 270 degrees.")],
        boolean_output,
        "Move the card push actuator.",
    )
    await _add_method(
        nodes.groups.move,
        namespace_index,
        "MoveRelative",
        move_relative,
        [
            _argument("X", ua.ObjectIds.Double, "Relative X movement."),
            _argument("Y", ua.ObjectIds.Double, "Relative Y movement."),
        ],
        boolean_output,
        "Jog the laser head relative to its current position.",
    )
    await _add_method(
        nodes.groups.move,
        namespace_index,
        "MoveAbsolute",
        move_absolute,
        [
            _argument("X", ua.ObjectIds.Double, "Absolute X target."),
            _argument("Y", ua.ObjectIds.Double, "Absolute Y target."),
            _argument("Feed", ua.ObjectIds.Double, "Movement feed rate."),
        ],
        boolean_output,
        "Jog the laser head to an absolute position.",
    )
    await _add_method(
        nodes.groups.move,
        namespace_index,
        "PushCardIn",
        push_card_in,
        [],
        boolean_output,
        "Move a card from the external loading position into the engraving position.",
    )
    await _add_method(
        nodes.groups.move,
        namespace_index,
        "PushCardOut",
        push_card_out,
        [],
        boolean_output,
        "Move a card from the engraving position to the external removal position.",
    )

