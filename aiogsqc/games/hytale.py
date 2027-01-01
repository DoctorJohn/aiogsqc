"""Hytale.

The game server has no query protocol. This client uses Nitrado's Query plugin, which
serves JSON through the Nitrado WebServer plugin:
https://github.com/nitrado/hytale-plugin-query
"""

import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar
from urllib.parse import urlsplit

import httpx

from aiogsqc._text import clean
from aiogsqc.client import DEFAULT_TIMEOUT, Client
from aiogsqc.errors import QueryAuthenticationError, QueryResponseInvalidError
from aiogsqc.result import Player, QueryResult
from aiogsqc.transports.http import build_url, fetch, parse_json


@dataclass(frozen=True, slots=True, kw_only=True)
class HytaleRaw:
    """Sections of the response, ``None`` if the user may not read them."""

    basic: Mapping[str, Any] | None
    """``Name``, ``Version``, ``MaxPlayers``, ``CurrentPlayers``, ``Address``."""
    server: Mapping[str, Any] | None
    """``Name``, ``Version``, ``Revision``, ``Patchline``, ``ProtocolVersion``, ..."""
    universe: Mapping[str, Any] | None
    """``CurrentPlayers`` and ``DefaultWorld``."""
    players: tuple[Mapping[str, Any], ...] | None
    """``Name``, ``UUID`` and ``World`` of each player."""
    plugins: Mapping[str, Any] | None
    """``Version``, ``Loaded``, ``Enabled`` and ``State`` by plugin identifier."""


class HytaleClient(Client[HytaleRaw]):
    """Hytale, queried through the Nitrado Query plugin.

    Requires the Nitrado WebServer and Query plugins. The web server listens on the
    game port + 3 by default.

    The plugin only returns what the user may read: player names require the
    ``nitrado.query.web.read.players`` permission, everything else is covered by
    ``nitrado.query.web.read.basic`` and ``nitrado.query.web.read.universe``. Without
    credentials, the permissions of the ``ANONYMOUS`` group apply.

    :param username: Name of a service account, including the ``serviceaccount.``
        prefix, or of a player who set a web server password.
    :param password: Password of that account.
    :param tls: Whether the web server uses TLS, which is its default.
    :param verify_tls: Whether to verify the certificate. Must be disabled for the
        self-signed certificate the web server uses by default.
    """

    default_port = 5523

    query_path: ClassVar[str] = "/Nitrado/Query"
    content_type: ClassVar[str] = "application/x.hytale.nitrado.query+json;version=1"

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        username: str | None = None,
        password: str | None = None,
        tls: bool = True,
        verify_tls: bool = True,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        super().__init__(host, port, timeout=timeout)
        if (username is None) != (password is None):
            raise ValueError("username and password must be passed together")
        self.username = username
        self.password = password
        self.tls = tls
        self.verify_tls = verify_tls

    async def _query(self) -> QueryResult[HytaleRaw]:
        started = time.perf_counter()
        raw = self.parse_response(await self._fetch_response())
        latency = time.perf_counter() - started

        basic = raw.basic or {}
        server = raw.server or {}
        universe = raw.universe or {}

        player_count = self._coerce_int(
            basic.get("CurrentPlayers", universe.get("CurrentPlayers"))
        )
        if player_count is None:
            if raw.players is None:
                raise QueryAuthenticationError(
                    "Reading the player count requires the permission "
                    "nitrado.query.web.read.basic"
                )
            player_count = len(raw.players)

        players = None
        if raw.players is not None:
            players = tuple(
                Player(name=str(p["Name"])) for p in raw.players if p.get("Name")
            )

        max_players = self._coerce_int(
            basic.get("MaxPlayers", server.get("MaxPlayers"))
        )
        return QueryResult(
            name=self._coerce_text(basic.get("Name", server.get("Name"))),
            description=None,
            map=self._coerce_text(universe.get("DefaultWorld")),
            version=self._coerce_text(basic.get("Version", server.get("Version"))),
            player_count=player_count,
            # Zero and negative limits mean unlimited.
            max_players=max_players if max_players and max_players > 0 else None,
            players=players,
            is_password_protected=None,
            game_port=self._parse_port(basic.get("Address", server.get("Address"))),
            latency=latency,
            raw=raw,
        )

    async def _fetch_response(self) -> bytes:
        auth = None
        if self.username is not None and self.password is not None:
            auth = (self.username, self.password)
        try:
            response = await fetch(
                build_url(self.host, self.port, self.query_path, tls=self.tls),
                timeout=self.timeout,
                headers={"Accept": self.content_type},
                auth=auth,
                verify=self.verify_tls,
            )
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            if status in (401, 403):
                raise QueryAuthenticationError(
                    "The web server rejected the credentials or the user lacks the "
                    "nitrado.query.web.read permissions"
                ) from error
            # Anonymous requests without permission are redirected to the login page.
            if error.response.has_redirect_location:
                raise QueryAuthenticationError(
                    "The web server requires credentials"
                ) from error
            raise QueryResponseInvalidError(
                f"Unexpected HTTP status {status}"
            ) from error
        return response.content

    @classmethod
    def parse_response(cls, content: bytes) -> HytaleRaw:
        data = parse_json(content)
        if not isinstance(data, dict):
            raise QueryResponseInvalidError("Response is not an object")
        players = data.get("Players")
        if players is not None and not isinstance(players, list):
            raise QueryResponseInvalidError("Players is not a list")
        return HytaleRaw(
            basic=cls._read_section(data, "Basic"),
            server=cls._read_section(data, "Server"),
            universe=cls._read_section(data, "Universe"),
            players=(
                None
                if players is None
                else tuple(p for p in players if isinstance(p, dict))
            ),
            plugins=cls._read_section(data, "Plugins"),
        )

    @staticmethod
    def _read_section(data: Mapping[str, Any], name: str) -> dict[str, Any] | None:
        section = data.get(name)
        if section is not None and not isinstance(section, dict):
            raise QueryResponseInvalidError(f"{name} is not an object")
        return section

    @staticmethod
    def _parse_port(address: object) -> int | None:
        """Port of the configured public address, such as ``play.example.com:5520``."""
        if not isinstance(address, str):
            return None
        try:
            return urlsplit(f"//{address}").port
        except ValueError:
            return None

    @staticmethod
    def _coerce_text(value: object) -> str | None:
        return clean(value) if isinstance(value, str) else None

    @staticmethod
    def _coerce_int(value: object) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) else None
