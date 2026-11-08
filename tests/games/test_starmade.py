import asyncio
import struct

import pytest

from aiogsqc import QueryResponseInvalidError, StarMadeClient
from tests.fakes.servers import run_tcp_server


def test_default_port():
    assert StarMadeClient("127.0.0.1").port == 4242


def build_starmade_handler(parameters: tuple[int, bytes]):
    """Fake server, ``parameters`` is the parameter count and the encoded values."""
    count, values = parameters

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        assert await reader.readexactly(13) == bytes.fromhex(
            "000000092affff016f00000000"
        )
        body = b"\x2a\xff\xff\x01\x6f" + struct.pack(">i", count) + values
        writer.write(
            struct.pack(">i", len(body)) + struct.pack(">q", 1700000000000) + body
        )
        await writer.drain()

    return handle


def encode_sm_string(value: str) -> bytes:
    return b"\x04" + struct.pack(">H", len(value.encode())) + value.encode()


async def test_starmade():
    # Layout of a real 0.305.14 server, except for the float version older ones send.
    values = (
        b"\x06\x04"
        + b"\x03"
        + struct.pack(">f", 0.2)
        + encode_sm_string("StarMade Server")
        + encode_sm_string("Welcome")
        + b"\x02"
        + struct.pack(">q", 1699999999999)
        + b"\x01"
        + struct.pack(">i", 3)
        + b"\x01"
        + struct.pack(">i", 32)
        + encode_sm_string("-1~/~1.0")
    )
    async with run_tcp_server(build_starmade_handler((8, values))) as port:
        result = await StarMadeClient("127.0.0.1", port).query()
    assert result.name == "StarMade Server"
    assert result.description == "Welcome"
    assert result.version == "0.2"
    assert result.player_count == 3
    assert result.max_players == 32
    assert result.raw.start_time == 1699999999999
    assert result.raw.info_version == 4
    assert result.raw.values[-1] == "-1~/~1.0"


async def test_starmade_unknown_type_is_invalid():
    async with run_tcp_server(build_starmade_handler((1, b"\x63"))) as port:
        with pytest.raises(QueryResponseInvalidError):
            await StarMadeClient("127.0.0.1", port).query()
