"""Space Station 14.

The server's HTTP status API, also used by the launcher:
https://github.com/space-wizards/RobustToolbox/blob/master/Robust.Server/ServerStatus/StatusHost.Handlers.cs
"""

import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar
from urllib.parse import urlsplit

import httpx

from aiogsqc._text import clean
from aiogsqc.client import Client
from aiogsqc.errors import QueryResponseInvalidError
from aiogsqc.result import QueryResult
from aiogsqc.transports.http import build_url, fetch, parse_json


@dataclass(frozen=True, slots=True, kw_only=True)
class SpaceStation14Raw:
    status: Mapping[str, Any]
    """Response of ``/status``: ``players``, ``preset``, ``run_level``, ``tags``, ..."""
    info: Mapping[str, Any]
    """Response of ``/info``: ``desc``, ``build``, ``auth``, ``links``, ..."""


class SpaceStation14Client(Client[SpaceStation14Raw]):
    """Space Station 14, queried through the HTTP status API.

    The API listens on the TCP port with the same number as the game's UDP port.
    It does not reveal player names.

    Active admins are missing from the player count unless the server sets
    ``admin.admins_count_in_playercount``, so a count of 0 does not guarantee that
    the server is empty.
    """

    default_port = 1212

    status_path: ClassVar[str] = "/status"
    # Servers hosting their own client download would otherwise package it first.
    info_path: ClassVar[str] = "/info?can_skip_build=1"

    async def _query(self) -> QueryResult[SpaceStation14Raw]:
        started = time.perf_counter()
        status = await self._fetch_object(self.status_path)
        latency = time.perf_counter() - started
        info = await self._fetch_object(self.info_path)

        player_count = self._coerce_int(status.get("players"))
        if player_count is None:
            raise QueryResponseInvalidError("Response lacks the player count")

        build = info.get("build")
        version = build.get("version") if isinstance(build, dict) else None
        return QueryResult(
            name=self._coerce_text(status.get("name")),
            description=self._coerce_text(info.get("desc")),
            map=self._coerce_text(status.get("map")),
            version=self._coerce_text(version),
            player_count=player_count,
            max_players=self._coerce_int(status.get("soft_max_players")),
            players=None,
            is_password_protected=None,
            game_port=self._parse_port(info.get("connect_address")),
            latency=latency,
            raw=SpaceStation14Raw(status=status, info=info),
        )

    async def _fetch_object(self, path: str) -> dict[str, Any]:
        try:
            response = await fetch(
                build_url(self.host, self.port, path), timeout=self.timeout
            )
        except httpx.HTTPStatusError as error:
            raise QueryResponseInvalidError(
                f"Unexpected HTTP status {error.response.status_code}"
            ) from error
        data = parse_json(response.content)
        if not isinstance(data, dict):
            raise QueryResponseInvalidError(f"{path} did not return an object")
        return data

    @staticmethod
    def _parse_port(connect_address: object) -> int | None:
        """Port of an address like ``udp://example.com:1212``, empty by default."""
        if not isinstance(connect_address, str):
            return None
        try:
            return urlsplit(connect_address).port
        except ValueError:
            return None

    @staticmethod
    def _coerce_text(value: object) -> str | None:
        return clean(value) if isinstance(value, str) else None

    @staticmethod
    def _coerce_int(value: object) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) else None
