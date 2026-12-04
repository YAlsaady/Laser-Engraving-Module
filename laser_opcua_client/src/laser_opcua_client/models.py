"""Shared client-side data models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


STATUS_NODE_NAMES = (
    "IsConnected",
    "IsMcuConnected",
    "IsBusy",
    "IsFanOn",
    "HasError",
    "ErrorMessage",
    "Progress",
    "CountFinishedCard",
    "CardReadyForEngraving",
    "CardReadyForRemoval",
    "LastJobDurationS",
    "MachineOnDurationS",
    "TotalEngravingDurationS",
)


@dataclass(frozen=True)
class LaserStatus:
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

    @classmethod
    def from_values(cls, values: dict[str, Any]) -> "LaserStatus":
        return cls(
            is_connected=bool(values["IsConnected"]),
            is_mcu_connected=bool(values["IsMcuConnected"]),
            is_busy=bool(values["IsBusy"]),
            is_fan_on=bool(values["IsFanOn"]),
            has_error=bool(values["HasError"]),
            error_message=str(values["ErrorMessage"]),
            progress=int(values["Progress"]),
            count_finished_card=int(values["CountFinishedCard"]),
            card_ready_for_engraving=bool(values["CardReadyForEngraving"]),
            card_ready_for_removal=bool(values["CardReadyForRemoval"]),
            last_job_duration_s=float(values["LastJobDurationS"]),
            machine_on_duration_s=float(values["MachineOnDurationS"]),
            total_engraving_duration_s=float(values["TotalEngravingDurationS"]),
        )

