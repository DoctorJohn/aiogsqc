import pytest

from aiogsqc import EuroTruckSimulator2Client
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import build_full_a2s_handler, encode_info


def test_default_port():
    assert EuroTruckSimulator2Client("127.0.0.1").port == 27016


@pytest.mark.parametrize(
    ("keywords", "password"),
    [
        # Keywords sent by a live 1.5x server without and with a password.
        ("ZABlAEsAAAA=", False),
        ("ZABlAEsBAAA=", True),
        # Unexpected keywords keep the A2S password flag.
        ("not base64!", False),
        ("ZAA=", False),
    ],
)
async def test_password_from_keywords(keywords: str, password: bool):
    info = encode_info(name="aiogsqc trucks", password=False, keywords=keywords)
    async with run_udp_server(build_full_a2s_handler(info=info)) as (port, _):
        result = await EuroTruckSimulator2Client("127.0.0.1", port).query()
    assert result.name == "aiogsqc trucks"
    assert result.is_password_protected is password
