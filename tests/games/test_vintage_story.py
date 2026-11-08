import pytest
import respx

from aiogsqc import (
    QueryResponseInvalidError,
    QueryServerNotFoundError,
    VintageStoryMasterClient,
)

URL = "https://masterserver.vintagestory.at/api/v1/servers/list"

SERVERS = {
    "status": "ok",
    "data": [
        {"serverName": "Other", "serverIP": "198.51.100.1:42420"},
        {
            "serverName": "My Village",
            "serverIP": "203.0.113.5",
            "maxPlayers": "16",
            "players": 2,
            "gameVersion": "1.21.0",
            "hasPassword": True,
            "gameDescription": "Cozy",
        },
    ],
}


def test_default_port():
    assert VintageStoryMasterClient("127.0.0.1").port == 42420


async def test_query(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(json=SERVERS)
    result = await VintageStoryMasterClient("203.0.113.5").query()
    assert result.name == "My Village"
    assert result.description == "Cozy"
    assert result.player_count == 2
    assert result.max_players == 16
    assert result.is_password_protected is True
    assert result.players is None


async def test_not_found(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(json=SERVERS)
    with pytest.raises(QueryServerNotFoundError):
        await VintageStoryMasterClient("203.0.113.5", 42421).query()


async def test_error_status_is_invalid(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(503)
    with pytest.raises(QueryResponseInvalidError, match="503"):
        await VintageStoryMasterClient("203.0.113.5").query()
