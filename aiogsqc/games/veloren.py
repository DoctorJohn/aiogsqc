"""Veloren.

Native query server protocol:
https://gitlab.com/veloren/veloren/-/tree/master/common/query_server

Requests are a little endian ``u16`` protocol version, the request (``u64``
challenge ``p`` and the request type), zero padding up to 256 bytes and a trailing
``veloren`` marker. Everything else is encoded by the Rust ``protocol`` crate: big
endian, with enum variants as 1-based discriminators. These are ``u32`` despite the
``discriminator(u8)`` attribute in the source, only ``#[repr(u8)]`` enums use ``u8``. The server
answers requests with a wrong ``p`` with an ``Init`` response carrying the correct
one, which the client then echoes in the actual request.
"""

import asyncio
import struct
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import ClassVar

from aiogsqc._reader import Reader
from aiogsqc.client import Client
from aiogsqc.errors import QueryResponseInvalidError
from aiogsqc.result import QueryResult
from aiogsqc.transports.udp import UdpSocket


@dataclass(frozen=True, slots=True, kw_only=True)
class VelorenRaw:
    git_hash: int
    """First 32 bits of the server's git commit hash."""
    git_timestamp: int
    """UNIX timestamp of the server's git commit."""
    players: int
    player_cap: int
    battle_mode: str
    """``global_pvp``, ``global_pve`` or ``per_player``."""
    max_supported_version: int
    """Highest query protocol version the server supports."""

    @property
    def version(self) -> str:
        """The git hash as Veloren displays it, for example ``a1b2c3d4``."""
        return f"{self.git_hash:08x}"

    @property
    def git_datetime(self) -> datetime:
        return datetime.fromtimestamp(self.git_timestamp, UTC)


class VelorenClient(Client[VelorenRaw]):
    """Veloren, queried through the built-in query server.

    Enabled by default for new servers, older ones need ``query_address`` in
    ``userdata/server/server_config/settings.ron``. Veloren does not report the
    server name or player names.
    """

    default_port = 14006

    protocol_version: ClassVar[int] = 0
    marker: ClassVar[bytes] = b"veloren"
    padded_size: ClassVar[int] = 256
    max_attempts: ClassVar[int] = 3

    request_init: ClassVar[int] = 1
    request_server_info: ClassVar[int] = 2
    response_response: ClassVar[int] = 1
    response_init: ClassVar[int] = 2
    response_server_info: ClassVar[int] = 1

    battle_modes: ClassVar[tuple[str, ...]] = ("global_pvp", "global_pve", "per_player")

    async def _query(self) -> QueryResult[VelorenRaw]:
        p = 0
        max_version = self.protocol_version
        async with await UdpSocket.connect(self.host, self.port) as socket:
            async with asyncio.timeout(self.timeout):
                for _ in range(self.max_attempts):
                    started = time.perf_counter()
                    socket.send(self.encode_request(p, self.request_server_info))
                    r = Reader(await socket.receive(), byteorder="big")
                    kind = r.read_u32()
                    if kind == self.response_init:
                        p = r.read_u64()
                        max_version = r.read_u16()
                        continue
                    if (
                        kind != self.response_response
                        or r.read_u32() != self.response_server_info
                    ):
                        raise QueryResponseInvalidError(
                            "Unexpected Veloren query response"
                        )
                    latency = time.perf_counter() - started
                    break
                else:
                    raise QueryResponseInvalidError(
                        "Veloren server kept rejecting the challenge"
                    )

        git_hash, git_timestamp, players, player_cap, mode = (
            r.read_u32(),
            r.read_i64(),
            r.read_u16(),
            r.read_u16(),
            r.read_u8(),  # ServerBattleMode is #[repr(u8)], which the crate does honor.
        )
        raw = VelorenRaw(
            git_hash=git_hash,
            git_timestamp=git_timestamp,
            players=players,
            player_cap=player_cap,
            battle_mode=(
                self.battle_modes[mode - 1]
                if 1 <= mode <= len(self.battle_modes)
                else str(mode)
            ),
            max_supported_version=max_version,
        )
        return QueryResult(
            name=None,
            description=None,
            map=None,
            version=raw.version,
            player_count=raw.players,
            max_players=raw.player_cap,
            players=None,
            is_password_protected=None,
            game_port=None,
            latency=latency,
            raw=raw,
        )

    @classmethod
    def encode_request(cls, p: int, request: int) -> bytes:
        """Encode a request with the challenge ``p`` and the request type."""
        data = struct.pack("<H", cls.protocol_version) + struct.pack(">QI", p, request)
        return data.ljust(cls.padded_size, b"\x00") + cls.marker
