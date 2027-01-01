from typing import Any

import httpx
import pytest
import respx

from aiogsqc import QueryResponseInvalidError, SpaceStation14Client

STATUS_URL = "http://127.0.0.1:1212/status"
INFO_URL = "http://127.0.0.1:1212/info?can_skip_build=1"

STATUS: dict[str, Any] = {
    "name": "aiogsqc ss14",
    "players": 3,
    "tags": ["lang:en"],
    "map": "Packed",
    "round_id": 1,
    "soft_max_players": 30,
    "panic_bunker": False,
    "run_level": 1,
    "preset": "Secret",
}
INFO: dict[str, Any] = {
    "connect_address": "",
    "auth": {"mode": "Required", "public_key": "a2V5"},
    "build": {
        "engine_version": "294.0.3",
        "fork_id": "wizards",
        "version": "52cf1558aa0f1e8125231a410c12fd090bbc235c",
    },
    "desc": "Testing aiogsqc",
}


def test_default_port():
    assert SpaceStation14Client("127.0.0.1").port == 1212


async def test_query(respx_mock: respx.MockRouter):
    respx_mock.get(STATUS_URL).respond(json=STATUS)
    respx_mock.get(INFO_URL).respond(json=INFO)
    result = await SpaceStation14Client("127.0.0.1").query()
    assert result.name == "aiogsqc ss14"
    assert result.description == "Testing aiogsqc"
    assert result.map == "Packed"
    assert result.version == "52cf1558aa0f1e8125231a410c12fd090bbc235c"
    assert result.player_count == 3
    assert result.max_players == 30
    assert result.players is None
    assert result.is_password_protected is None
    assert result.game_port is None
    assert result.raw.status["preset"] == "Secret"
    assert result.raw.info["build"]["engine_version"] == "294.0.3"


async def test_missing_optional_fields(respx_mock: respx.MockRouter):
    # Without a selected map the server sends null, and servers hosting their own
    # client download send no build until it has been packaged.
    respx_mock.get(STATUS_URL).respond(
        json={"name": "aiogsqc ss14", "players": 0, "map": None}
    )
    respx_mock.get(INFO_URL).respond(json={"build": None, "desc": ""})
    result = await SpaceStation14Client("127.0.0.1").query()
    assert result.player_count == 0
    assert result.max_players is None
    assert result.map is None
    assert result.version is None
    assert result.description is None


@pytest.mark.parametrize(
    ("connect_address", "game_port"),
    [
        ("udp://ss14.example.com:1213", 1213),
        ("udp://ss14.example.com", None),
        ("udp://ss14.example.com:invalid", None),
        (None, None),
    ],
)
async def test_connect_address(
    respx_mock: respx.MockRouter, connect_address: str | None, game_port: int | None
):
    respx_mock.get(STATUS_URL).respond(json=STATUS)
    respx_mock.get(INFO_URL).respond(json=INFO | {"connect_address": connect_address})
    result = await SpaceStation14Client("127.0.0.1").query()
    assert result.game_port == game_port


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"name": "aiogsqc ss14"}),
        httpx.Response(200, json={"name": "aiogsqc ss14", "players": "3"}),
        httpx.Response(500),
    ],
    ids=["no json", "no object", "no players", "invalid players", "error status"],
)
async def test_invalid_status(respx_mock: respx.MockRouter, response: httpx.Response):
    respx_mock.get(STATUS_URL).mock(return_value=response)
    respx_mock.get(INFO_URL).respond(json=INFO)
    with pytest.raises(QueryResponseInvalidError):
        await SpaceStation14Client("127.0.0.1").query()


async def test_invalid_info(respx_mock: respx.MockRouter):
    respx_mock.get(STATUS_URL).respond(json=STATUS)
    respx_mock.get(INFO_URL).respond(404)
    with pytest.raises(QueryResponseInvalidError, match="404"):
        await SpaceStation14Client("127.0.0.1").query()
