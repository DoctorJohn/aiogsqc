from aiogsqc import MinecraftJavaQueryClient, Player
from tests.fakes.servers import run_udp_server


def test_default_port():
    assert MinecraftJavaQueryClient("127.0.0.1").port == 25565


def build_gamespy4_handler(token: int = 9513307):
    def handle(request: bytes):
        assert request[:2] == b"\xfe\xfd"
        kind, session = request[2], request[3:7]
        if kind == 0x09:
            return [b"\x09" + session + str(token).encode() + b"\x00"]
        assert int.from_bytes(request[7:11], signed=True) == token
        assert request[11:] == b"\x00\x00\x00\x00"
        body = (
            b"splitnum\x00\x80\x00"
            b"hostname\x00\xc2\xa7aA Minecraft Server\x00gametype\x00SMP\x00"
            b"game_id\x00MINECRAFT\x00version\x001.21\x00plugins\x00\x00map\x00world\x00"
            b"numplayers\x002\x00maxplayers\x0020\x00hostport\x0025565\x00"
            b"hostip\x00127.0.0.1\x00\x00"
            b"\x01player_\x00\x00Alice\x00Bob\x00\x00"
        )
        return [b"\x00" + session + body]

    return handle


async def test_query():
    async with run_udp_server(build_gamespy4_handler()) as (port, _):
        result = await MinecraftJavaQueryClient("127.0.0.1", port).query()
    assert result.description == "A Minecraft Server"
    assert result.map == "world"
    assert result.version == "1.21"
    assert result.player_count == 2
    assert result.max_players == 20
    assert result.game_port == 25565
    assert result.players == (Player(name="Alice"), Player(name="Bob"))
    assert result.raw.info["gametype"] == "SMP"
    assert result.raw.fields == {"player": ("Alice", "Bob")}
