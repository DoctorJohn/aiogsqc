import pytest

from aiogsqc import QueryAuthenticationError, RconConnection
from tests.fakes.rcon import build_rcon_handler
from tests.fakes.servers import run_tcp_server

OUTPUTS = {"status": "all good", "echo ünïcode": "ünïcode"}


async def test_execute():
    async with (
        run_tcp_server(build_rcon_handler("secret", OUTPUTS)) as port,
        await RconConnection.open("127.0.0.1", port, "secret", timeout=1) as rcon,
    ):
        assert await rcon.execute("status") == "all good"
        assert await rcon.execute("echo ünïcode") == "ünïcode"


async def test_wrong_password():
    async with run_tcp_server(build_rcon_handler("secret", OUTPUTS)) as port:
        with pytest.raises(QueryAuthenticationError):
            await RconConnection.open("127.0.0.1", port, "wrong", timeout=1)
