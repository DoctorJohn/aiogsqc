import struct

from aiogsqc import VelorenClient
from tests.fakes.servers import run_udp_server


def test_default_port():
    assert VelorenClient("127.0.0.1").port == 14006


def build_veloren_handler(p: int = 0xD774A3F3DEA10F8A):
    def handle(request: bytes):
        assert len(request) == 263 and request.endswith(b"veloren")
        assert request[:2] == b"\x00\x00"
        client_p, kind = struct.unpack(">QI", request[2:14])
        if client_p != p:
            return [struct.pack(">IQH", 2, p, 0)]
        assert kind == 2
        return [struct.pack(">IIIqHHB", 1, 1, 0xDA6626E6, 1793074360, 3, 100, 2)]

    return handle


async def test_veloren():
    async with run_udp_server(build_veloren_handler()) as (port, requests):
        result = await VelorenClient("127.0.0.1", port).query()
    assert len(requests) == 2
    assert result.version == "da6626e6"
    assert result.player_count == 3
    assert result.max_players == 100
    assert result.players is None
    assert result.raw.battle_mode == "global_pve"
    assert result.raw.git_datetime.year == 2026
