"""Mindustry.

The server answers arc-net discovery requests with ``NetworkIO.writeServerData``:
https://github.com/Anuken/Mindustry/blob/master/core/src/mindustry/net/NetworkIO.java
"""

import asyncio
import time
from dataclasses import dataclass
from typing import ClassVar

from aiogsqc._reader import Reader
from aiogsqc._text import clean
from aiogsqc.client import Client
from aiogsqc.result import QueryResult
from aiogsqc.transports.udp import UdpSocket


@dataclass(frozen=True, slots=True, kw_only=True)
class MindustryRaw:
    name: str
    map: str
    players: int
    wave: int
    build: int
    """Game build number, ``-1`` for custom builds."""
    version_type: str
    """For example ``official`` or ``bleeding-edge``."""
    game_mode: str
    player_limit: int
    """``0`` if unlimited."""
    description: str
    mode_name: str | None
    """Custom game mode name, if set."""


class MindustryClient(Client[MindustryRaw]):
    """Mindustry. The protocol does not reveal player names."""

    default_port = 6567

    discover_request: ClassVar[bytes] = b"\xfe\x01"
    game_modes: ClassVar[tuple[str, ...]] = (
        "survival",
        "sandbox",
        "attack",
        "pvp",
        "editor",
    )

    async def _query(self) -> QueryResult[MindustryRaw]:
        async with await UdpSocket.connect(self.host, self.port) as socket:
            async with asyncio.timeout(self.timeout):
                started = time.perf_counter()
                socket.send(self.discover_request)
                raw = self.parse_server_data(await socket.receive())
                latency = time.perf_counter() - started

        return QueryResult(
            name=clean(raw.name),
            description=clean(raw.description),
            map=clean(raw.map),
            version=str(raw.build) if raw.build >= 0 else "custom",
            player_count=raw.players,
            max_players=raw.player_limit or None,
            players=None,
            is_password_protected=None,
            game_port=None,
            latency=latency,
            raw=raw,
        )

    @classmethod
    def parse_server_data(cls, data: bytes) -> MindustryRaw:
        r = Reader(data, byteorder="big")
        name = r.read_pascal_string()
        map_ = r.read_pascal_string()
        players = r.read_i32()
        wave = r.read_i32()
        build = r.read_i32()
        version_type = r.read_pascal_string()
        mode = r.read_u8()
        player_limit = r.read_i32()
        description = r.read_pascal_string()
        mode_name = r.read_pascal_string() if not r.is_done() else None
        return MindustryRaw(
            name=name,
            map=map_,
            players=players,
            wave=wave,
            build=build,
            version_type=version_type,
            game_mode=cls.game_modes[mode] if mode < len(cls.game_modes) else str(mode),
            player_limit=player_limit,
            description=description,
            mode_name=mode_name or None,
        )
