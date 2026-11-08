import pytest

from aiogsqc import Player, QueryResponseInvalidError, QueryTimeoutError, ValveClient
from tests.fakes.servers import run_udp_server
from tests.fakes.valve import (
    CHALLENGE,
    build_a2s_handler,
    encode_info,
    encode_players,
    encode_rules,
    encode_single_packet,
    encode_split_packets,
)


def test_default_port():
    assert ValveClient("127.0.0.1").port == 27015
    assert ValveClient("127.0.0.1", 1234).port == 1234


async def test_info_and_players():
    handler = build_a2s_handler(
        encode_info(),
        encode_players([("Alice", 10, 61.5), ("", 0, 1.0), ("Bob", 3, 12.0)]),
    )
    async with run_udp_server(handler) as (port, _):
        result = await ValveClient("127.0.0.1", port).query()

    assert result.name == "Test Server"
    assert result.map == "de_dust2"
    assert result.version == "1.0.0.0"
    assert result.player_count == 2
    assert result.max_players == 16
    assert result.is_password_protected is False
    assert result.game_port == 2456
    assert result.players == (Player(name="Alice"), Player(name="Bob"))
    assert result.latency is not None and result.latency >= 0

    info = result.raw.info
    assert info.app_id == 892970  # Taken from the 64 bit game ID.
    assert info.steam_id == 90000000000000001
    assert info.keywords == "g=1.0.21,n=41,m="
    assert info.server_type == "d" and info.environment == "l" and info.vac
    assert result.raw.players is not None
    assert [p.name for p in result.raw.players] == ["Alice", "", "Bob"]
    assert result.raw.players[0].score == 10
    assert result.raw.players[0].duration == pytest.approx(61.5)
    assert result.raw.rules is None


async def test_info_challenge():
    async with run_udp_server(
        build_a2s_handler(encode_info(), challenge_info=True)
    ) as (
        port,
        requests,
    ):
        result = await ValveClient("127.0.0.1", port, players=False).query()
    assert result.name == "Test Server"
    assert requests[-1] == b"\xff\xff\xff\xffTSource Engine Query\x00" + CHALLENGE


async def test_info_without_extra_data_flag():
    async with run_udp_server(build_a2s_handler(encode_info(edf=False))) as (port, _):
        result = await ValveClient("127.0.0.1", port, players=False).query()
    assert result.game_port is None
    assert result.raw.info.keywords is None
    assert result.raw.info.app_id == 4000


@pytest.mark.parametrize("compress", [False, True])
async def test_split_rules(compress: bool):
    rules = {f"key{i}": f"value{i}" * 3 for i in range(10)}
    handler = build_a2s_handler(
        encode_info(),
        rules=encode_split_packets(encode_rules(rules), compress=compress),
    )
    async with run_udp_server(handler) as (port, _):
        result = await ValveClient("127.0.0.1", port, players=False, rules=True).query()
    assert result.raw.rules == rules


async def test_split_packets_out_of_order():
    packets = encode_split_packets(
        encode_players([("Alice", 1, 1.0), ("Bob", 2, 2.0)]), size=8
    )
    handler = build_a2s_handler(encode_info(), players=None)

    def handle_reversed(request: bytes):
        if request[4] == 0x55 and request[5:9] == CHALLENGE:
            return list(reversed(packets))
        return handler(request)

    async with run_udp_server(handle_reversed) as (port, _):
        result = await ValveClient("127.0.0.1", port).query()
    assert result.players == (Player(name="Alice"), Player(name="Bob"))


async def test_corrupt_compressed_packet():
    packets = encode_split_packets(encode_rules({"a": "b"}), compress=True)
    packets[-1] = packets[-1][:-1] + bytes([packets[-1][-1] ^ 0xFF])
    handler = build_a2s_handler(encode_info(), rules=packets)
    async with run_udp_server(handler) as (port, _):
        with pytest.raises(QueryResponseInvalidError):
            await ValveClient("127.0.0.1", port, players=False, rules=True).query()


async def test_unanswered_players_and_rules_are_none():
    async with run_udp_server(build_a2s_handler(encode_info())) as (port, _):
        result = await ValveClient("127.0.0.1", port, rules=True, timeout=0.2).query()
    assert result.players is None
    assert result.raw.players is None
    assert result.raw.rules is None


async def test_unanswered_info_times_out():
    async with run_udp_server(lambda request: []) as (port, _):
        with pytest.raises(QueryTimeoutError):
            await ValveClient("127.0.0.1", port, timeout=0.2).query()


async def test_truncated_info_is_invalid():
    async with run_udp_server(
        lambda request: [encode_single_packet(b"\x49\x11Name\x00")]
    ) as (port, _):
        with pytest.raises(QueryResponseInvalidError):
            await ValveClient("127.0.0.1", port).query()
