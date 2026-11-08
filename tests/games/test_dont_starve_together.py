import gzip
import json

import pytest
import respx

from aiogsqc import (
    DontStarveTogetherMasterClient,
    QueryResponseInvalidError,
    QueryServerNotFoundError,
)

# Entry of a live server in the eu-central-1 lobby list, trimmed.
SERVER = {
    "__addr": "203.0.113.5",
    "__rowId": "4d0a7c5c046e358041f76f36314619d4",
    "name": "aiogsqc dst",
    "password": True,
    "maxconnections": 6,
    "connected": 2,
    "mode": "survival",
    "port": 10999,
    "v": 762172,
    "season": "autumn",
}


def build_lobby_url(region: str) -> str:
    return f"https://lobby-v2-cdn.klei.com/{region}-Steam.json.gz"


def encode_lobby(servers: list[dict], *, compress: bool = True) -> bytes:
    body = json.dumps({"GET": servers}).encode()
    return gzip.compress(body) if compress else body


def mock_lobby(respx_mock: respx.MockRouter, lists: dict[str, bytes | int]) -> None:
    """Serve each region's list, a status code, or an empty list by default."""
    for region in DontStarveTogetherMasterClient.regions:
        content = lists.get(region, encode_lobby([]))
        if isinstance(content, int):
            respx_mock.get(build_lobby_url(region)).respond(content)
        else:
            respx_mock.get(build_lobby_url(region)).respond(content=content)


def test_default_port():
    assert DontStarveTogetherMasterClient("127.0.0.1").port == 10999


@pytest.mark.parametrize("compress", [True, False])
async def test_found_in_any_region(respx_mock: respx.MockRouter, compress: bool):
    other = {**SERVER, "__addr": "198.51.100.1", "name": "Other"}
    mock_lobby(
        respx_mock, {"eu-central-1": encode_lobby([other, SERVER], compress=compress)}
    )

    result = await DontStarveTogetherMasterClient("203.0.113.5").query()
    assert respx_mock.calls.call_count == len(DontStarveTogetherMasterClient.regions)
    assert result.name == "aiogsqc dst"
    assert result.version == "762172"
    assert result.player_count == 2
    assert result.max_players == 6
    assert result.is_password_protected is True
    assert result.players is None
    assert result.raw.region == "eu-central-1"
    assert result.raw.server["season"] == "autumn"


async def test_single_region(respx_mock: respx.MockRouter):
    route = respx_mock.get(build_lobby_url("us-east-1")).respond(
        content=encode_lobby([SERVER])
    )
    client = DontStarveTogetherMasterClient("203.0.113.5", region="us-east-1")
    assert (await client.query()).raw.region == "us-east-1"
    assert route.call_count == respx_mock.calls.call_count == 1


async def test_not_found(respx_mock: respx.MockRouter):
    mock_lobby(respx_mock, {"eu-central-1": encode_lobby([SERVER]), "ap-east-1": 503})
    with pytest.raises(QueryServerNotFoundError):
        await DontStarveTogetherMasterClient("203.0.113.5", 11000).query()


async def test_all_regions_failing_reports_the_error(respx_mock: respx.MockRouter):
    broken = b"\x1f\x8bnot gzip"
    mock_lobby(
        respx_mock,
        {
            "us-east-1": broken,
            "eu-central-1": broken,
            "ap-southeast-1": 503,
            "ap-east-1": 503,
        },
    )
    with pytest.raises(QueryResponseInvalidError):
        await DontStarveTogetherMasterClient("203.0.113.5").query()


async def test_error_status_is_invalid(respx_mock: respx.MockRouter):
    mock_lobby(respx_mock, dict.fromkeys(DontStarveTogetherMasterClient.regions, 503))
    with pytest.raises(QueryResponseInvalidError, match="503"):
        await DontStarveTogetherMasterClient("203.0.113.5").query()
