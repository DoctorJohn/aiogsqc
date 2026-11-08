"""StarMade.

The server answers a server info request on its game port with a typed parameter list.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import ClassVar, TypeVar

from aiogsqc._reader import Reader
from aiogsqc._text import clean
from aiogsqc.client import Client
from aiogsqc.errors import QueryResponseInvalidError
from aiogsqc.result import QueryResult

T = TypeVar("T")


@dataclass(frozen=True, slots=True, kw_only=True)
class StarMadeRaw:
    info_version: int | None
    version: str | None
    name: str | None
    description: str | None
    start_time: int | None
    """Server start time as a UNIX timestamp in milliseconds."""
    players: int | None
    max_players: int | None
    values: tuple[int | float | str | bool, ...]
    """All values in the order the server sent them."""


class StarMadeClient(Client[StarMadeRaw]):
    """StarMade. The protocol does not reveal player names."""

    default_port = 4242

    request: ClassVar[bytes] = bytes.fromhex("000000092affff016f00000000")
    """Packet length 9, check byte 0x2a, packet ID -1, command 0x01 (server info),
    type 0x6f (parameterized command), empty parameter list."""
    check_byte: ClassVar[int] = 0x2A
    max_packet_size: ClassVar[int] = 64 * 1024
    max_parameters: ClassVar[int] = 256

    type_int: ClassVar[int] = 1
    type_long: ClassVar[int] = 2
    type_float: ClassVar[int] = 3
    type_string: ClassVar[int] = 4
    type_boolean: ClassVar[int] = 5
    type_byte: ClassVar[int] = 6
    type_short: ClassVar[int] = 7

    async def _query(self) -> QueryResult[StarMadeRaw]:
        async with asyncio.timeout(self.timeout):
            reader, writer = await asyncio.open_connection(self.host, self.port)
            try:
                started = time.perf_counter()
                writer.write(self.request)
                await writer.drain()
                length = int.from_bytes(await reader.readexactly(4))
                if not 5 <= length <= self.max_packet_size:
                    raise QueryResponseInvalidError(f"Invalid packet length {length}")
                # The length excludes the timestamp. The server may send further
                # packets on the same connection, which are ignored.
                packet = await reader.readexactly(length + 8)
                latency = time.perf_counter() - started
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass

        r = Reader(packet, byteorder="big")
        r.skip(8)  # Timestamp.
        if r.read_u8() != self.check_byte:
            raise QueryResponseInvalidError("Invalid StarMade check byte")
        r.skip(4)  # Packet ID, command ID and command type.
        values = self.parse_parameters(r.read_rest())

        raw = StarMadeRaw(
            info_version=self._pick_value(values, 0, int),
            version=self._coerce_version(values[1] if len(values) > 1 else None),
            name=self._pick_value(values, 2, str),
            description=self._pick_value(values, 3, str),
            start_time=self._pick_value(values, 4, int),
            players=self._pick_value(values, 5, int),
            max_players=self._pick_value(values, 6, int),
            values=values,
        )
        return QueryResult(
            name=clean(raw.name),
            description=clean(raw.description),
            map=None,
            version=raw.version,
            player_count=raw.players or 0,
            max_players=raw.max_players,
            players=None,
            is_password_protected=None,
            game_port=None,
            latency=latency,
            raw=raw,
        )

    @classmethod
    def parse_parameters(cls, data: bytes) -> tuple[int | float | str | bool, ...]:
        """Parse a parameter count followed by that many typed values."""
        r = Reader(data, byteorder="big")
        count = r.read_i32()
        if not 0 <= count <= cls.max_parameters:
            raise QueryResponseInvalidError(f"Invalid StarMade parameter count {count}")
        values: list[int | float | str | bool] = []
        for _ in range(count):
            kind = r.read_u8()
            if kind == cls.type_int:
                values.append(r.read_i32())
            elif kind == cls.type_long:
                values.append(r.read_i64())
            elif kind == cls.type_float:
                values.append(r.read_f32())
            elif kind == cls.type_string:
                values.append(r.read_pascal_string(length_size=2))
            elif kind == cls.type_boolean:
                values.append(bool(r.read_u8()))
            elif kind == cls.type_byte:
                values.append(r.read_i8())
            elif kind == cls.type_short:
                values.append(r.read_i16())
            else:
                raise QueryResponseInvalidError(
                    f"Unknown StarMade parameter type {kind}"
                )
        return tuple(values)

    @staticmethod
    def _pick_value(values: tuple[object, ...], index: int, kind: type[T]) -> T | None:
        """Return the value at ``index`` if it has the expected type."""
        value = values[index] if index < len(values) else None
        if isinstance(value, kind) and not (kind is int and isinstance(value, bool)):
            return value
        return None

    @staticmethod
    def _coerce_version(value: object) -> str | None:
        """Newer servers send the version as a string, older ones as a float."""
        if isinstance(value, str):
            return value or None
        if isinstance(value, float):
            return f"{value:g}"
        return None
