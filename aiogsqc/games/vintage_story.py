"""Vintage Story.

The game server has no query protocol. Public servers are listed on the official
master server, which this client searches for the given address.
"""

import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

import httpx

from aiogsqc._text import clean
from aiogsqc.client import Client
from aiogsqc.errors import QueryResponseInvalidError, QueryServerNotFoundError
from aiogsqc.result import QueryResult
from aiogsqc.transports.http import build_url, fetch, parse_json


@dataclass(frozen=True, slots=True, kw_only=True)
class VintageStoryRaw:
    server: Mapping[str, Any]
    """The master server entry: ``serverName``, ``gameVersion``, ``mods``, ..."""


class VintageStoryMasterClient(Client[VintageStoryRaw]):
    """Vintage Story, looked up in the official public server list.

    Only works for servers with ``Advertise`` enabled, using the public address the
    master server sees. Player names are not available.

    :param host: Public IP address of the server.
    :param port: Game port of the server.
    """

    default_port = 42420

    master_host: ClassVar[str] = "masterserver.vintagestory.at"
    master_path: ClassVar[str] = "/api/v1/servers/list"

    async def _query(self) -> QueryResult[VintageStoryRaw]:
        started = time.perf_counter()
        try:
            response = await fetch(
                build_url(self.master_host, 443, self.master_path, tls=True),
                timeout=self.timeout,
            )
        except httpx.HTTPStatusError as error:
            raise QueryResponseInvalidError(
                f"Unexpected HTTP status {error.response.status_code}"
            ) from error
        latency = time.perf_counter() - started
        data = parse_json(response.content)
        servers = data.get("data") if isinstance(data, dict) else None
        if not isinstance(servers, list):
            raise QueryResponseInvalidError(
                "Master server response lacks the server list"
            )

        address = f"{self.host}:{self.port}"
        # Servers on the default port may be listed without it.
        addresses = (
            {address, self.host} if self.port == self.default_port else {address}
        )
        server = next(
            (
                s
                for s in servers
                if isinstance(s, dict) and s.get("serverIP") in addresses
            ),
            None,
        )
        if server is None:
            raise QueryServerNotFoundError(
                f"{address} is not in the Vintage Story server list"
            )

        name = server.get("serverName")
        description = server.get("gameDescription")
        password = server.get("hasPassword")
        return QueryResult(
            name=clean(name) if isinstance(name, str) else None,
            description=clean(description) if isinstance(description, str) else None,
            map=None,
            version=server.get("gameVersion") or None,
            player_count=self._coerce_int(server.get("players")) or 0,
            max_players=self._coerce_int(server.get("maxPlayers")),
            players=None,
            is_password_protected=password if isinstance(password, bool) else None,
            game_port=self.port,
            latency=latency,
            raw=VintageStoryRaw(server=server),
        )

    @staticmethod
    def _coerce_int(value: object) -> int | None:
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
        return None
