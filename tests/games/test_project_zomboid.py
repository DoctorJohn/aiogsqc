from aiogsqc import Player, ProjectZomboidClient
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import build_full_a2s_handler, encode_info

# Rules and keywords of a live build 42.21 server, trimmed.
RULES = {
    "description": "Testing aiogsqc",
    "lastWipe": "1794103874",
    "modCount": "0",
    "public": "0",
    "pvp": "1",
    "version": "42.21",
}


def test_default_port():
    assert ProjectZomboidClient("127.0.0.1").port == 16261


async def test_query():
    info = encode_info(
        name="aiogsqc zomboid",
        map_="Muldraugh, KY",
        players=1,
        max_players=6,
        keywords="hidden;vanilla;pvp;VERSION:42.21",
    )
    handler = build_full_a2s_handler(
        info=info, players=[("Alice", 0, 12.5)], rules=RULES
    )
    async with run_udp_server(handler) as (port, _):
        result = await ProjectZomboidClient("127.0.0.1", port).query()
    assert result.name == "aiogsqc zomboid"
    assert result.description == "Testing aiogsqc"
    assert result.version == "42.21"
    assert result.map == "Muldraugh, KY"
    assert result.player_count == 1
    assert result.max_players == 6
    assert result.players == (Player(name="Alice"),)


async def test_version_from_rules_without_keyword():
    info = encode_info(keywords="hidden;vanilla")
    async with run_udp_server(build_full_a2s_handler(info=info, rules=RULES)) as (
        port,
        _,
    ):
        result = await ProjectZomboidClient("127.0.0.1", port).query()
    assert result.version == "42.21"


async def test_empty_description():
    async with run_udp_server(build_full_a2s_handler(rules={"description": ""})) as (
        port,
        _,
    ):
        result = await ProjectZomboidClient("127.0.0.1", port).query()
    assert result.description is None
    assert result.version == "1.0.0.0"
