"""Don't Starve Together.

The dedicated server initializes the Steam game server API but never answers A2S
queries (verified on a Linux server, both LAN only and online). Servers register
with Klei's lobby instead, whose public per region server lists this client
searches.
"""

import asyncio
import gzip
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

import httpx

from aiogsqc._text import clean
from aiogsqc.client import DEFAULT_TIMEOUT, Client
from aiogsqc.errors import QueryResponseInvalidError, QueryServerNotFoundError
from aiogsqc.result import QueryResult
from aiogsqc.transports.http import build_url, fetch, parse_json


@dataclass(frozen=True, slots=True, kw_only=True)
class DontStarveTogetherRaw:
    region: str
    server: Mapping[str, Any]
    """The lobby entry: ``name``, ``connected``, ``maxconnections``, ``season``, ..."""


class DontStarveTogetherMasterClient(Client[DontStarveTogetherRaw]):
    """Don't Starve Together, looked up in Klei's public lobby server lists.

    Only works for online (not LAN only) servers, using the public address the
    lobby sees. Player names are not available.

    :param host: Public IP address of the server.
    :param port: Game port of the server (``server_port`` in ``server.ini``).
    :param region: Lobby region to search, all regions by default. The server
        logs its region on startup ("Server registered via geo DNS in ...").
    """

    default_port = 10999

    lobby_host: ClassVar[str] = "lobby-v2-cdn.klei.com"
    regions: ClassVar[tuple[str, ...]] = (
        "us-east-1",
        "eu-central-1",
        "ap-southeast-1",
        "ap-east-1",
    )
    platform: ClassVar[str] = "Steam"

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        region: str | None = None,
    ) -> None:
        super().__init__(host, port, timeout=timeout)
        self.region = region

    async def _query(self) -> QueryResult[DontStarveTogetherRaw]:
        regions = (self.region,) if self.region else self.regions
        started = time.perf_counter()
        results = await asyncio.gather(
            *(self._search_region(region) for region in regions), return_exceptions=True
        )
        latency = time.perf_counter() - started

        for result in results:
            if isinstance(result, DontStarveTogetherRaw):
                return self._build_result(result, latency)
        errors = [r for r in results if isinstance(r, BaseException)]
        if errors and len(errors) == len(results):
            # Every region failed, report why instead of "not found".
            raise errors[0]
        raise QueryServerNotFoundError(
            f"{self.host}:{self.port} is not in the Don't Starve Together lobby"
        )

    async def _search_region(self, region: str) -> DontStarveTogetherRaw | None:
        path = f"/{region}-{self.platform}.json.gz"
        url = build_url(self.lobby_host, 443, path, tls=True)
        try:
            response = await fetch(url, timeout=self.timeout)
        except httpx.HTTPStatusError as error:
            raise QueryResponseInvalidError(
                f"Unexpected HTTP status {error.response.status_code}"
            ) from error
        body = response.content
        if body[:2] == b"\x1f\x8b":
            try:
                body = gzip.decompress(body)
            except (OSError, EOFError) as error:
                raise QueryResponseInvalidError(
                    f"Invalid lobby list: {error}"
                ) from error
        data = parse_json(body)
        servers = data.get("GET") if isinstance(data, dict) else None
        if not isinstance(servers, list):
            raise QueryResponseInvalidError("Lobby list lacks the server list")
        for server in servers:
            if (
                isinstance(server, dict)
                and server.get("__addr") == self.host
                and server.get("port") == self.port
            ):
                return DontStarveTogetherRaw(region=region, server=server)
        return None

    def _build_result(
        self, raw: DontStarveTogetherRaw, latency: float
    ) -> QueryResult[DontStarveTogetherRaw]:
        server = raw.server
        name = server.get("name")
        version = server.get("v")
        password = server.get("password")
        return QueryResult(
            name=clean(name) if isinstance(name, str) else None,
            description=None,
            map=None,
            version=str(version) if isinstance(version, int | str) else None,
            player_count=self._coerce_int(server.get("connected")) or 0,
            max_players=self._coerce_int(server.get("maxconnections")),
            players=None,
            is_password_protected=password if isinstance(password, bool) else None,
            game_port=self._coerce_int(server.get("port")),
            latency=latency,
            raw=raw,
        )

    @staticmethod
    def _coerce_int(value: object) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) else None
