import asyncio

import pytest

from aiogsqc import Player, QueryAuthenticationError, SevenDaysToDieClient
from tests.fakes.servers import run_tcp_server, run_udp_server
from tests.fakes.valve import build_full_a2s_handler


def test_default_ports():
    client = SevenDaysToDieClient("127.0.0.1")
    assert client.port == 26900
    assert client.telnet_port == 8081


async def test_without_telnet():
    handler = build_full_a2s_handler(
        players=[("", 0, 5.0)], rules={"ServerDescription": "A 7DTD server"}
    )
    async with run_udp_server(handler) as (port, _):
        result = await SevenDaysToDieClient("127.0.0.1", port).query()
    assert result.description == "A 7DTD server"
    assert result.players is None
    assert result.raw.telnet_players is None


def build_telnet_handler(password: str):
    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        writer.write(b"Please enter password:\r\n")
        await writer.drain()
        if (await reader.readline()).strip().decode() != password:
            writer.write(b"Password incorrect, please enter password:\r\n")
            await writer.drain()
            return
        writer.write(
            b"Logon successful.\r\n\r\n*** Connected with 7DTD server.\r\n"
            b"Press 'help' to get a list of all commands. Press 'exit' to end session.\r\n"
        )
        await writer.drain()
        assert (await reader.readline()).strip() == b"listplayers"
        writer.write(
            b"2026-11-08T01:00:00 12.345 INF Executing command 'listplayers' by Telnet\r\n"
            b"0. id=171, Alice, pos=(1.0, 2.0, 3.0), rot=(0.0, 0.0, 0.0), remote=True, "
            b"health=100, deaths=0, zombies=3, players=0, score=3, level=1, "
            b"pltfmid=Steam_76561198000000000, ip=127.0.0.1, ping=10\r\n"
            b"1. id=172, Bob The Builder, pos=(1.0, 2.0, 3.0), rot=(0.0, 0.0, 0.0), "
            b"remote=True, health=100, deaths=0, zombies=0, players=0, score=0\r\n"
            b"Total of 2 in the game\r\n"
        )
        await writer.drain()
        await reader.readline()

    return handle


async def test_telnet_players():
    async with (
        run_udp_server(build_full_a2s_handler(players=[])) as (port, _),
        run_tcp_server(build_telnet_handler("secret")) as telnet_port,
    ):
        client = SevenDaysToDieClient(
            "127.0.0.1", port, telnet_port=telnet_port, telnet_password="secret"
        )
        result = await client.query()
    assert result.players == (Player(name="Alice"), Player(name="Bob The Builder"))
    assert result.raw.telnet_players == ("Alice", "Bob The Builder")


async def test_telnet_wrong_password():
    async with (
        run_udp_server(build_full_a2s_handler(players=[])) as (port, _),
        run_tcp_server(build_telnet_handler("secret")) as telnet_port,
    ):
        client = SevenDaysToDieClient(
            "127.0.0.1", port, telnet_port=telnet_port, telnet_password="wrong"
        )
        with pytest.raises(QueryAuthenticationError):
            await client.query()
