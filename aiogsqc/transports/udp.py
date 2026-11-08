import asyncio
from types import TracebackType
from typing import Self


class _DatagramQueue(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes | Exception] = asyncio.Queue()

    def datagram_received(self, data: bytes, addr: tuple[str | object, ...]) -> None:
        self.queue.put_nowait(data)

    def error_received(self, exc: Exception) -> None:
        self.queue.put_nowait(exc)


class UdpSocket:
    """A UDP socket connected to a single remote peer.

    Connecting filters out datagrams from other hosts and surfaces ICMP errors such
    as "port unreachable" as :class:`ConnectionRefusedError` on :meth:`receive`.
    """

    def __init__(
        self, transport: asyncio.DatagramTransport, protocol: _DatagramQueue
    ) -> None:
        self._transport = transport
        self._protocol = protocol

    @classmethod
    async def connect(cls, host: str, port: int) -> Self:
        loop = asyncio.get_running_loop()
        transport, protocol = await loop.create_datagram_endpoint(
            _DatagramQueue, remote_addr=(host, port)
        )
        return cls(transport, protocol)

    def send(self, data: bytes) -> None:
        self._transport.sendto(data)

    async def receive(self) -> bytes:
        item = await self._protocol.queue.get()
        if isinstance(item, Exception):
            raise item
        return item

    def close(self) -> None:
        self._transport.close()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
