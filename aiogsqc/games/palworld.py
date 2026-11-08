"""Palworld.

Official REST API: https://docs.palworldgame.com/category/rest-api
"""

import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

import httpx

from aiogsqc.client import DEFAULT_TIMEOUT, Client
from aiogsqc.errors import QueryAuthenticationError, QueryResponseInvalidError
from aiogsqc.result import Player, QueryResult
from aiogsqc.transports.http import build_url, fetch, parse_json


@dataclass(frozen=True, slots=True, kw_only=True)
class PalworldRaw:
    info: Mapping[str, Any]
    """Response of ``/v1/api/info``: ``version``, ``servername``, ``description``, ..."""
    players: tuple[Mapping[str, Any], ...]
    """Entries of ``/v1/api/players``: ``name``, ``userId``, ``level``, ``ping``, ..."""
    metrics: Mapping[str, Any]
    """Response of ``/v1/api/metrics``: ``currentplayernum``, ``serverfps``, ``uptime``, ..."""


class PalworldClient(Client[PalworldRaw]):
    """Palworld, queried through the official REST API.

    Requires ``RESTAPIEnabled=True`` in ``PalWorldSettings.ini``. The API
    authenticates with the ``AdminPassword`` and is meant to be reached from the
    local network only.

    :param password: The server's ``AdminPassword``.
    :param username: Always ``admin`` at the time of writing.
    """

    default_port = 8212

    api_path: ClassVar[str] = "/v1/api"

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        password: str,
        username: str = "admin",
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        super().__init__(host, port, timeout=timeout)
        self.username = username
        self.password = password

    async def _fetch_endpoint(self, endpoint: str) -> dict[str, Any]:
        path = f"{self.api_path}/{endpoint}"
        try:
            response = await fetch(
                build_url(self.host, self.port, path),
                timeout=self.timeout,
                headers={"Accept": "application/json"},
                auth=(self.username, self.password),
            )
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            if status in (401, 403):
                raise QueryAuthenticationError(
                    "The REST API rejected the admin password"
                ) from error
            raise QueryResponseInvalidError(
                f"Unexpected HTTP status {status}"
            ) from error
        data = parse_json(response.content)
        if not isinstance(data, dict):
            raise QueryResponseInvalidError(f"{path} did not return an object")
        return data

    async def _query(self) -> QueryResult[PalworldRaw]:
        started = time.perf_counter()
        info = await self._fetch_endpoint("info")
        latency = time.perf_counter() - started
        players_data = (await self._fetch_endpoint("players")).get("players")
        metrics = await self._fetch_endpoint("metrics")

        players = tuple(p for p in players_data or [] if isinstance(p, dict))
        player_count = metrics.get("currentplayernum")
        max_players = metrics.get("maxplayernum")
        return QueryResult(
            name=info.get("servername") or None,
            description=info.get("description") or None,
            map=None,
            version=info.get("version") or None,
            player_count=player_count
            if isinstance(player_count, int)
            else len(players),
            max_players=max_players if isinstance(max_players, int) else None,
            players=tuple(
                Player(name=str(p["name"])) for p in players if p.get("name")
            ),
            is_password_protected=None,
            game_port=None,
            latency=latency,
            raw=PalworldRaw(info=info, players=players, metrics=metrics),
        )
