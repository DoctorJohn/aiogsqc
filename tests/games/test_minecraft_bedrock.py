import struct

import pytest

from aiogsqc import (
    MinecraftBedrockClient,
    MinecraftBedrockNetherNetRaw,
    MinecraftBedrockRakNetRaw,
    QueryResponseInvalidError,
    QueryTimeoutError,
)
from aiogsqc._reader import encode_varint
from tests.fakes.servers import run_udp_server


def test_default_ports():
    client = MinecraftBedrockClient("127.0.0.1")
    assert client.port == 19132
    assert client.discovery_port == 7551
    assert client.transport == "auto"


MAGIC = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")


def build_bedrock_handler(status: str):
    def handle(request: bytes):
        assert request[0] == 0x01 and request[9:25] == MAGIC
        encoded = status.encode()
        return [
            b"\x1c"
            + request[1:9]
            + struct.pack(">Q", 1234)
            + MAGIC
            + struct.pack(">H", len(encoded))
            + encoded
        ]

    return handle


async def test_bedrock():
    status = "MCPE;§bMy Server;844;1.21.111;3;10;1234;Bedrock level;Survival;1;19132;19133;0;"
    async with run_udp_server(build_bedrock_handler(status)) as (port, _):
        result = await MinecraftBedrockClient(
            "127.0.0.1", port, transport="raknet"
        ).query()
    assert result.name == "My Server"
    assert result.map == "Bedrock level"
    assert result.version == "1.21.111"
    assert result.player_count == 3
    assert result.max_players == 10
    assert result.players is None
    assert result.game_port == 19132
    raw = result.raw
    assert isinstance(raw, MinecraftBedrockRakNetRaw)
    assert raw.edition == "MCPE"
    assert raw.protocol == 844
    assert raw.server_guid == 1234
    assert raw.game_mode == "Survival"
    assert raw.game_mode_id == 1
    assert raw.port_v6 == 19133
    assert raw.extra == ("0",)


async def test_bedrock_minimal_status():
    async with run_udp_server(build_bedrock_handler("MCPE;Server;1;1.0;0;5")) as (
        port,
        _,
    ):
        result = await MinecraftBedrockClient(
            "127.0.0.1", port, transport="raknet"
        ).query()
    assert result.name == "Server"
    assert result.map is None
    assert isinstance(result.raw, MinecraftBedrockRakNetRaw)
    assert result.raw.level_name is None


async def test_bedrock_ignores_foreign_pongs():
    status = "MCPE;Server;1;1.0;0;5"

    def handle(request: bytes):
        stale = b"\x1c" + b"\x00" * 8 + struct.pack(">Q", 1) + MAGIC + b"\x00\x00"
        return [stale, *build_bedrock_handler(status)(request)]

    async with run_udp_server(handle) as (port, _):
        result = await MinecraftBedrockClient(
            "127.0.0.1", port, transport="raknet"
        ).query()
    assert result.name == "Server"


def test_nethernet_packet_roundtrip():
    response = MinecraftBedrockClient.nethernet_response
    packet = MinecraftBedrockClient.encode_nethernet_packet(response, 7, b"body")
    decoded = MinecraftBedrockClient.decode_nethernet_packet(packet)
    assert decoded == (response, 7, b"body")


def test_tampered_nethernet_packet_is_invalid():
    response = MinecraftBedrockClient.nethernet_response
    packet = MinecraftBedrockClient.encode_nethernet_packet(response, 7, b"body")
    tampered = packet[:-1] + bytes([packet[-1] ^ 1])
    with pytest.raises(QueryResponseInvalidError):
        MinecraftBedrockClient.decode_nethernet_packet(tampered)


@pytest.mark.parametrize("data", [b"", b"x" * 31, b"x" * 32 + b"y" * 15])
def test_short_or_misaligned_nethernet_packet_is_invalid(data: bytes):
    with pytest.raises(QueryResponseInvalidError):
        MinecraftBedrockClient.decode_nethernet_packet(data)


def test_nethernet_response_body():
    encoded = b"hello".hex().encode()
    body = struct.pack("<I", len(encoded)) + encoded
    assert MinecraftBedrockClient.decode_nethernet_response_body(body) == b"hello"
    with pytest.raises(QueryResponseInvalidError):
        MinecraftBedrockClient.decode_nethernet_response_body(
            struct.pack("<I", 2) + b"zz"
        )


def encode_nethernet_server_data() -> bytes:
    def encode_string(value: str) -> bytes:
        return bytes([len(value.encode())]) + value.encode()

    def encode_zigzag(value: int) -> bytes:
        return encode_varint(value << 1 if value >= 0 else (-value << 1) - 1)

    return (
        b"\x07"
        + encode_string("\u00a7aNether Server")
        + encode_zigzag(2225)
        + encode_string("1.26.63")
        + encode_string("Bedrock level")
        + encode_zigzag(2)
        + encode_zigzag(10)
        + encode_zigzag(1)
        + b"\x00\x01\x01\x00"
        + encode_string("abc123")
        + encode_zigzag(4)
    )


def build_nethernet_handler(server_data: bytes, network_id: int = 42):
    def handle(request: bytes):
        packet_id, _, body = MinecraftBedrockClient.decode_nethernet_packet(request)
        assert packet_id == MinecraftBedrockClient.nethernet_request and body == b""
        encoded = server_data.hex().encode()
        response_body = struct.pack("<I", len(encoded)) + encoded
        return [
            b"not a nethernet packet",
            MinecraftBedrockClient.encode_nethernet_packet(
                MinecraftBedrockClient.nethernet_response, network_id, response_body
            ),
        ]

    return handle


async def test_bedrock_nethernet():
    handler = build_nethernet_handler(encode_nethernet_server_data())
    async with run_udp_server(handler) as (discovery_port, _):
        client = MinecraftBedrockClient(
            "127.0.0.1", transport="nethernet", discovery_port=discovery_port
        )
        result = await client.query()
    assert result.name == "Nether Server"
    assert result.map == "Bedrock level"
    assert result.version == "1.26.63"
    assert result.player_count == 2
    assert result.max_players == 10
    raw = result.raw
    assert isinstance(raw, MinecraftBedrockNetherNetRaw)
    assert raw.network_id == 42
    assert raw.protocol == 2225
    assert raw.game_type == 1
    assert raw.hardcore is True
    assert raw.accepts_online_auth is True
    assert raw.nonce == "abc123"
    assert raw.connection_type == 4


async def test_bedrock_auto_uses_the_answering_transport():
    handler = build_nethernet_handler(encode_nethernet_server_data())
    async with (
        run_udp_server(lambda request: []) as (port, _),
        run_udp_server(handler) as (discovery_port, _),
    ):
        client = MinecraftBedrockClient(
            "127.0.0.1", port, discovery_port=discovery_port
        )
        result = await client.query()
    assert isinstance(result.raw, MinecraftBedrockNetherNetRaw)

    status = "MCPE;RakNet Server;1;1.0;0;5"
    async with (
        run_udp_server(build_bedrock_handler(status)) as (port, _),
        run_udp_server(lambda request: []) as (discovery_port, _),
    ):
        client = MinecraftBedrockClient(
            "127.0.0.1", port, discovery_port=discovery_port
        )
        result = await client.query()
    assert isinstance(result.raw, MinecraftBedrockRakNetRaw)


async def test_bedrock_auto_times_out_if_nothing_answers():
    async with (
        run_udp_server(lambda request: []) as (port, _),
        run_udp_server(lambda request: []) as (discovery_port, _),
    ):
        client = MinecraftBedrockClient(
            "127.0.0.1", port, discovery_port=discovery_port, timeout=0.2
        )
        with pytest.raises(QueryTimeoutError):
            await client.query()
