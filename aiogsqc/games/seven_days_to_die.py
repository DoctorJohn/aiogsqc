import asyncio
import re
from dataclasses import dataclass, replace
from typing import ClassVar, cast

from aiogsqc._text import clean
from aiogsqc.client import DEFAULT_TIMEOUT
from aiogsqc.errors import QueryAuthenticationError, QueryTimeoutError
from aiogsqc.protocols.valve import ValveClient, ValveRaw
from aiogsqc.result import Player, QueryResult


@dataclass(frozen=True, slots=True, kw_only=True)
class SevenDaysToDieRaw(ValveRaw):
    telnet_players: tuple[str, ...] | None
    """Player names from the telnet ``listplayers`` command, if telnet was used."""


class SevenDaysToDieClient(ValveClient):
    """7 Days to Die.

    Queries the game port (``ServerPort``). Rules are requested by default
    because 7 Days to Die reports the server description there.

    The Steam player list contains no names. To get them, enable telnet in
    ``serverconfig.xml`` (``TelnetEnabled``, ``TelnetPort``, ``TelnetPassword``) and
    pass ``telnet_password``.

    :param telnet_port: The ``TelnetPort``.
    :param telnet_password: The ``TelnetPassword``, enables fetching player names.
    """

    default_port = 26900
    default_rules = True
    default_telnet_port = 8081

    description_rule: ClassVar[str] = "ServerDescription"
    player_line: ClassVar[re.Pattern[str]] = re.compile(
        r"\bid=\d+,\s*(?P<name>[^,]+?)\s*,"
    )
    total_line: ClassVar[re.Pattern[bytes]] = re.compile(rb"Total of (\d+) in the game")
    password_prompt: ClassVar[bytes] = b"enter password:"
    logon_success: ClassVar[bytes] = b"Logon successful."
    password_incorrect: ClassVar[bytes] = b"Password incorrect"

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        players: bool | None = None,
        rules: bool | None = None,
        telnet_port: int | None = None,
        telnet_password: str | None = None,
    ) -> None:
        super().__init__(host, port, timeout=timeout, players=players, rules=rules)
        self.telnet_port = (
            self.default_telnet_port if telnet_port is None else telnet_port
        )
        self.telnet_password = telnet_password

    async def query(self) -> QueryResult[SevenDaysToDieRaw]:
        return cast(QueryResult[SevenDaysToDieRaw], await super().query())

    async def _query(self) -> QueryResult[SevenDaysToDieRaw]:
        result = await super()._query()
        names = None
        if self.telnet_password is not None and self.request_players:
            names = await self._fetch_telnet_players(self.telnet_password)

        raw = SevenDaysToDieRaw(
            info=result.raw.info,
            players=result.raw.players,
            rules=result.raw.rules,
            telnet_players=names,
        )
        players = (
            result.players if names is None else tuple(Player(name=n) for n in names)
        )
        return cast(
            QueryResult[SevenDaysToDieRaw], replace(result, players=players, raw=raw)
        )

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        result = super()._build_result(raw, latency)
        # The Steam player list never contains names, so it is not shared.
        result = replace(result, players=None)
        if raw.rules and (description := raw.rules.get(self.description_rule)):
            result = replace(result, description=clean(description))
        return result

    async def _fetch_telnet_players(self, password: str) -> tuple[str, ...]:
        try:
            async with asyncio.timeout(self.timeout):
                reader, writer = await asyncio.open_connection(
                    self.host, self.telnet_port
                )
                try:
                    await self._read_until(reader, self.password_prompt)
                    writer.write(password.encode() + b"\r\n")
                    await writer.drain()
                    response = await self._read_until(
                        reader, self.logon_success, self.password_incorrect
                    )
                    if self.password_incorrect in response:
                        raise QueryAuthenticationError("Telnet password was rejected")

                    writer.write(b"listplayers\r\n")
                    await writer.drain()
                    output = await self._read_until(reader, self.total_line)
                    writer.write(b"exit\r\n")
                finally:
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except OSError:
                        pass
        except TimeoutError as error:
            raise QueryTimeoutError(
                f"Telnet at {self.host}:{self.telnet_port} did not respond in time"
            ) from error
        return self.parse_player_names(output.decode("utf-8", errors="replace"))

    @classmethod
    def parse_player_names(cls, output: str) -> tuple[str, ...]:
        """Extract player names from the output of the ``listplayers`` command."""
        names = []
        for line in output.splitlines():
            if match := cls.player_line.search(line):
                names.append(match["name"])
        return tuple(names)

    @staticmethod
    async def _read_until(
        reader: asyncio.StreamReader, *markers: bytes | re.Pattern[bytes]
    ) -> bytes:
        """Read until the buffer contains any of the markers, return all read data."""
        buffer = b""
        while True:
            for marker in markers:
                if isinstance(marker, bytes) and marker in buffer:
                    return buffer
                if isinstance(marker, re.Pattern) and marker.search(buffer):
                    return buffer
            chunk = await reader.read(4096)
            if not chunk:
                raise asyncio.IncompleteReadError(buffer, None)
            buffer += chunk
