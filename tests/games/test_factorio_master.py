import pytest
import respx

from aiogsqc import (
    FactorioMasterClient,
    Player,
    QueryResponseInvalidError,
    QueryServerNotFoundError,
)

URL = "https://multiplayer.factorio.com/get-game-details/203.0.113.5:34197"

GAME = {
    "name": "Public Factory",
    "description": "",
    "max_players": 0,
    "players": ["alice"],
    "has_password": False,
    "application_version": {"game_version": "2.1.24", "build_version": 1},
}


def test_default_port():
    assert FactorioMasterClient("127.0.0.1").port == 34197


async def test_query(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(json=GAME)
    result = await FactorioMasterClient("203.0.113.5").query()
    assert result.name == "Public Factory"
    assert result.description is None
    assert result.version == "2.1.24"
    assert result.players == (Player(name="alice"),)
    assert result.max_players is None
    assert result.is_password_protected is False


async def test_not_found(respx_mock: respx.MockRouter):
    # Response of the live matchmaking server for unknown addresses.
    respx_mock.get(URL).respond(404, json={"message": "no game for given host_address"})
    with pytest.raises(QueryServerNotFoundError):
        await FactorioMasterClient("203.0.113.5").query()


async def test_other_error_status_is_invalid(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(500)
    with pytest.raises(QueryResponseInvalidError, match="500"):
        await FactorioMasterClient("203.0.113.5").query()
