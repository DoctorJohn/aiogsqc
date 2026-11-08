from aiogsqc import Player, SonsOfTheForestClient
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import build_full_a2s_handler, encode_info


def test_default_port():
    assert SonsOfTheForestClient("127.0.0.1").port == 27016


async def test_query():
    handler = build_full_a2s_handler(
        info=encode_info(name="My Server", map_="World", players=1, max_players=8),
        players=[("Alice", 0, 12.5)],
    )
    async with run_udp_server(handler) as (port, _):
        result = await SonsOfTheForestClient("127.0.0.1", port).query()
    assert result.name == "My Server"
    assert result.map == "World"
    assert result.player_count == 1
    assert result.max_players == 8
    assert result.players == (Player(name="Alice"),)
