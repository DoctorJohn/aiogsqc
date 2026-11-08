"""Eco.

The Eco web server exposes the server info shown in the server browser as JSON.
"""

import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

import httpx

from aiogsqc._text import clean, strip_rich_text
from aiogsqc.client import Client
from aiogsqc.errors import QueryResponseInvalidError
from aiogsqc.result import Player, QueryResult
from aiogsqc.transports.http import build_url, fetch, parse_json


@dataclass(frozen=True, slots=True, kw_only=True)
class EcoRaw:
    info: Mapping[str, Any]
    """The ``Info`` object of the ``/frontpage`` endpoint."""


class EcoClient(Client[EcoRaw]):
    """Eco, queried through the web server port (game port + 1 by default)."""

    default_port = 3001

    info_path: ClassVar[str] = "/frontpage"

    async def _query(self) -> QueryResult[EcoRaw]:
        started = time.perf_counter()
        try:
            response = await fetch(
                build_url(self.host, self.port, self.info_path), timeout=self.timeout
            )
        except httpx.HTTPStatusError as error:
            raise QueryResponseInvalidError(
                f"Unexpected HTTP status {error.response.status_code}"
            ) from error
        latency = time.perf_counter() - started
        data = parse_json(response.content)
        info = data.get("Info") if isinstance(data, dict) else None
        if not isinstance(info, dict):
            raise QueryResponseInvalidError("Response lacks the Info object")

        names = info.get("OnlinePlayersNames")
        players = None
        if isinstance(names, list):
            players = tuple(Player(name=str(name)) for name in names if name)

        # Eco calls the server name "Description" and the description "DetailedDescription".
        name = info.get("Description")
        description = info.get("DetailedDescription")
        version = info.get("Version")
        password = info.get("HasPassword")
        return QueryResult(
            name=clean(strip_rich_text(name)) if isinstance(name, str) else None,
            description=(
                clean(strip_rich_text(description))
                if isinstance(description, str)
                else None
            ),
            map=None,
            version=version if isinstance(version, str) else None,
            player_count=self._coerce_int(info.get("OnlinePlayers")) or 0,
            max_players=self._coerce_int(info.get("MaxActivePlayers")),
            players=players,
            is_password_protected=password if isinstance(password, bool) else None,
            game_port=self._coerce_int(info.get("GamePort")),
            latency=latency,
            raw=EcoRaw(info=info),
        )

    @staticmethod
    def _coerce_int(value: object) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) else None
