"""Factorio.

The game server has no query protocol. It can be queried directly through RCON,
or public servers can be looked up on the official matchmaking server.
"""

import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

import httpx

from aiogsqc._text import clean
from aiogsqc.client import Client
from aiogsqc.errors import QueryResponseInvalidError, QueryServerNotFoundError
from aiogsqc.protocols.rcon import RconClient
from aiogsqc.result import Player, QueryResult
from aiogsqc.transports.http import build_url, fetch, parse_json


@dataclass(frozen=True, slots=True, kw_only=True)
class FactorioRconRaw:
    version: str
    name: str
    description: str
    max_players: int | None
    """``None`` if unlimited."""
    is_password_protected: bool
    players: tuple[str, ...]


class FactorioClient(RconClient[FactorioRconRaw]):
    """Factorio, queried directly through RCON.

    Start the server with ``--rcon-port`` and ``--rcon-password``. Factorio has no
    default RCON port, this client assumes 27015.

    :param password: The value of ``--rcon-password``.
    """

    default_port = 27015

    online_header: ClassVar[re.Pattern[str]] = re.compile(
        r"^Online players \((\d+)\):$"
    )
    value_prefix: ClassVar[re.Pattern[str]] = re.compile(
        r"^Server (?:name|description): ?(.*)$", re.DOTALL
    )
    password_set_marker: ClassVar[str] = "has a password"

    async def _query(self) -> QueryResult[FactorioRconRaw]:
        async with await self._open() as rcon:
            started = time.perf_counter()
            output = await rcon.execute("/players online")
            latency = time.perf_counter() - started
            player_count, names = self.parse_online_players(output)
            version = (await rcon.execute("/version")).strip()
            name = self._strip_value_prefix(await rcon.execute("/config get name"))
            description = self._strip_value_prefix(
                await rcon.execute("/config get description")
            )
            max_players_output = (await rcon.execute("/config get max-players")).strip()
            password_output = await rcon.execute("/config get password")

        max_players = int(max_players_output) if max_players_output.isdigit() else None
        raw = FactorioRconRaw(
            version=version,
            name=name,
            description=description,
            max_players=max_players or None,
            is_password_protected=self.password_set_marker in password_output,
            players=names,
        )
        return QueryResult(
            name=clean(raw.name),
            description=clean(raw.description),
            map=None,
            version=raw.version or None,
            player_count=player_count,
            max_players=raw.max_players,
            players=tuple(Player(name=n) for n in names),
            is_password_protected=raw.is_password_protected,
            game_port=None,
            latency=latency,
            raw=raw,
        )

    @classmethod
    def parse_online_players(cls, output: str) -> tuple[int, tuple[str, ...]]:
        """Parse the output of ``/players online`` into the count and the names."""
        lines = output.strip("\n").split("\n")
        header = cls.online_header.match(lines[0].strip()) if lines else None
        if header is None:
            raise QueryResponseInvalidError(
                f"Unexpected /players online output: {output!r}"
            )
        names = []
        for line in lines[1:]:
            name = line.strip().removesuffix(" (online)")
            if name:
                names.append(name)
        return int(header.group(1)), tuple(names)

    @classmethod
    def _strip_value_prefix(cls, output: str) -> str:
        """Strip the ``Server name: `` style prefix of ``/config get`` output."""
        output = output.rstrip("\n")
        match = cls.value_prefix.match(output)
        return match.group(1) if match else output


@dataclass(frozen=True, slots=True, kw_only=True)
class FactorioMasterRaw:
    game: Mapping[str, Any]
    """The matchmaking game details: ``name``, ``application_version``, ``tags``, ..."""


class FactorioMasterClient(Client[FactorioMasterRaw]):
    """Factorio, looked up on the official matchmaking server.

    Only works for public servers, using the public address the matchmaking server
    sees. No credentials are needed.

    :param host: Public IP address of the server.
    :param port: Game port of the server.
    """

    default_port = 34197

    matchmaking_host: ClassVar[str] = "multiplayer.factorio.com"

    async def _query(self) -> QueryResult[FactorioMasterRaw]:
        started = time.perf_counter()
        try:
            path = f"/get-game-details/{self.host}:{self.port}"
            response = await fetch(
                build_url(self.matchmaking_host, 443, path, tls=True),
                timeout=self.timeout,
            )
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            if status == 404:
                raise QueryServerNotFoundError(
                    f"{self.host}:{self.port} is not listed on the matchmaking server"
                ) from error
            raise QueryResponseInvalidError(
                f"Unexpected HTTP status {status}"
            ) from error
        latency = time.perf_counter() - started
        game = parse_json(response.content)
        if not isinstance(game, dict):
            raise QueryResponseInvalidError("Game details are not a JSON object")

        names = [str(name) for name in game.get("players") or []]
        version = game.get("application_version")
        version_string = None
        if isinstance(version, dict) and "game_version" in version:
            version_string = str(version["game_version"])
        max_players = game.get("max_players")
        password = game.get("has_password")
        name = game.get("name")
        description = game.get("description")
        return QueryResult(
            name=clean(name) if isinstance(name, str) else None,
            description=clean(description) if isinstance(description, str) else None,
            map=None,
            version=version_string,
            player_count=len(names),
            max_players=max_players
            if isinstance(max_players, int) and max_players
            else None,
            players=tuple(Player(name=n) for n in names),
            is_password_protected=password if isinstance(password, bool) else None,
            game_port=self.port,
            latency=latency,
            raw=FactorioMasterRaw(game=game),
        )
