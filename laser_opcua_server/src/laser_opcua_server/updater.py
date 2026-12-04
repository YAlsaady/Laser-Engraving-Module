"""Periodic publication of the controller snapshot to OPC UA variables."""

from __future__ import annotations

import asyncio
import logging

from asyncua import ua

from laser_control import LaserController

from .nodes import LaserNodes


logger = logging.getLogger(__name__)


async def _write(node, value, variant_type: ua.VariantType) -> None:
    await node.write_value(ua.Variant(value, variant_type))


async def update_once(nodes: LaserNodes, controller: LaserController) -> None:
    state = controller.snapshot()
    await _write(nodes.status.is_connected, state.is_connected, ua.VariantType.Boolean)
    await _write(nodes.status.is_mcu_connected, state.is_mcu_connected, ua.VariantType.Boolean)
    await _write(nodes.status.is_busy, state.is_busy, ua.VariantType.Boolean)
    await _write(nodes.status.is_fan_on, state.is_fan_on, ua.VariantType.Boolean)
    await _write(nodes.status.has_error, state.has_error, ua.VariantType.Boolean)
    await _write(nodes.status.error_message, state.error_message, ua.VariantType.String)
    await _write(nodes.status.progress, state.progress, ua.VariantType.Int64)
    await _write(
        nodes.status.count_finished_card,
        state.count_finished_card,
        ua.VariantType.Int64,
    )
    await _write(
        nodes.status.card_ready_for_engraving,
        state.card_ready_for_engraving,
        ua.VariantType.Boolean,
    )
    await _write(
        nodes.status.card_ready_for_removal,
        state.card_ready_for_removal,
        ua.VariantType.Boolean,
    )
    await _write(
        nodes.status.last_job_duration_s,
        state.last_job_duration_s,
        ua.VariantType.Double,
    )
    await _write(
        nodes.status.machine_on_duration_s,
        state.machine_on_duration_s,
        ua.VariantType.Double,
    )
    await _write(
        nodes.status.total_engraving_duration_s,
        state.total_engraving_duration_s,
        ua.VariantType.Double,
    )
    await _write(
        nodes.gcode.list_of_files,
        controller.list_files() or [""],
        ua.VariantType.String,
    )
    await _write(
        nodes.gcode.current_job_name,
        state.current_job_name,
        ua.VariantType.String,
    )
    await _write(
        nodes.gcode.current_job_source,
        state.current_job_source,
        ua.VariantType.String,
    )


async def update_loop(
    nodes: LaserNodes,
    controller: LaserController,
    update_interval_s: float,
) -> None:
    while True:
        try:
            await update_once(nodes, controller)
        except Exception:
            logger.exception("Could not publish the laser state to OPC UA")
        await asyncio.sleep(max(0.05, update_interval_s))

