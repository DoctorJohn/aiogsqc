import httpx
import pytest
import respx

from aiogsqc import EcoClient, Player, QueryResponseInvalidError

URL = "http://127.0.0.1:3001/frontpage"

# Info object of a live 0.14.2.1 server, trimmed, plus a GamePort as older versions send.
INFO = {
    "Description": "<color=green>aiogsqc</color> eco",
    "DetailedDescription": "Testing aiogsqc",
    "OnlinePlayers": 1,
    "TotalPlayers": 40,
    "OnlinePlayersNames": ["alice"],
    "HasPassword": True,
    "GamePort": 3000,
    "Version": "0.14.2.1 beta release-1106",
}


def test_default_port():
    assert EcoClient("127.0.0.1").port == 3001


async def test_query(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(json={"Info": INFO})
    result = await EcoClient("127.0.0.1").query()
    assert result.name == "aiogsqc eco"
    assert result.description == "Testing aiogsqc"
    assert result.version == "0.14.2.1 beta release-1106"
    assert result.player_count == 1
    assert result.max_players is None
    assert result.players == (Player(name="alice"),)
    assert result.is_password_protected is True
    assert result.game_port == 3000
    assert result.raw.info["TotalPlayers"] == 40


async def test_invalid_json(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(text="<html>")
    with pytest.raises(QueryResponseInvalidError):
        await EcoClient("127.0.0.1").query()


async def test_missing_info(respx_mock: respx.MockRouter):
    respx_mock.get(URL).mock(return_value=httpx.Response(200, json={"Other": {}}))
    with pytest.raises(QueryResponseInvalidError):
        await EcoClient("127.0.0.1").query()


async def test_error_status_is_invalid(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(500)
    with pytest.raises(QueryResponseInvalidError, match="500"):
        await EcoClient("127.0.0.1").query()
