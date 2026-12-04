"""Read-only connection example for the laser OPC UA server."""

import asyncio

from laser_opcua_client import LaserOpcUaClient


async def main() -> None:
    client = LaserOpcUaClient()
    await client.connect()
    try:
        print(await client.read_status())
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

