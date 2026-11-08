import base64

import pytest
import respx

from aiogsqc import (
    PalworldClient,
    Player,
    QueryAuthenticationError,
    QueryResponseInvalidError,
)

API = "http://127.0.0.1:8212/v1/api"


def test_default_port():
    assert PalworldClient("127.0.0.1", password="x").port == 8212


def mock_api(respx_mock: respx.MockRouter) -> respx.Route:
    # Responses of a live v1.0.5 server, with a player added.
    info = respx_mock.get(f"{API}/info").respond(
        json={
            "version": "v1.0.5.102999",
            "servername": "aiogsqc palworld",
            "description": "Testing aiogsqc",
            "worldguid": "687D020AFA2C41DCA2B66E173CDE2A4A",
        }
    )
    respx_mock.get(f"{API}/players").respond(
        json={"players": [{"name": "alice", "level": 12, "userId": "steam_1"}]}
    )
    respx_mock.get(f"{API}/metrics").respond(
        json={"currentplayernum": 1, "maxplayernum": 32, "serverfps": 59, "days": 0}
    )
    return info


async def test_query(respx_mock: respx.MockRouter):
    info = mock_api(respx_mock)
    result = await PalworldClient("127.0.0.1", password="hunter2").query()

    expected = "Basic " + base64.b64encode(b"admin:hunter2").decode()
    assert info.calls.last.request.headers["Authorization"] == expected
    assert result.name == "aiogsqc palworld"
    assert result.description == "Testing aiogsqc"
    assert result.version == "v1.0.5.102999"
    assert result.player_count == 1
    assert result.max_players == 32
    assert result.players == (Player(name="alice"),)
    assert result.raw.players[0]["level"] == 12
    assert result.raw.metrics["serverfps"] == 59


async def test_wrong_password(respx_mock: respx.MockRouter):
    respx_mock.get(f"{API}/info").respond(401)
    with pytest.raises(QueryAuthenticationError):
        await PalworldClient("127.0.0.1", password="wrong").query()


async def test_error_status_is_invalid(respx_mock: respx.MockRouter):
    respx_mock.get(f"{API}/info").respond(500)
    with pytest.raises(QueryResponseInvalidError, match="500"):
        await PalworldClient("127.0.0.1", password="secret").query()
