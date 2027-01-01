import asyncio
from typing import cast

from aiogsqc import MinecraftJavaQueryClient, Player

STATUS = (
    b"splitnum\x00\x80\x00"
    b"hostname\x00A Minecraft Server\x00gametype\x00SMP\x00"
    b"game_id\x00MINECRAFT\x00version\x001.21\x00plugins\x00\x00map\x00world\x00"
    b"numplayers\x002\x00maxplayers\x0020\x00hostport\x0025565\x00"
    b"hostip\x00127.0.0.1\x00\x00"
    b"\x01player_\x00\x00Alice\x00Bob\x00\x00"
)


class FakeServer(asyncio.DatagramProtocol):
    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = cast(asyncio.DatagramTransport, transport)

    def datagram_received(self, data: bytes, addr: tuple[str | object, ...]) -> None:
        kind, session = data[2:3], data[3:7]
        body = b"9513307\x00" if kind == b"\x09" else STATUS
        self.transport.sendto(kind + session + body, addr)


async def main() -> None:
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        FakeServer, local_addr=("127.0.0.1", 0)
    )
    try:
        port = transport.get_extra_info("sockname")[1]
        result = await MinecraftJavaQueryClient("127.0.0.1", port).query()
    finally:
        transport.close()

    assert result.description == "A Minecraft Server"
    assert result.version == "1.21"
    assert result.player_count == 2
    assert result.max_players == 20
    assert result.players == (Player(name="Alice"), Player(name="Bob"))

    print(f"Smoke test passed: {result}")


if __name__ == "__main__":
    asyncio.run(main())
