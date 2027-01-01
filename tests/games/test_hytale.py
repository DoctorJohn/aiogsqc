import asyncio
import base64
import datetime
import json
import ssl
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from aiogsqc import (
    HytaleClient,
    Player,
    QueryAuthenticationError,
    QueryConnectionError,
    QueryResponseInvalidError,
)
from tests.fakes.servers import run_tcp_server

URL = "https://127.0.0.1:5523/Nitrado/Query"

# Example response of the plugin's README, with the deprecated fields removed.
RESPONSE: dict[str, Any] = {
    "Basic": {
        "Name": "Hytale Server",
        "Version": "2026.01.10-ab2cd69ff",
        "MaxPlayers": 100,
        "CurrentPlayers": 1,
        "Address": "play.example.com:5520",
    },
    "Server": {
        "Name": "Hytale Server",
        "Version": "2026.01.10-ab2cd69ff",
        "Revision": "ab2cd69ff816cb831f8792a0782938dce22eeadc",
        "Patchline": "release",
        "ProtocolVersion": 1,
        "ProtocolCrc": 123456789,
        "MaxPlayers": 100,
        "Address": "play.example.com:5520",
    },
    "Universe": {"CurrentPlayers": 1, "DefaultWorld": "default"},
    "Players": [
        {
            "Name": "MyName",
            "UUID": "e5c4ef9a-6281-406e-8a71-21028279f547",
            "World": "default",
        }
    ],
    "Plugins": {
        "Nitrado:Query": {
            "Version": "1.0.0",
            "Loaded": True,
            "Enabled": True,
            "State": "ENABLED",
        }
    },
}


@pytest.fixture
def self_signed(tmp_path: Path) -> ssl.SSLContext:
    """Server side TLS context with a certificate no client trusts."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "0.0.0.0")])
    now = datetime.datetime.now(datetime.UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    path = tmp_path / "server.pem"
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + certificate.public_bytes(serialization.Encoding.PEM)
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(path)
    return context


async def serve_response(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    await reader.readuntil(b"\r\n\r\n")
    body = json.dumps(RESPONSE).encode()
    head = f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\n\r\n"
    writer.write(head.encode() + body)
    await writer.drain()


def test_default_port():
    assert HytaleClient("127.0.0.1").port == 5523


async def test_query(respx_mock: respx.MockRouter):
    route = respx_mock.get(URL).respond(json=RESPONSE)
    result = await HytaleClient("127.0.0.1").query()

    request = route.calls.last.request
    assert "Authorization" not in request.headers
    assert request.headers["Accept"] == (
        "application/x.hytale.nitrado.query+json;version=1"
    )
    assert result.name == "Hytale Server"
    assert result.description is None
    assert result.map == "default"
    assert result.version == "2026.01.10-ab2cd69ff"
    assert result.player_count == 1
    assert result.max_players == 100
    assert result.players == (Player(name="MyName"),)
    assert result.is_password_protected is None
    assert result.game_port == 5520
    assert result.raw.server is not None
    assert result.raw.server["Patchline"] == "release"
    assert result.raw.players is not None
    assert result.raw.players[0]["World"] == "default"
    assert result.raw.plugins is not None
    assert result.raw.plugins["Nitrado:Query"]["State"] == "ENABLED"


async def test_credentials(respx_mock: respx.MockRouter):
    route = respx_mock.get(URL).respond(json=RESPONSE)
    await HytaleClient(
        "127.0.0.1", username="serviceaccount.aiogsqc", password="hunter2"
    ).query()
    expected = base64.b64encode(b"serviceaccount.aiogsqc:hunter2").decode()
    assert route.calls.last.request.headers["Authorization"] == f"Basic {expected}"


def test_credentials_must_be_complete():
    with pytest.raises(ValueError, match="together"):
        HytaleClient("127.0.0.1", username="serviceaccount.aiogsqc")
    with pytest.raises(ValueError, match="together"):
        HytaleClient("127.0.0.1", password="hunter2")


async def test_basic_permission_only(respx_mock: respx.MockRouter):
    basic = {k: v for k, v in RESPONSE["Basic"].items() if k != "Address"}
    respx_mock.get(URL).respond(json={"Basic": basic})
    result = await HytaleClient("127.0.0.1").query()
    assert result.name == "Hytale Server"
    assert result.player_count == 1
    assert result.players is None
    assert result.map is None
    assert result.game_port is None
    assert result.raw.players is None


async def test_without_basic_permission(respx_mock: respx.MockRouter):
    sections = ("Server", "Universe")
    respx_mock.get(URL).respond(json={name: RESPONSE[name] for name in sections})
    result = await HytaleClient("127.0.0.1").query()
    assert result.name == "Hytale Server"
    assert result.version == "2026.01.10-ab2cd69ff"
    assert result.player_count == 1
    assert result.max_players == 100
    assert result.game_port == 5520


async def test_players_permission_only(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(json={"Players": RESPONSE["Players"]})
    result = await HytaleClient("127.0.0.1").query()
    assert result.player_count == 1
    assert result.players == (Player(name="MyName"),)
    assert result.name is None


async def test_player_count_not_permitted(respx_mock: respx.MockRouter):
    respx_mock.get(URL).respond(json={"Plugins": RESPONSE["Plugins"]})
    with pytest.raises(QueryAuthenticationError, match="read.basic"):
        await HytaleClient("127.0.0.1").query()


@pytest.mark.parametrize("max_players", [0, -1])
async def test_unlimited_players(respx_mock: respx.MockRouter, max_players: int):
    basic = RESPONSE["Basic"] | {"MaxPlayers": max_players}
    respx_mock.get(URL).respond(json={"Basic": basic})
    result = await HytaleClient("127.0.0.1").query()
    assert result.max_players is None


@pytest.mark.parametrize(
    ("address", "game_port"),
    [("[::1]:5520", 5520), ("play.example.com:99999", None)],
)
async def test_address(respx_mock: respx.MockRouter, address: str, game_port: int):
    basic = RESPONSE["Basic"] | {"Address": address}
    respx_mock.get(URL).respond(json={"Basic": basic})
    result = await HytaleClient("127.0.0.1").query()
    assert result.game_port == game_port


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(302, headers={"Location": "/login?redirect_url=/Nitrado/Query"}),
        httpx.Response(401),
        httpx.Response(403),
    ],
    ids=["login redirect", "wrong credentials", "missing permission"],
)
async def test_rejected(respx_mock: respx.MockRouter, response: httpx.Response):
    respx_mock.get(URL).mock(return_value=response)
    with pytest.raises(QueryAuthenticationError):
        await HytaleClient("127.0.0.1").query()


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"Basic": []}),
        httpx.Response(200, json={"Players": {}}),
        httpx.Response(404),
    ],
    ids=["no json", "no object", "invalid section", "invalid players", "no plugin"],
)
async def test_invalid_response(respx_mock: respx.MockRouter, response: httpx.Response):
    respx_mock.get(URL).mock(return_value=response)
    with pytest.raises(QueryResponseInvalidError):
        await HytaleClient("127.0.0.1").query()


async def test_without_tls():
    async with run_tcp_server(serve_response) as port:
        result = await HytaleClient("127.0.0.1", port, tls=False).query()
    assert result.name == "Hytale Server"


async def test_self_signed_certificate(self_signed: ssl.SSLContext):
    async with run_tcp_server(serve_response, tls=self_signed) as port:
        with pytest.raises(QueryConnectionError, match="CERTIFICATE_VERIFY_FAILED"):
            await HytaleClient("127.0.0.1", port).query()
        result = await HytaleClient("127.0.0.1", port, verify_tls=False).query()
    assert result.name == "Hytale Server"
