"""Minecraft: Java Edition.

Server List Ping: https://minecraft.wiki/w/Java_Edition_protocol/Server_List_Ping
"""

import asyncio
import json
import os
import struct
import time
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, ClassVar

from aiogsqc._reader import Reader, encode_varint
from aiogsqc._text import clean, flatten_chat_component, strip_section_codes
from aiogsqc.client import Client
from aiogsqc.errors import QueryConnectionError, QueryResponseInvalidError
from aiogsqc.protocols.gamespy4 import GameSpy4Client, GameSpy4Raw
from aiogsqc.result import Player, QueryResult


@dataclass(frozen=True, slots=True, kw_only=True)
class MinecraftJavaPlayer:
    name: str
    id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class MinecraftJavaRaw:
    legacy: bool
    """``True`` if the server only answered the pre 1.7 legacy ping."""
    version_name: str | None
    protocol: int | None
    motd: Any
    """Message of the day, a string or JSON text component."""
    players_online: int
    players_max: int
    players_sample: tuple[MinecraftJavaPlayer, ...] | None
    favicon: str | None
    """PNG data URI of the server icon."""
    status: Mapping[str, Any]
    """The complete status JSON, including mod loader data such as ``forgeData``."""


class MinecraftJavaClient(Client[MinecraftJavaRaw]):
    """Minecraft: Java Edition, including Spigot, Paper, Forge and other server software.

    Uses the Server List Ping of Minecraft 1.7 and later and falls back to the legacy
    ping for older servers, which also covers the 2013 "2.0" April Fools edition.
    Player names are a sample of at most 12 players chosen by the server. Use
    :class:`MinecraftJavaQueryClient` for the full list if ``enable-query`` is on.
    """

    default_port = 25565

    status_protocol_version: ClassVar[int] = -1
    """By convention -1 is sent when the client does not know which version to use."""
    legacy_protocol_version: ClassVar[int] = 74
    """1.6.2, any value works for a legacy ping."""
    legacy_ping_channel: ClassVar[str] = "MC|PingHost"
    max_packet_size: ClassVar[int] = 2 * 1024 * 1024

    async def _query(self) -> QueryResult[MinecraftJavaRaw]:
        try:
            raw, latency = await self._query_server_list_ping()
        except (
            QueryResponseInvalidError,
            QueryConnectionError,
            asyncio.IncompleteReadError,
            OSError,
        ):
            # Servers before 1.7 do not understand the handshake and close the connection.
            raw, latency = await self._query_legacy_ping()
        return self._build_result(raw, latency)

    async def _query_server_list_ping(self) -> tuple[MinecraftJavaRaw, float]:
        async with asyncio.timeout(self.timeout):
            reader, writer = await asyncio.open_connection(self.host, self.port)
            try:
                handshake = (
                    encode_varint(self.status_protocol_version)
                    + self._encode_string(self.host)
                    + struct.pack(">H", self.port)
                    + encode_varint(1)  # Next state: status.
                )
                started = time.perf_counter()
                writer.write(
                    self._encode_packet(0x00, handshake) + self._encode_packet(0x00)
                )
                await writer.drain()

                packet = await self._read_packet(reader)
                latency = time.perf_counter() - started
                if packet.read_varint() != 0x00:
                    raise QueryResponseInvalidError("Expected a status response")
                length = packet.read_varint()
                text = packet.read(length).decode("utf-8", errors="replace")

                latency = await self._measure_latency(reader, writer, latency)
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass

        try:
            status = json.loads(text)
        except ValueError as error:
            raise QueryResponseInvalidError(
                f"Status is not valid JSON: {error}"
            ) from error
        if not isinstance(status, dict):
            raise QueryResponseInvalidError("Status is not a JSON object")
        return self.parse_status(status), latency

    @classmethod
    async def _measure_latency(
        cls, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, fallback: float
    ) -> float:
        """Measure latency with a ping packet, keeping the fallback if unsupported."""
        payload = os.urandom(8)
        try:
            started = time.perf_counter()
            writer.write(cls._encode_packet(0x01, payload))
            await writer.drain()
            packet = await cls._read_packet(reader)
            if packet.read_varint() == 0x01 and packet.read(8) == payload:
                return time.perf_counter() - started
        except (QueryResponseInvalidError, asyncio.IncompleteReadError, OSError):
            pass
        return fallback

    async def _query_legacy_ping(self) -> tuple[MinecraftJavaRaw, float]:
        host = self.host.encode("utf-16-be")
        channel = self.legacy_ping_channel.encode("utf-16-be")
        plugin_data = (
            bytes([self.legacy_protocol_version])
            + struct.pack(">h", len(self.host))
            + host
            + struct.pack(">i", self.port)
        )
        request = (
            b"\xfe\x01\xfa"
            + struct.pack(">h", len(channel) // 2)
            + channel
            + struct.pack(">h", len(plugin_data))
            + plugin_data
        )

        async with asyncio.timeout(self.timeout):
            reader, writer = await asyncio.open_connection(self.host, self.port)
            try:
                started = time.perf_counter()
                writer.write(request)
                await writer.drain()
                header = await reader.readexactly(3)
                latency = time.perf_counter() - started
                if header[0] != 0xFF:
                    raise QueryResponseInvalidError("Expected a legacy kick packet")
                (length,) = struct.unpack(">H", header[1:])
                text = (await reader.readexactly(length * 2)).decode(
                    "utf-16-be", errors="replace"
                )
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass

        return self.parse_legacy_ping(text), latency

    def _build_result(
        self, raw: MinecraftJavaRaw, latency: float
    ) -> QueryResult[MinecraftJavaRaw]:
        players = None
        if raw.players_sample is not None:
            players = tuple(Player(name=p.name) for p in raw.players_sample)
        elif raw.players_online == 0:
            players = ()
        return QueryResult(
            name=None,
            description=clean(strip_section_codes(flatten_chat_component(raw.motd))),
            map=None,
            version=raw.version_name,
            player_count=raw.players_online,
            max_players=raw.players_max,
            players=players,
            is_password_protected=None,
            game_port=None,
            latency=latency,
            raw=raw,
        )

    @classmethod
    def parse_status(cls, status: dict[str, Any]) -> MinecraftJavaRaw:
        """Parse the JSON status of a Server List Ping response."""
        version = status.get("version")
        version = version if isinstance(version, dict) else {}
        players = status.get("players")
        players = players if isinstance(players, dict) else {}

        sample = None
        if isinstance(players.get("sample"), list):
            sample = tuple(
                MinecraftJavaPlayer(
                    name=str(entry.get("name", "")), id=str(entry.get("id", ""))
                )
                for entry in players["sample"]
                if isinstance(entry, dict) and entry.get("name")
            )

        protocol = version.get("protocol")
        favicon = status.get("favicon")
        return MinecraftJavaRaw(
            legacy=False,
            version_name=str(version["name"]) if "name" in version else None,
            protocol=protocol if isinstance(protocol, int) else None,
            motd=status.get("description", ""),
            players_online=cls._coerce_int(players.get("online")),
            players_max=cls._coerce_int(players.get("max")),
            players_sample=sample,
            favicon=favicon if isinstance(favicon, str) else None,
            status=status,
        )

    @classmethod
    def parse_legacy_ping(cls, text: str) -> MinecraftJavaRaw:
        """Parse the kick message of a pre 1.7 server answering a legacy ping."""
        if text.startswith("§1\x00"):
            # 1.4 and later: §1, protocol, version, motd, online, max.
            fields = text.split("\x00")
            if len(fields) < 6:
                raise QueryResponseInvalidError(
                    "Legacy ping response has too few fields"
                )
            _, protocol, version, motd, online, maximum = fields[:6]
            return MinecraftJavaRaw(
                legacy=True,
                version_name=version,
                protocol=cls._coerce_int(protocol),
                motd=motd,
                players_online=cls._coerce_int(online),
                players_max=cls._coerce_int(maximum),
                players_sample=None,
                favicon=None,
                status={},
            )
        # Beta 1.8 to 1.3: motd§online§max, the motd itself cannot contain §.
        fields = text.rsplit("§", 2)
        if len(fields) != 3:
            raise QueryResponseInvalidError("Unrecognized legacy ping response")
        motd, online, maximum = fields
        return MinecraftJavaRaw(
            legacy=True,
            version_name=None,
            protocol=None,
            motd=motd,
            players_online=cls._coerce_int(online),
            players_max=cls._coerce_int(maximum),
            players_sample=None,
            favicon=None,
            status={},
        )

    @staticmethod
    def _encode_packet(packet_id: int, data: bytes = b"") -> bytes:
        body = encode_varint(packet_id) + data
        return encode_varint(len(body)) + body

    @staticmethod
    def _encode_string(value: str) -> bytes:
        encoded = value.encode()
        return encode_varint(len(encoded)) + encoded

    @staticmethod
    async def _read_varint(reader: asyncio.StreamReader) -> int:
        result = 0
        for position in range(5):
            byte = (await reader.readexactly(1))[0]
            result |= (byte & 0x7F) << (7 * position)
            if not byte & 0x80:
                return result
        raise QueryResponseInvalidError("VarInt is too long")

    @classmethod
    async def _read_packet(cls, reader: asyncio.StreamReader) -> Reader:
        length = await cls._read_varint(reader)
        if not 0 < length <= cls.max_packet_size:
            raise QueryResponseInvalidError(f"Invalid packet length {length}")
        return Reader(await reader.readexactly(length), byteorder="big")

    @staticmethod
    def _coerce_int(value: object) -> int:
        if isinstance(value, int | float | str):
            try:
                return int(value)
            except ValueError:
                pass
        return 0


class MinecraftJavaQueryClient(GameSpy4Client):
    """Minecraft: Java Edition through the GameSpy 4 based query protocol.

    Requires ``enable-query=true`` in ``server.properties``. Unlike the Server List
    Ping, this reports the names of all online players. ``query.port`` defaults to
    the game port.
    """

    default_port = 25565

    def _build_result(
        self, raw: GameSpy4Raw, latency: float
    ) -> QueryResult[GameSpy4Raw]:
        result = super()._build_result(raw, latency)
        motd = clean(strip_section_codes(raw.info.get("hostname", "")))
        return replace(result, name=None, description=motd, is_password_protected=None)
