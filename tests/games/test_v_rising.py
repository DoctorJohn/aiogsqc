from aiogsqc import VRisingClient
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import build_full_a2s_handler


def test_default_port():
    assert VRisingClient("127.0.0.1").port == 9877


async def test_description_from_rules():
    # A live server splits the description into 120 character chunks.
    rules = {
        "desc1": "b" * 120,
        "desc0": "a" * 120,
        "desc2": "c" * 79,
        "settings0": "x",
    }
    async with run_udp_server(build_full_a2s_handler(rules=rules)) as (port, _):
        result = await VRisingClient("127.0.0.1", port).query()
    assert result.description == "a" * 120 + "b" * 120 + "c" * 79


async def test_without_description():
    async with run_udp_server(build_full_a2s_handler(rules={"settings0": "x"})) as (
        port,
        _,
    ):
        result = await VRisingClient("127.0.0.1", port).query()
    assert result.description is None
