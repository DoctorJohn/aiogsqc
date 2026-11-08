import asyncio

import pytest

from aiogsqc import EcoClient, MindustryClient, QueryConnectionError
from tests.fakes.servers import run_tcp_server, run_udp_server


async def close(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    writer.close()


async def test_closed_tcp_port_raises_connection_error():
    async with run_tcp_server(close) as port:
        pass  # The server is closed again, so the port refuses connections.
    with pytest.raises(QueryConnectionError):
        await EcoClient("127.0.0.1", port).query()


async def test_closed_udp_port_raises_connection_error():
    async with run_udp_server(lambda request: []) as (port, _):
        pass
    with pytest.raises(QueryConnectionError):
        await MindustryClient("127.0.0.1", port).query()
