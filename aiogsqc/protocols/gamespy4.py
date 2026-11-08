"""GameSpy 4 (also called GameSpy 3 with challenge) UDP query protocol.

Specification: https://minecraft.wiki/w/Query
"""

import asyncio
import os
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from aiogsqc._reader import Reader
from aiogsqc.client import Client
from aiogsqc.errors import QueryResponseInvalidError
from aiogsqc.result import Player, QueryResult
from aiogsqc.transports.udp import UdpSocket


@dataclass(frozen=True, slots=True, kw_only=True)
class GameSpy4Raw:
    info: Mapping[str, str]
    """Server key/value pairs, for example ``hostname``, ``map`` or ``numplayers``."""
    fields: Mapping[str, tuple[str, ...]]
    """Per player value lists keyed by field name without the trailing ``_``."""


class GameSpy4Client(Client[GameSpy4Raw]):
    """Client for servers implementing the GameSpy 4 query protocol."""

    encoding = "utf-8"

    magic: ClassVar[bytes] = b"\xfe\xfd"
    handshake: ClassVar[int] = 0x09
    stat: ClassVar[int] = 0x00
    full_stat_padding: ClassVar[bytes] = b"\x00\x00\x00\x00"
    splitnum_padding: ClassVar[int] = 11

    async def _query(self) -> QueryResult[GameSpy4Raw]:
        session = int.from_bytes(os.urandom(4)) & 0x0F0F0F0F
        session_bytes = session.to_bytes(4)

        async with await UdpSocket.connect(self.host, self.port) as socket:
            async with asyncio.timeout(self.timeout):
                socket.send(self.magic + bytes([self.handshake]) + session_bytes)
                response = await self._receive(socket, self.handshake, session_bytes)
                try:
                    token = int(Reader(response).read_cstring("ascii"))
                except ValueError as error:
                    raise QueryResponseInvalidError(
                        "Invalid challenge token"
                    ) from error

            async with asyncio.timeout(self.timeout):
                started = time.perf_counter()
                token_bytes = token.to_bytes(4, signed=True)
                socket.send(
                    self.magic
                    + bytes([self.stat])
                    + session_bytes
                    + token_bytes
                    + self.full_stat_padding
                )
                response = await self._receive(socket, self.stat, session_bytes)
                latency = time.perf_counter() - started

        return self._build_result(
            self.parse_full_stat(response, self.encoding), latency
        )

    @staticmethod
    async def _receive(socket: UdpSocket, kind: int, session: bytes) -> bytes:
        while True:
            packet = await socket.receive()
            if len(packet) >= 5 and packet[0] == kind and packet[1:5] == session:
                return packet[5:]

    def _build_result(
        self, raw: GameSpy4Raw, latency: float
    ) -> QueryResult[GameSpy4Raw]:
        info = raw.info
        names = raw.fields.get("player")
        password = info.get("password")
        return QueryResult(
            name=info.get("hostname") or None,
            description=None,
            map=info.get("map") or None,
            version=info.get("version") or None,
            player_count=self._coerce_int(info.get("numplayers")) or 0,
            max_players=self._coerce_int(info.get("maxplayers")),
            players=None if names is None else tuple(Player(name=n) for n in names),
            is_password_protected=None
            if password is None
            else password not in ("0", "false"),
            game_port=self._coerce_int(info.get("hostport")),
            latency=latency,
            raw=raw,
        )

    @staticmethod
    def _coerce_int(value: str | None) -> int | None:
        try:
            return int(value) if value is not None else None
        except ValueError:
            return None

    @classmethod
    def parse_full_stat(cls, data: bytes, encoding: str = "utf-8") -> GameSpy4Raw:
        r = Reader(data)
        r.skip(cls.splitnum_padding)

        info: dict[str, str] = {}
        while True:
            key = r.read_cstring(encoding)
            if not key:
                break
            info[key] = r.read_cstring(encoding)

        fields: dict[str, tuple[str, ...]] = {}
        while not r.is_done():
            r.read_u8()  # Section marker, 0x01 for player fields.
            if r.is_done():
                break
            name = r.read_cstring(encoding).rstrip("_")
            if not name:
                break
            r.read_u8()  # Field offset, always 0 for unsplit responses.
            values: list[str] = []
            while not r.is_done():
                value = r.read_cstring(encoding)
                if not value:
                    break
                values.append(value)
            fields[name] = tuple(values)

        return GameSpy4Raw(info=info, fields=fields)
