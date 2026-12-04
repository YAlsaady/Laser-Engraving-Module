"""Creation of the AAS-aligned laser OPC UA address space."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from asyncua import Server, ua


@dataclass(frozen=True)
class GroupNodes:
    status: Any
    gcode: Any
    control: Any
    move: Any


@dataclass(frozen=True)
class StatusNodes:
    is_connected: Any
    is_mcu_connected: Any
    is_busy: Any
    is_fan_on: Any
    has_error: Any
    error_message: Any
    progress: Any
    count_finished_card: Any
    card_ready_for_engraving: Any
    card_ready_for_removal: Any
    last_job_duration_s: Any
    machine_on_duration_s: Any
    total_engraving_duration_s: Any


@dataclass(frozen=True)
class GCodeNodes:
    list_of_files: Any
    current_job_name: Any
    current_job_source: Any


@dataclass(frozen=True)
class LaserNodes:
    groups: GroupNodes
    status: StatusNodes
    gcode: GCodeNodes


def _localized_text(text: str) -> ua.LocalizedText:
    # asyncua 2.x prevents field assignment after construction, while the
    # keyword-based constructor is also supported by asyncua 1.x.
    return ua.LocalizedText(Text=text, Locale="en")


async def set_description(node: Any, description: str) -> None:
    await node.write_attribute(
        ua.AttributeIds.Description,
        ua.DataValue(
            ua.Variant(
                _localized_text(description),
                ua.VariantType.LocalizedText,
            )
        ),
    )


async def _add_object(
    parent: Any,
    namespace_index: int,
    name: str,
    description: str,
) -> Any:
    node = await parent.add_object(
        ua.NodeId(name, namespace_index),
        ua.QualifiedName(name, namespace_index),
    )
    await set_description(node, description)
    return node


async def _add_variable(
    parent: Any,
    namespace_index: int,
    name: str,
    initial_value: Any,
    variant_type: ua.VariantType,
    description: str,
) -> Any:
    node = await parent.add_variable(
        ua.NodeId(name, namespace_index),
        ua.QualifiedName(name, namespace_index),
        ua.Variant(initial_value, variant_type),
    )
    await set_description(node, description)
    return node


async def create_nodes(server: Server, namespace_index: int) -> LaserNodes:
    objects = server.nodes.objects
    status_group = await _add_object(
        objects,
        namespace_index,
        "Status",
        "Connection, execution, error, card, and runtime state.",
    )
    gcode_group = await _add_object(
        objects,
        namespace_index,
        "Gcode",
        "G-code files, generation, and engraving operations.",
    )
    control_group = await _add_object(
        objects,
        namespace_index,
        "Control",
        "Connection, reset, stop, pointer, and extraction control.",
    )
    move_group = await _add_object(
        objects,
        namespace_index,
        "Move",
        "Laser head, card actuator, and card transport operations.",
    )

    status = StatusNodes(
        is_connected=await _add_variable(
            status_group, namespace_index, "IsConnected", False,
            ua.VariantType.Boolean,
            "True if the USB serial connection to the GRBL controller is open.",
        ),
        is_mcu_connected=await _add_variable(
            status_group, namespace_index, "IsMcuConnected", False,
            ua.VariantType.Boolean,
            "True if the USB serial connection to the auxiliary ESP32 is open.",
        ),
        is_busy=await _add_variable(
            status_group, namespace_index, "IsBusy", False,
            ua.VariantType.Boolean,
            "True while a protected laser or card operation is active.",
        ),
        is_fan_on=await _add_variable(
            status_group, namespace_index, "IsFanOn", False,
            ua.VariantType.Boolean,
            "True while the ESP32 fan output is enabled.",
        ),
        has_error=await _add_variable(
            status_group, namespace_index, "HasError", False,
            ua.VariantType.Boolean,
            "True after an operation failure; use Reset after resolving the cause.",
        ),
        error_message=await _add_variable(
            status_group, namespace_index, "ErrorMessage", "",
            ua.VariantType.String,
            "The most recent latched error including its error class.",
        ),
        progress=await _add_variable(
            status_group, namespace_index, "Progress", 0,
            ua.VariantType.Int64,
            "Current engraving progress from 0 to 100 percent.",
        ),
        count_finished_card=await _add_variable(
            status_group, namespace_index, "CountFinishedCard", 0,
            ua.VariantType.Int64,
            "Number of engraving jobs completed since server start.",
        ),
        card_ready_for_engraving=await _add_variable(
            status_group, namespace_index, "CardReadyForEngraving", False,
            ua.VariantType.Boolean,
            "True after the card insertion sequence completed.",
        ),
        card_ready_for_removal=await _add_variable(
            status_group, namespace_index, "CardReadyForRemoval", False,
            ua.VariantType.Boolean,
            "True after an engraving job completed successfully.",
        ),
        last_job_duration_s=await _add_variable(
            status_group, namespace_index, "LastJobDurationS", 0.0,
            ua.VariantType.Double,
            "Duration of the most recent engraving attempt in seconds.",
        ),
        machine_on_duration_s=await _add_variable(
            status_group, namespace_index, "MachineOnDurationS", 0.0,
            ua.VariantType.Double,
            "Elapsed server-controller runtime in seconds.",
        ),
        total_engraving_duration_s=await _add_variable(
            status_group, namespace_index, "TotalEngravingDurationS", 0.0,
            ua.VariantType.Double,
            "Accumulated engraving attempt duration in seconds.",
        ),
    )

    gcode = GCodeNodes(
        list_of_files=await _add_variable(
            gcode_group, namespace_index, "ListOfFiles", [""],
            ua.VariantType.String,
            "Available G-code files in the configured shared directory.",
        ),
        current_job_name=await _add_variable(
            gcode_group, namespace_index, "CurrentJobName", "",
            ua.VariantType.String,
            "Name of the most recently accepted engraving job.",
        ),
        current_job_source=await _add_variable(
            gcode_group, namespace_index, "CurrentJobSource", "",
            ua.VariantType.String,
            "Source of the job: file, manual, or generated.",
        ),
    )

    return LaserNodes(
        groups=GroupNodes(
            status=status_group,
            gcode=gcode_group,
            control=control_group,
            move=move_group,
        ),
        status=status,
        gcode=gcode,
    )

