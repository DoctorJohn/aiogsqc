from aiogsqc import UnturnedClient
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import build_full_a2s_handler, encode_info

# Rules of a live 3.26.3.14 server.
RULES = {
    "BookmarkHost": "",
    "Browser_Desc_Full_Count": "1",
    "Browser_Desc_Full_Line_0": "RnVsbCB0ZXh0",
    "Browser_Desc_Hint": "<color=red>Hint</color> text",
    "Browser_Icon": "",
    "Cfg_Count": "0",
    "GameVersion": "3.26.3.14",
    "rocketplugins": "",
}


def test_default_port():
    assert UnturnedClient("127.0.0.1").port == 27015


async def test_query():
    info = encode_info(name="aiogsqc unturned", map_="PEI", password=True)
    async with run_udp_server(build_full_a2s_handler(info=info, rules=RULES)) as (
        port,
        _,
    ):
        result = await UnturnedClient("127.0.0.1", port).query()
    assert result.name == "aiogsqc unturned"
    assert result.description == "Hint text"
    assert result.version == "3.26.3.14"
    assert result.map == "PEI"
    assert result.is_password_protected is True


async def test_without_rules():
    async with run_udp_server(
        build_full_a2s_handler(rules={"Browser_Desc_Hint": ""})
    ) as (
        port,
        _,
    ):
        result = await UnturnedClient("127.0.0.1", port).query()
    assert result.description is None
    assert result.version == "1.0.0.0"
