"""Executable OPC UA server for the laser engraving module."""

from __future__ import annotations

import asyncio
import logging

from asyncua import Server, ua

from laser_control import LaserController

from .config import CONFIG, ServerConfig
from .methods import register_methods
from .nodes import LaserNodes, create_nodes
from .updater import update_loop


logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def _initialise_asyncua(server: Server) -> None:
    """Initialise asyncua reliably, including Python 3.14 task scheduling."""

    task = asyncio.create_task(server.init())
    while not task.done():
        await asyncio.sleep(0.01)
    task.result()


async def build_server(
    config: ServerConfig = CONFIG,
    controller: LaserController | None = None,
) -> tuple[Server, LaserController, LaserNodes, int]:
    laser = controller or LaserController(
        grbl_port=config.grbl_port,
        auxiliary_port=config.auxiliary_port,
        baudrate=config.baudrate,
        gcode_dir=config.gcode_dir,
        asset_dir=config.asset_dir,
        dummy=config.dummy,
        post_job_delay_s=config.post_job_delay_s,
    )
    if config.auto_connect:
        connected = await asyncio.to_thread(laser.connect)
        if not connected:
            logger.warning(
                "Laser hardware connection failed; the OPC UA server will remain "
                "available and publish HasError/ErrorMessage"
            )

    server = Server()
    await _initialise_asyncua(server)
    server.set_endpoint(config.opcua_endpoint)
    server.set_server_name(config.opcua_server_name)
    server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    server.set_identity_tokens([ua.AnonymousIdentityToken])
    namespace_index = await server.register_namespace(config.opcua_namespace)
    nodes = await create_nodes(server, namespace_index)
    await register_methods(nodes, laser, namespace_index)
    return server, laser, nodes, namespace_index


async def async_main(config: ServerConfig = CONFIG) -> None:
    server, controller, nodes, _namespace_index = await build_server(config)
    logger.info("Starting laser OPC UA server at %s", config.opcua_endpoint)

    try:
        async with server:
            await update_loop(nodes, controller, config.update_interval_s)
    finally:
        await asyncio.to_thread(controller.stop)
        await asyncio.to_thread(controller.wait_until_idle, 5.0)
        await asyncio.to_thread(controller.disconnect)
        logger.info("Laser connections closed")


def main() -> None:
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        logger.info("Laser OPC UA server stopped by operator")


if __name__ == "__main__":
    main()

