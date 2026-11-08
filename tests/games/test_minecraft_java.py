import asyncio
import json
import struct

import pytest

from aiogsqc import MinecraftJavaClient, Player, QueryResponseInvalidError
from aiogsqc._reader import Reader, encode_varint
from tests.fakes.servers import run_tcp_server


def test_default_port():
    assert MinecraftJavaClient("127.0.0.1").port == 25565


def encode_mc_packet(packet_id: int, data: bytes = b"") -> bytes:
    body = encode_varint(packet_id) + data
    return encode_varint(len(body)) + body


async def read_mc_packet(reader: asyncio.StreamReader) -> Reader:
    length = 0
    for position in range(5):
        byte = (await reader.readexactly(1))[0]
        length |= (byte & 0x7F) << (7 * position)
        if not byte & 0x80:
            break
    return Reader(await reader.readexactly(length), byteorder="big")


def build_slp_handler(
    status: dict, *, pong: bool = True, handshakes: list | None = None
):
    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        handshake = await read_mc_packet(reader)
        assert handshake.read_varint() == 0x00
        protocol = handshake.read_varint()
        host = handshake.read(handshake.read_varint()).decode()
        port = handshake.read_u16()
        next_state = handshake.read_varint()
        if handshakes is not None:
            handshakes.append((protocol, host, port, next_state))
        assert (await read_mc_packet(reader)).read_varint() == 0x00

        text = json.dumps(status).encode()
        writer.write(encode_mc_packet(0x00, encode_varint(len(text)) + text))
        await writer.drain()

        ping = await read_mc_packet(reader)
        assert ping.read_varint() == 0x01
        if pong:
            writer.write(encode_mc_packet(0x01, ping.read(8)))
            await writer.drain()

    return handle


STATUS = {
    "version": {"name": "26.3", "protocol": 999},
    "players": {
        "max": 20,
        "online": 3,
        "sample": [
            {"name": "Alice", "id": "4566e69f-c907-48ee-8d71-d7ba5aa00d20"},
            {"name": "Bob", "id": "4566e69f-c907-48ee-8d71-d7ba5aa00d21"},
        ],
    },
    "description": {
        "text": "",
        "extra": [
            {"text": "Hello ", "color": "gold"},
            {"text": "§lworld", "extra": [{"text": "!"}]},
        ],
    },
    "favicon": "data:image/png;base64,AAAA",
    "enforcesSecureChat": True,
}


async def test_server_list_ping():
    handshakes: list = []
    async with run_tcp_server(build_slp_handler(STATUS, handshakes=handshakes)) as port:
        result = await MinecraftJavaClient("127.0.0.1", port).query()

    assert handshakes == [(-1, "127.0.0.1", port, 1)]
    assert result.description == "Hello world!"
    assert result.name is None
    assert result.version == "26.3"
    assert result.player_count == 3
    assert result.max_players == 20
    assert result.players == (Player(name="Alice"), Player(name="Bob"))
    assert result.raw.legacy is False
    assert result.raw.protocol == 999
    assert result.raw.favicon == "data:image/png;base64,AAAA"
    assert result.raw.status["enforcesSecureChat"] is True
    assert result.raw.players_sample is not None
    assert result.raw.players_sample[0].id == "4566e69f-c907-48ee-8d71-d7ba5aa00d20"


async def test_server_list_ping_without_pong_and_sample():
    status = {
        "version": {"name": "1.8", "protocol": 47},
        "players": {"max": 5, "online": 2},
        "description": "§aPlain §rMOTD",
    }
    async with run_tcp_server(build_slp_handler(status, pong=False)) as port:
        result = await MinecraftJavaClient("127.0.0.1", port, timeout=0.5).query()
    assert result.description == "Plain MOTD"
    assert result.players is None
    assert result.raw.players_sample is None


async def test_empty_server_has_empty_player_list():
    status = {
        "version": {"name": "x", "protocol": 1},
        "players": {"max": 5, "online": 0},
    }
    async with run_tcp_server(build_slp_handler(status)) as port:
        result = await MinecraftJavaClient("127.0.0.1", port).query()
    assert result.players == ()
    assert result.description is None


def build_legacy_handler(response: str):
    """A pre 1.7 server: kicks on anything but FE, answers FE with a kick packet."""

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        if (await reader.readexactly(1)) != b"\xfe":
            writer.write(b"\xff" + struct.pack(">H", 5) + "Error".encode("utf-16-be"))
            await writer.drain()
            return
        encoded = response.encode("utf-16-be")
        writer.write(b"\xff" + struct.pack(">H", len(encoded) // 2) + encoded)
        await writer.drain()

    return handle


async def test_legacy_ping_fallback():
    response = "§1\x0061\x001.5.2\x00A §cMinecraft§r Server\x004\x0010"
    async with run_tcp_server(build_legacy_handler(response)) as port:
        result = await MinecraftJavaClient("127.0.0.1", port).query()
    assert result.raw.legacy is True
    assert result.raw.protocol == 61
    assert result.version == "1.5.2"
    assert result.description == "A Minecraft Server"
    assert result.player_count == 4
    assert result.max_players == 10
    assert result.players is None


async def test_beta_legacy_ping():
    async with run_tcp_server(build_legacy_handler("Old server§1§20")) as port:
        result = await MinecraftJavaClient("127.0.0.1", port).query()
    assert result.description == "Old server"
    assert result.version is None
    assert result.player_count == 1
    assert result.max_players == 20


async def test_garbage_response_is_invalid():
    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        await reader.read(1)
        writer.write(b"\x00\x01\x02")
        await writer.drain()

    async with run_tcp_server(handle) as port:
        with pytest.raises(QueryResponseInvalidError):
            await MinecraftJavaClient("127.0.0.1", port).query()
