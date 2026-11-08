from aiogsqc import Player, StarboundClient
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import build_full_a2s_handler, encode_info


def test_default_port():
    assert StarboundClient("127.0.0.1").port == 21025


async def test_query():
    handler = build_full_a2s_handler(
        info=encode_info(name="My Server", map_="World", players=1, max_players=8),
        players=[("Alice", 0, 12.5)],
    )
    async with run_udp_server(handler) as (port, _):
        result = await StarboundClient("127.0.0.1", port).query()
    assert result.name == "My Server"
    assert result.map == "World"
    assert result.player_count == 1
    assert result.max_players == 8
    assert result.players == (Player(name="Alice"),)


async def test_placeholders_are_dropped():
    # A live 1.4.4 server reports map "Unknown" and game port 0.
    info = encode_info(name="aiogsqc starbound", map_="Unknown", port=0)
    async with run_udp_server(build_full_a2s_handler(info=info)) as (port, _):
        result = await StarboundClient("127.0.0.1", port).query()
    assert result.map is None
    assert result.game_port is None
