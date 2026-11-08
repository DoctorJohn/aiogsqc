"""Valve Source server queries (A2S_INFO, A2S_PLAYER, A2S_RULES).

Specification: https://developer.valvesoftware.com/wiki/Server_queries
"""

import asyncio
import bz2
import time
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from aiogsqc._reader import Reader
from aiogsqc.client import DEFAULT_TIMEOUT, Client
from aiogsqc.errors import QueryResponseInvalidError
from aiogsqc.result import Player, QueryResult
from aiogsqc.transports.udp import UdpSocket


@dataclass(frozen=True, slots=True, kw_only=True)
class A2SInfo:
    """Parsed A2S_INFO response."""

    protocol: int
    name: str
    map: str
    folder: str
    game: str
    app_id: int
    players: int
    max_players: int
    bots: int
    server_type: str
    """``d`` dedicated, ``l`` listen, ``p`` SourceTV relay."""
    environment: str
    """``l`` Linux, ``w`` Windows, ``m`` or ``o`` macOS."""
    password: bool
    vac: bool
    version: str
    port: int | None = None
    steam_id: int | None = None
    sourcetv_port: int | None = None
    sourcetv_name: str | None = None
    keywords: str | None = None
    game_id: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class A2SPlayer:
    """Single entry of an A2S_PLAYER response."""

    index: int
    name: str
    score: int
    duration: float
    """Seconds the player has been connected."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ValveRaw:
    info: A2SInfo
    players: tuple[A2SPlayer, ...] | None
    """``None`` if players were not requested or the server did not answer."""
    rules: Mapping[str, str] | None
    """``None`` if rules were not requested or the server did not answer."""


class ValveClient(Client[ValveRaw]):
    """Client for servers implementing the Valve Source query protocol (A2S).

    :param players: Request the player list (A2S_PLAYER).
    :param rules: Request server rules (A2S_RULES), which some games use for extra info.
    """

    default_port = 27015
    default_players = True
    default_rules = False

    single_packet: ClassVar[int] = -1
    split_packet: ClassVar[int] = -2
    header: ClassVar[bytes] = b"\xff\xff\xff\xff"
    no_challenge: ClassVar[bytes] = b"\xff\xff\xff\xff"
    max_challenge_attempts: ClassVar[int] = 3

    a2s_info: ClassVar[int] = 0x54
    a2s_player: ClassVar[int] = 0x55
    a2s_rules: ClassVar[int] = 0x56
    s2a_info: ClassVar[int] = 0x49
    s2a_player: ClassVar[int] = 0x44
    s2a_rules: ClassVar[int] = 0x45
    s2c_challenge: ClassVar[int] = 0x41

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        players: bool | None = None,
        rules: bool | None = None,
    ) -> None:
        super().__init__(host, port, timeout=timeout)
        self.request_players = self.default_players if players is None else players
        self.request_rules = self.default_rules if rules is None else rules

    async def _query(self) -> QueryResult[ValveRaw]:
        async with await UdpSocket.connect(self.host, self.port) as socket:
            started = time.perf_counter()
            data = await self._request(socket, self.a2s_info, self.s2a_info)
            info = self.parse_info(data)
            latency = time.perf_counter() - started

            players = None
            if self.request_players:
                data = await self._request_optional(
                    socket, self.a2s_player, self.s2a_player
                )
                players = None if data is None else self.parse_players(data)

            rules = None
            if self.request_rules:
                data = await self._request_optional(
                    socket, self.a2s_rules, self.s2a_rules
                )
                rules = None if data is None else self.parse_rules(data)

        raw = ValveRaw(info=info, players=players, rules=rules)
        return self._build_result(raw, latency)

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        """Map the raw response to the shared result. Games override this for quirks."""
        info = raw.info
        players = None
        if raw.players is not None:
            players = tuple(Player(name=p.name) for p in raw.players if p.name)
        return QueryResult(
            name=info.name or None,
            description=None,
            map=info.map or None,
            version=info.version or None,
            player_count=info.players,
            max_players=info.max_players,
            players=players,
            is_password_protected=info.password,
            game_port=info.port or None,  # Some servers report port 0.
            latency=latency,
            raw=raw,
        )

    async def _request_optional(
        self, socket: UdpSocket, kind: int, expect: int
    ) -> bytes | None:
        """Like ``_request`` but returns ``None`` on timeout.

        Several games never answer player or rules requests.
        """
        try:
            return await self._request(socket, kind, expect)
        except TimeoutError:
            return None

    async def _request(self, socket: UdpSocket, kind: int, expect: int) -> bytes:
        # A2S_INFO appends the challenge only after the server asked for one, the
        # other requests always carry one and use -1 to ask for a challenge.
        is_info = kind == self.a2s_info
        challenge = b"" if is_info else self.no_challenge
        payload = b"Source Engine Query\x00" if is_info else b""

        async with asyncio.timeout(self.timeout):
            for _ in range(self.max_challenge_attempts):
                socket.send(self.header + bytes([kind]) + payload + challenge)
                while True:
                    response = await self._receive(socket)
                    if not response:
                        continue
                    if response[0] == self.s2c_challenge and len(response) >= 5:
                        challenge = response[1:5]
                        break
                    if response[0] == expect:
                        return response[1:]
                    # Ignore stray packets, such as late answers to earlier requests.
        raise QueryResponseInvalidError("Server kept sending challenges")

    async def _receive(self, socket: UdpSocket) -> bytes:
        """Receive one logical response, reassembling split packets."""
        fragments: dict[int, dict[int, bytes]] = {}
        while True:
            packet = await socket.receive()
            if len(packet) < 4:
                continue
            r = Reader(packet)
            header = r.read_i32()
            if header == self.single_packet:
                return r.read_rest()
            if header != self.split_packet:
                continue

            packet_id = r.read_u32()
            total = r.read_u8()
            number = r.read_u8()
            r.skip(2)  # Maximum packet size.
            compressed = bool(packet_id & 0x80000000)
            parts = fragments.setdefault(packet_id, {})
            parts[number] = r.read_rest()
            if len(parts) < total:
                continue

            data = b"".join(parts[i] for i in range(total))
            if compressed:
                data = self._decompress_packet(data)
            if data[:4] != self.header:
                raise QueryResponseInvalidError(
                    "Reassembled packet lacks the single packet header"
                )
            return data[4:]

    @staticmethod
    def _decompress_packet(data: bytes) -> bytes:
        r = Reader(data)
        size = r.read_u32()
        checksum = r.read_u32()
        try:
            decompressed = bz2.decompress(r.read_rest())
        except (OSError, ValueError) as error:
            raise QueryResponseInvalidError(f"Invalid bzip2 data: {error}") from error
        if len(decompressed) != size or zlib.crc32(decompressed) != checksum:
            raise QueryResponseInvalidError(
                "Decompressed packet failed the size or checksum check"
            )
        return decompressed

    @staticmethod
    def parse_info(data: bytes) -> A2SInfo:
        r = Reader(data)
        protocol = r.read_u8()
        name = r.read_cstring()
        map_ = r.read_cstring()
        folder = r.read_cstring()
        game = r.read_cstring()
        app_id = r.read_u16()
        players = r.read_u8()
        max_players = r.read_u8()
        bots = r.read_u8()
        server_type = chr(r.read_u8())
        environment = chr(r.read_u8())
        password = bool(r.read_u8())
        vac = bool(r.read_u8())
        version = r.read_cstring()

        port = steam_id = sourcetv_port = game_id = None
        sourcetv_name = keywords = None
        if not r.is_done():
            edf = r.read_u8()
            if edf & 0x80:
                port = r.read_u16()
            if edf & 0x10:
                steam_id = r.read_u64()
            if edf & 0x40:
                sourcetv_port = r.read_u16()
                sourcetv_name = r.read_cstring()
            if edf & 0x20:
                keywords = r.read_cstring()
            if edf & 0x01:
                game_id = r.read_u64()
                # The 64 bit game ID holds the full app ID, which may exceed 16 bits.
                if full_app_id := game_id & 0xFFFFFF:
                    app_id = full_app_id

        return A2SInfo(
            protocol=protocol,
            name=name,
            map=map_,
            folder=folder,
            game=game,
            app_id=app_id,
            players=players,
            max_players=max_players,
            bots=bots,
            server_type=server_type,
            environment=environment,
            password=password,
            vac=vac,
            version=version,
            port=port,
            steam_id=steam_id,
            sourcetv_port=sourcetv_port,
            sourcetv_name=sourcetv_name,
            keywords=keywords,
            game_id=game_id,
        )

    @staticmethod
    def parse_players(data: bytes) -> tuple[A2SPlayer, ...]:
        r = Reader(data)
        r.read_u8()  # Player count, unreliable on servers with more than 255 players.
        players: list[A2SPlayer] = []
        while not r.is_done():
            players.append(
                A2SPlayer(
                    index=r.read_u8(),
                    name=r.read_cstring(),
                    score=r.read_i32(),
                    duration=r.read_f32(),
                )
            )
        return tuple(players)

    @staticmethod
    def parse_rules(data: bytes) -> dict[str, str]:
        r = Reader(data)
        count = r.read_u16()
        rules: dict[str, str] = {}
        for _ in range(count):
            if r.is_done():
                break  # Some servers truncate the rule list.
            key = r.read_cstring()
            rules[key] = r.read_cstring() if not r.is_done() else ""
        return rules
