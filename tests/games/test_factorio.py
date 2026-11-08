import pytest

from aiogsqc import FactorioClient, Player, QueryAuthenticationError
from tests.fakes.rcon import build_rcon_handler
from tests.fakes.servers import run_tcp_server


def test_default_port():
    assert FactorioClient("127.0.0.1", password="x").port == 27015


def test_parse_online_players():
    # Output of a live 2.1.24 server.
    assert FactorioClient.parse_online_players("Online players (0):\n") == (0, ())


FACTORIO_OUTPUTS = {
    "/players online": "Online players (2):\n  alice (online)\n  bob (online)\n",
    "/version": "2.1.24\n",
    "/config get name": "Server name: My Factory\n",
    "/config get description": "Server description: Come build\n",
    "/config get max-players": "0\n",
    "/config get password": "The server currently has a password.\n",
}


async def test_factorio_rcon():
    async with run_tcp_server(build_rcon_handler("secret", FACTORIO_OUTPUTS)) as port:
        result = await FactorioClient("127.0.0.1", port, password="secret").query()
    assert result.name == "My Factory"
    assert result.description == "Come build"
    assert result.version == "2.1.24"
    assert result.player_count == 2
    assert result.max_players is None
    assert result.is_password_protected is True
    assert result.players == (Player(name="alice"), Player(name="bob"))


async def test_factorio_rcon_wrong_password():
    async with run_tcp_server(build_rcon_handler("secret", FACTORIO_OUTPUTS)) as port:
        with pytest.raises(QueryAuthenticationError):
            await FactorioClient("127.0.0.1", port, password="wrong").query()
