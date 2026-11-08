import pytest

from aiogsqc import GameSpy4Client, Player, QueryTimeoutError
from tests.fakes.servers import run_udp_server

STAT_BODY = (
    b"splitnum\x00\x80\x00"
    b"hostname\x00A Server\x00gametype\x00SMP\x00map\x00world\x00"
    b"numplayers\x002\x00maxplayers\x0020\x00hostport\x0025565\x00"
    b"password\x001\x00\x00"
    b"\x01player_\x00\x00Alice\x00Bob\x00\x00"
    b"\x01team_\x00\x00red\x00blue\x00\x00"
)


def build_gamespy4_handler(body: bytes = STAT_BODY, *, token: int = 9513307):
    def handle(request: bytes):
        assert request[:2] == b"\xfe\xfd"
        kind, session = request[2], request[3:7]
        if kind == 0x09:
            return [b"\x09" + session + str(token).encode() + b"\x00"]
        assert int.from_bytes(request[7:11], signed=True) == token
        assert request[11:] == b"\x00\x00\x00\x00"
        return [b"\x00\x00\x00\x00\x00stale", b"\x00" + session + body]

    return handle


async def test_full_stat():
    async with run_udp_server(build_gamespy4_handler()) as (port, _):
        result = await GameSpy4Client("127.0.0.1", port).query()
    assert result.name == "A Server"
    assert result.map == "world"
    assert result.player_count == 2
    assert result.max_players == 20
    assert result.players == (Player(name="Alice"), Player(name="Bob"))
    assert result.is_password_protected is True
    assert result.game_port == 25565
    assert result.raw.fields == {"player": ("Alice", "Bob"), "team": ("red", "blue")}


async def test_negative_challenge_token():
    async with run_udp_server(build_gamespy4_handler(token=-12345)) as (port, _):
        result = await GameSpy4Client("127.0.0.1", port).query()
    assert result.player_count == 2


async def test_unanswered_handshake_times_out():
    async with run_udp_server(lambda request: []) as (port, _):
        with pytest.raises(QueryTimeoutError):
            await GameSpy4Client("127.0.0.1", port, timeout=0.2).query()


def test_missing_player_section():
    raw = GameSpy4Client.parse_full_stat(b"splitnum\x00\x80\x00hostname\x00X\x00\x00")
    assert raw.info == {"hostname": "X"}
    assert raw.fields == {}
