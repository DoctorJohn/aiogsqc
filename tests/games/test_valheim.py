from aiogsqc import ValheimClient
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import build_full_a2s_handler, encode_info


def test_default_port():
    assert ValheimClient("127.0.0.1").port == 2457


async def test_version_from_keywords():
    info = encode_info(name="Viking", map_="Viking", keywords="g=1.0.21,n=41,m=")
    async with run_udp_server(build_full_a2s_handler(info=info)) as (port, _):
        result = await ValheimClient("127.0.0.1", port).query()
    assert result.name == "Viking"
    assert result.version == "1.0.21"
    assert result.map is None


def test_parse_keywords():
    assert ValheimClient.parse_keywords("g=1.0.21,n=41,m=") == {
        "g": "1.0.21",
        "n": "41",
        "m": "",
    }
    assert ValheimClient.parse_keywords(None) == {}
