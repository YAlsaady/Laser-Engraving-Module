"""Environment-based configuration for the laser OPC UA server."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _boolean(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    value = raw_value.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ValueError(
        f"{name} must be one of true/false, yes/no, on/off, or 1/0"
    )


@dataclass(frozen=True)
class ServerConfig:
    opcua_endpoint: str
    opcua_namespace: str
    opcua_server_name: str
    update_interval_s: float
    grbl_port: str
    auxiliary_port: str
    baudrate: int
    gcode_dir: Path
    asset_dir: Path
    dummy: bool
    auto_connect: bool
    post_job_delay_s: float

    @classmethod
    def from_environment(cls) -> "ServerConfig":
        module_root = Path(__file__).resolve().parents[3]
        return cls(
            opcua_endpoint=os.getenv(
                "LASER_OPCUA_ENDPOINT",
                "opc.tcp://0.0.0.0:4840/laser/",
            ),
            opcua_namespace=os.getenv(
                "LASER_OPCUA_NAMESPACE",
                "LaserEngravingModule",
            ),
            opcua_server_name=os.getenv(
                "LASER_OPCUA_SERVER_NAME",
                "Digital Factory Laser Engraving Module",
            ),
            update_interval_s=float(os.getenv("LASER_UPDATE_INTERVAL_S", "0.25")),
            grbl_port=os.getenv("LASER_GRBL_PORT", "/dev/ttyUSB2"),
            auxiliary_port=os.getenv("LASER_AUX_PORT", "/dev/ttyUSB1"),
            baudrate=int(os.getenv("LASER_SERIAL_BAUDRATE", "115200")),
            gcode_dir=Path(
                os.getenv("LASER_GCODE_DIR", str(module_root / "gcode" / "shared"))
            ).expanduser(),
            asset_dir=Path(
                os.getenv(
                    "LASER_GCODE_ASSET_DIR",
                    str(module_root / "gcode" / "generation"),
                )
            ).expanduser(),
            dummy=_boolean("LASER_DUMMY", False),
            auto_connect=_boolean("LASER_AUTO_CONNECT", True),
            post_job_delay_s=float(os.getenv("LASER_POST_JOB_DELAY_S", "5.0")),
        )


CONFIG = ServerConfig.from_environment()

