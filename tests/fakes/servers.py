"""Fake UDP and TCP servers running on localhost."""

import asyncio
import ssl
from collections.abc import AsyncGenerator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager
from typing import cast

UdpHandler = Callable[[bytes], Iterable[bytes]]
TcpHandler = Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]]


class _UdpServer(asyncio.DatagramProtocol):
    def __init__(self, handler: UdpHandler) -> None:
        self.handler = handler
        self.requests: list[bytes] = []
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = cast(asyncio.DatagramTransport, transport)

    def datagram_received(self, data: bytes, addr: tuple[str | object, ...]) -> None:
        self.requests.append(data)
        assert self.transport is not None
        for response in self.handler(data):
            self.transport.sendto(response, addr)


@asynccontextmanager
async def run_udp_server(
    handler: UdpHandler,
) -> AsyncGenerator[tuple[int, list[bytes]]]:
    """Run a fake UDP server, yielding its port and the list of received requests."""
    loop = asyncio.get_running_loop()
    transport, protocol = await loop.create_datagram_endpoint(
        lambda: _UdpServer(handler), local_addr=("127.0.0.1", 0)
    )
    try:
        yield transport.get_extra_info("sockname")[1], protocol.requests
    finally:
        transport.close()


@asynccontextmanager
async def run_tcp_server(
    handler: TcpHandler, *, tls: ssl.SSLContext | None = None
) -> AsyncGenerator[int]:
    """Run a fake TCP server, yielding its port."""

    async def run_handler(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            await handler(reader, writer)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(run_handler, "127.0.0.1", 0, ssl=tls)
    try:
        yield server.sockets[0].getsockname()[1]
    finally:
        server.close()
