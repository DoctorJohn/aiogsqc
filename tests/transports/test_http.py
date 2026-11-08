import httpx
import pytest
import respx

from aiogsqc import (
    QueryConnectionError,
    QueryResponseInvalidError,
    QueryTimeoutError,
)
from aiogsqc.transports.http import build_url, fetch, parse_json

URL = "http://127.0.0.1:8080/data"


def test_build_url():
    assert build_url("127.0.0.1", 8080, "/data") == URL
    assert build_url("::1", 443, "/x", tls=True) == "https://[::1]:443/x"


async def test_get(respx_mock: respx.MockRouter):
    route = respx_mock.get(URL).respond(json={"a": [1, 2, 3]})
    response = await fetch(URL, timeout=1, headers={"X-Test": "1"}, auth=("u", "p"))
    assert parse_json(response.content) == {"a": [1, 2, 3]}
    request = route.calls.last.request
    assert request.headers["X-Test"] == "1"
    assert request.headers["User-Agent"] == "aiogsqc"
    assert request.headers["Authorization"].startswith("Basic ")


@pytest.mark.parametrize("status", [401, 404, 500])
async def test_error_status_is_left_to_the_caller(
    respx_mock: respx.MockRouter, status: int
):
    respx_mock.get(URL).respond(status)
    with pytest.raises(httpx.HTTPStatusError) as info:
        await fetch(URL, timeout=1)
    assert info.value.response.status_code == status


@pytest.mark.parametrize(
    ("exception", "error"),
    [
        (httpx.ConnectTimeout("timeout"), QueryTimeoutError),
        (httpx.ReadTimeout("timeout"), QueryTimeoutError),
        (httpx.ConnectError("refused"), QueryConnectionError),
        (httpx.RemoteProtocolError("garbage"), QueryResponseInvalidError),
    ],
)
async def test_transport_errors(
    respx_mock: respx.MockRouter, exception: Exception, error: type[Exception]
):
    respx_mock.get(URL).mock(side_effect=exception)
    with pytest.raises(error):
        await fetch(URL, timeout=1)


def test_parse_json_rejects_invalid_json():
    with pytest.raises(QueryResponseInvalidError):
        parse_json(b"<html>")
