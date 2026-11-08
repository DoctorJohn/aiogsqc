"""Source RCON protocol, used by many games for remote administration.

Specification: https://developer.valvesoftware.com/wiki/Source_RCON_Protocol
"""

import asyncio
import itertools
import struct
from types import TracebackType
from typing import ClassVar, Self, TypeVar

from aiogsqc.client import DEFAULT_TIMEOUT, Client
from aiogsqc.errors import QueryAuthenticationError, QueryResponseInvalidError

RawT = TypeVar("RawT")


class RconConnection:
    """An authenticated Source RCON session."""

    serverdata_auth: ClassVar[int] = 3
    serverdata_auth_response: ClassVar[int] = 2
    serverdata_execcommand: ClassVar[int] = 2
    serverdata_response_value: ClassVar[int] = 0
    max_packet_size: ClassVar[int] = 1024 * 1024

    def __init__(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, timeout: float
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._timeout = timeout
        self._ids = itertools.count(1)

    @classmethod
    async def open(cls, host: str, port: int, password: str, *, timeout: float) -> Self:
        async with asyncio.timeout(timeout):
            reader, writer = await asyncio.open_connection(host, port)
        connection = cls(reader, writer, timeout)
        try:
            await connection._authenticate(password)
        except BaseException:
            await connection.close()
            raise
        return connection

    async def _authenticate(self, password: str) -> None:
        request_id = next(self._ids)
        async with asyncio.timeout(self._timeout):
            await self._send(request_id, self.serverdata_auth, password)
            while True:
                response_id, kind, _ = await self._read_packet()
                if kind != self.serverdata_auth_response:
                    continue  # Some servers send an empty response value first.
                if response_id == -1:
                    raise QueryAuthenticationError("RCON password was rejected")
                if response_id == request_id:
                    return

    async def execute(self, command: str) -> str:
        """Run a command and return its output."""
        request_id = next(self._ids)
        async with asyncio.timeout(self._timeout):
            await self._send(request_id, self.serverdata_execcommand, command)
            while True:
                response_id, kind, body = await self._read_packet()
                if response_id == request_id and kind == self.serverdata_response_value:
                    return body

    async def _send(self, request_id: int, kind: int, body: str) -> None:
        payload = struct.pack("<ii", request_id, kind) + body.encode() + b"\x00\x00"
        self._writer.write(struct.pack("<i", len(payload)) + payload)
        await self._writer.drain()

    async def _read_packet(self) -> tuple[int, int, str]:
        (size,) = struct.unpack("<i", await self._reader.readexactly(4))
        if not 10 <= size <= self.max_packet_size:
            raise QueryResponseInvalidError(f"Invalid RCON packet size {size}")
        data = await self._reader.readexactly(size)
        request_id, kind = struct.unpack("<ii", data[:8])
        body = data[8:].rstrip(b"\x00").decode("utf-8", errors="replace")
        return request_id, kind, body

    async def close(self) -> None:
        self._writer.close()
        try:
            await self._writer.wait_closed()
        except OSError:
            pass

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()


class RconClient(Client[RawT]):
    """Base class for clients that gather server information through Source RCON.

    :param password: The server's RCON password.
    """

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        password: str,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        super().__init__(host, port, timeout=timeout)
        self.password = password

    async def _open(self) -> RconConnection:
        """Open an authenticated RCON session, use it as an async context manager."""
        return await RconConnection.open(
            self.host, self.port, self.password, timeout=self.timeout
        )
