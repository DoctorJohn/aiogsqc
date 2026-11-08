from aiogsqc import ArkSurvivalEvolvedClient
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import build_a2s_handler, encode_info, encode_rules


def test_default_port():
    assert ArkSurvivalEvolvedClient("127.0.0.1").port == 27015


async def test_version_is_moved_out_of_the_name():
    info = encode_info(name="My Ark Server - (v358.24)")
    handler = build_a2s_handler(info, rules=encode_rules({"ServerPassword_b": "true"}))
    async with run_udp_server(handler) as (port, _):
        result = await ArkSurvivalEvolvedClient(
            "127.0.0.1", port, players=False, rules=True
        ).query()
    assert result.name == "My Ark Server"
    assert result.version == "358.24"
    assert result.is_password_protected is True


async def test_name_without_version():
    async with run_udp_server(build_a2s_handler(encode_info(name="Plain"))) as (
        port,
        _,
    ):
        result = await ArkSurvivalEvolvedClient(
            "127.0.0.1", port, players=False
        ).query()
    assert result.name == "Plain"
    assert result.version == "1.0.0.0"
