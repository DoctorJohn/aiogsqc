"""Fake Source engine server for A2S tests."""

import bz2
import struct
import zlib

CHALLENGE = b"\x0a\x0b\x0c\x0d"


def encode_single_packet(payload: bytes) -> bytes:
    return b"\xff\xff\xff\xff" + payload


def encode_split_packets(
    payload: bytes, *, size: int = 20, packet_id: int = 7, compress: bool = False
) -> list[bytes]:
    """Split a response into Source engine split packets."""
    data = encode_single_packet(payload)
    if compress:
        packet_id |= 0x80000000
        data = struct.pack("<II", len(data), zlib.crc32(data)) + bz2.compress(data)
    chunks = [data[i : i + size] for i in range(0, len(data), size)]
    return [
        struct.pack("<iIBBH", -2, packet_id, len(chunks), number, 1248) + chunk
        for number, chunk in enumerate(chunks)
    ]


def encode_info(
    *,
    name: str = "Test Server",
    map_: str = "de_dust2",
    players: int = 2,
    max_players: int = 16,
    bots: int = 0,
    password: bool = False,
    version: str = "1.0.0.0",
    edf: bool = True,
    keywords: str = "g=1.0.21,n=41,m=",
    port: int = 2456,
) -> bytes:
    data = (
        b"\x49\x11"
        + name.encode()
        + b"\x00"
        + map_.encode()
        + b"\x00"
        + b"folder\x00Game\x00"
        + struct.pack("<H", 4000)
        + bytes([players, max_players, bots])
        + b"dl"
        + bytes([password, 1])
        + version.encode()
        + b"\x00"
    )
    if edf:
        data += (
            bytes([0x80 | 0x10 | 0x20 | 0x01])
            + struct.pack("<H", port)
            + struct.pack("<Q", 90000000000000001)
            + keywords.encode()
            + b"\x00"
            + struct.pack("<Q", 892970)
        )
    return data


def encode_players(players: list[tuple[str, int, float]]) -> bytes:
    data = b"\x44" + bytes([len(players)])
    for index, (name, score, duration) in enumerate(players):
        data += (
            bytes([index])
            + name.encode()
            + b"\x00"
            + struct.pack("<if", score, duration)
        )
    return data


def encode_rules(rules: dict[str, str]) -> bytes:
    data = b"\x45" + struct.pack("<H", len(rules))
    for key, value in rules.items():
        data += key.encode() + b"\x00" + value.encode() + b"\x00"
    return data


def build_a2s_handler(
    info: bytes,
    players: bytes | None = None,
    rules: list[bytes] | bytes | None = None,
    *,
    challenge_info: bool = False,
):
    """Build a handler behaving like a Source server that requires challenges."""

    def handle(request: bytes):
        kind = request[4]
        if kind == 0x54:
            if challenge_info and not request.endswith(CHALLENGE):
                return [encode_single_packet(b"\x41" + CHALLENGE)]
            return [encode_single_packet(info)]
        if request[5:9] != CHALLENGE:
            return [encode_single_packet(b"\x41" + CHALLENGE)]
        if kind == 0x55 and players is not None:
            return [encode_single_packet(players)]
        if kind == 0x56 and rules is not None:
            return rules if isinstance(rules, list) else [encode_single_packet(rules)]
        return []

    return handle


def build_full_a2s_handler(
    *,
    info: bytes | None = None,
    players: list[tuple[str, int, float]] | None = None,
    rules: dict[str, str] | None = None,
):
    """A server answering info, players and rules, with sensible defaults."""
    return build_a2s_handler(
        info if info is not None else encode_info(),
        encode_players(players if players is not None else [("Alice", 1, 2.0)]),
        encode_rules(rules or {}),
    )
