import struct

from aiogsqc import MindustryClient
from tests.fakes.servers import run_udp_server


def test_default_port():
    assert MindustryClient("127.0.0.1").port == 6567


def encode_pascal_string(value: str) -> bytes:
    encoded = value.encode()
    return bytes([len(encoded)]) + encoded


def encode_mindustry_data(*, mode_name: str | None = None, build: int = 146) -> bytes:
    data = (
        encode_pascal_string("My Server")
        + encode_pascal_string("Ancient Caldera")
        + struct.pack(">iii", 4, 12, build)
        + encode_pascal_string("official")
        + bytes([3])
        + struct.pack(">i", 0)
        + encode_pascal_string("Come play")
    )
    if mode_name is not None:
        data += encode_pascal_string(mode_name)
    return data


async def test_mindustry():
    def handle(request: bytes):
        assert request == b"\xfe\x01"
        return [encode_mindustry_data()]

    async with run_udp_server(handle) as (port, _):
        result = await MindustryClient("127.0.0.1", port).query()
    assert result.name == "My Server"
    assert result.description == "Come play"
    assert result.map == "Ancient Caldera"
    assert result.version == "146"
    assert result.player_count == 4
    assert result.max_players is None
    assert result.players is None
    assert result.raw.wave == 12
    assert result.raw.game_mode == "pvp"
    assert result.raw.mode_name is None


async def test_mindustry_custom_build_and_mode():
    async with run_udp_server(
        lambda r: [encode_mindustry_data(mode_name="Hex", build=-1)]
    ) as (
        port,
        _,
    ):
        result = await MindustryClient("127.0.0.1", port).query()
    assert result.version == "custom"
    assert result.raw.mode_name == "Hex"
