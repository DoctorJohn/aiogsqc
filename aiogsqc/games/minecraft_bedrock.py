"""Minecraft: Bedrock Edition.

Servers use one of two transports, set by ``transport`` in ``server.properties``:

- RakNet, answering unconnected pings on the game port:
  https://minecraft.wiki/w/RakNet#Unconnected_Pong
- NetherNet, the default of recent Bedrock Dedicated Server versions, answering
  LAN discovery requests on UDP port 7551.

NetherNet is not publicly documented. This follows the reverse engineered
implementation of https://github.com/df-mc/go-nethernet (``discovery`` package).
Every discovery packet is ``HMAC-SHA256(payload) || AES-256-ECB(PKCS7(payload))``,
keyed with ``SHA-256(uint64_le(0xdeadbeef))``. The payload is a little endian ``u16``
length, a ``u16`` packet ID, a ``u64`` sender ID, 8 bytes of padding and the packet
body.
"""

import asyncio
import hashlib
import hmac
import os
import struct
import time
from collections.abc import Coroutine
from dataclasses import dataclass
from typing import ClassVar, Literal

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from aiogsqc._reader import Reader
from aiogsqc._text import clean, strip_section_codes
from aiogsqc.client import DEFAULT_TIMEOUT, Client
from aiogsqc.errors import QueryError, QueryResponseInvalidError
from aiogsqc.result import QueryResult
from aiogsqc.transports.udp import UdpSocket

Transport = Literal["auto", "raknet", "nethernet"]


@dataclass(frozen=True, slots=True, kw_only=True)
class MinecraftBedrockRakNetRaw:
    """Unconnected pong of a server using the RakNet transport."""

    edition: str
    """``MCPE`` for Bedrock Edition, ``MCEE`` for Education Edition."""
    motd: str
    """First MOTD line, the ``server-name`` of Bedrock Dedicated Server."""
    protocol: int | None
    version: str
    players: int
    max_players: int
    server_guid: int
    level_name: str | None
    """Second MOTD line, the ``level-name`` of Bedrock Dedicated Server."""
    game_mode: str | None
    game_mode_id: int | None
    port_v4: int | None
    port_v6: int | None
    extra: tuple[str, ...]
    """Any additional fields newer versions append."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MinecraftBedrockNetherNetRaw:
    """LAN discovery server data of a server using the NetherNet transport."""

    network_id: int
    """The server's NetherNet network ID (the sender ID of the response)."""
    server_name: str
    protocol: int
    version: str
    level_name: str
    game_type: int
    """``0`` survival, ``1`` creative, ``2`` adventure."""
    players: int
    max_players: int
    editor_world: bool
    hardcore: bool
    accepts_online_auth: bool
    accepts_self_signed_auth: bool
    nonce: str
    connection_type: int


MinecraftBedrockRaw = MinecraftBedrockRakNetRaw | MinecraftBedrockNetherNetRaw


class MinecraftBedrockClient(Client[MinecraftBedrockRaw]):
    """Minecraft: Bedrock Edition. The protocols do not reveal player names.

    :param port: Game port, used for the RakNet transport.
    :param transport: ``auto`` queries both transports at once and uses whichever
        answers, ``raknet`` and ``nethernet`` query only that transport.
    :param discovery_port: NetherNet LAN discovery port, always 7551 for Bedrock
        Dedicated Server.
    """

    default_port = 19132
    default_discovery_port = 7551

    unconnected_ping: ClassVar[int] = 0x01
    unconnected_pong: ClassVar[int] = 0x1C
    magic: ClassVar[bytes] = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")
    server_data_version: ClassVar[int] = 7

    nethernet_request: ClassVar[int] = 0
    nethernet_response: ClassVar[int] = 1
    nethernet_key: ClassVar[bytes] = hashlib.sha256(
        struct.pack("<Q", 0xDEADBEEF)
    ).digest()
    nethernet_header: ClassVar[struct.Struct] = struct.Struct("<HHQ8x")
    """Length, packet ID, sender ID and padding."""
    nethernet_mac_size: ClassVar[int] = 32

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        transport: Transport = "auto",
        discovery_port: int | None = None,
    ) -> None:
        super().__init__(host, port, timeout=timeout)
        self.transport = transport
        self.discovery_port = (
            self.default_discovery_port if discovery_port is None else discovery_port
        )

    async def _query(self) -> QueryResult[MinecraftBedrockRaw]:
        if self.transport == "raknet":
            return await self._query_raknet()
        if self.transport == "nethernet":
            return await self._query_nethernet()
        return await self._await_first_success(
            self._query_raknet(), self._query_nethernet()
        )

    async def _query_raknet(self) -> QueryResult[MinecraftBedrockRaw]:
        timestamp = struct.pack(">q", int(time.monotonic() * 1000))
        client_guid = os.urandom(8)
        request = bytes([self.unconnected_ping]) + timestamp + self.magic + client_guid

        async with await UdpSocket.connect(self.host, self.port) as socket:
            async with asyncio.timeout(self.timeout):
                started = time.perf_counter()
                socket.send(request)
                while (
                    raw := self.parse_pong(await socket.receive(), timestamp)
                ) is None:
                    pass
                latency = time.perf_counter() - started

        return QueryResult(
            name=clean(strip_section_codes(raw.motd)),
            description=None,
            map=clean(strip_section_codes(raw.level_name or "")),
            version=raw.version or None,
            player_count=raw.players,
            max_players=raw.max_players,
            players=None,
            is_password_protected=None,
            game_port=raw.port_v4,
            latency=latency,
            raw=raw,
        )

    async def _query_nethernet(self) -> QueryResult[MinecraftBedrockRaw]:
        sender_id = int.from_bytes(os.urandom(8), "little")
        request = self.encode_nethernet_packet(self.nethernet_request, sender_id)

        async with await UdpSocket.connect(self.host, self.discovery_port) as socket:
            async with asyncio.timeout(self.timeout):
                started = time.perf_counter()
                socket.send(request)
                while True:
                    try:
                        packet_id, network_id, body = self.decode_nethernet_packet(
                            await socket.receive()
                        )
                    except QueryResponseInvalidError:
                        continue  # Not a NetherNet packet, ignore it.
                    if packet_id == self.nethernet_response:
                        break
                latency = time.perf_counter() - started

        raw = self.parse_server_data(
            self.decode_nethernet_response_body(body), network_id
        )
        return QueryResult(
            name=clean(strip_section_codes(raw.server_name)),
            description=None,
            map=clean(strip_section_codes(raw.level_name)),
            version=raw.version or None,
            player_count=raw.players,
            max_players=raw.max_players,
            players=None,
            is_password_protected=None,
            game_port=None,
            latency=latency,
            raw=raw,
        )

    @classmethod
    def parse_pong(
        cls, data: bytes, timestamp: bytes
    ) -> MinecraftBedrockRakNetRaw | None:
        """Parse an unconnected pong, returning ``None`` if it is not ours."""
        r = Reader(data, byteorder="big")
        if r.read_u8() != cls.unconnected_pong or r.read(8) != timestamp:
            return None
        server_guid = r.read_u64()
        if r.read(16) != cls.magic:
            raise QueryResponseInvalidError("Invalid RakNet magic")
        status = r.read_pascal_string(length_size=2)

        fields = status.split(";")
        if len(fields) < 6:
            raise QueryResponseInvalidError(f"Status has too few fields: {status!r}")
        return MinecraftBedrockRakNetRaw(
            edition=fields[0],
            motd=fields[1],
            protocol=cls._parse_int_field(fields, 2),
            version=fields[3],
            players=cls._parse_int_field(fields, 4) or 0,
            max_players=cls._parse_int_field(fields, 5) or 0,
            server_guid=server_guid,
            level_name=cls._parse_str_field(fields, 7),
            game_mode=cls._parse_str_field(fields, 8),
            game_mode_id=cls._parse_int_field(fields, 9),
            port_v4=cls._parse_int_field(fields, 10),
            port_v6=cls._parse_int_field(fields, 11),
            extra=tuple(field for field in fields[12:] if field),
        )

    @classmethod
    def parse_server_data(
        cls, data: bytes, network_id: int
    ) -> MinecraftBedrockNetherNetRaw:
        """Parse the application data of a NetherNet discovery response."""
        r = Reader(data)
        if (version := r.read_u8()) != cls.server_data_version:
            raise QueryResponseInvalidError(
                f"Unsupported NetherNet server data version {version}"
            )
        return MinecraftBedrockNetherNetRaw(
            network_id=network_id,
            server_name=cls._read_string(r),
            protocol=cls._read_zigzag_varint(r),
            version=cls._read_string(r),
            level_name=cls._read_string(r),
            players=cls._read_zigzag_varint(r),
            max_players=cls._read_zigzag_varint(r),
            game_type=cls._read_zigzag_varint(r),
            editor_world=bool(r.read_u8()),
            hardcore=bool(r.read_u8()),
            accepts_online_auth=bool(r.read_u8()),
            accepts_self_signed_auth=bool(r.read_u8()),
            nonce=cls._read_string(r),
            connection_type=cls._read_zigzag_varint(r),
        )

    @classmethod
    def encode_nethernet_packet(
        cls, packet_id: int, sender_id: int, body: bytes = b""
    ) -> bytes:
        """Encode and encrypt a NetherNet discovery packet."""
        header = cls.nethernet_header
        payload = header.pack(header.size + len(body), packet_id, sender_id) + body
        mac = hmac.new(cls.nethernet_key, payload, hashlib.sha256).digest()
        return mac + cls._encrypt_nethernet(payload)

    @classmethod
    def decode_nethernet_packet(cls, data: bytes) -> tuple[int, int, bytes]:
        """Decode a NetherNet discovery packet into its packet ID, sender ID and body."""
        if len(data) < cls.nethernet_mac_size:
            raise QueryResponseInvalidError("NetherNet packet is too short")
        payload = cls._decrypt_nethernet(data[cls.nethernet_mac_size :])
        expected = hmac.new(cls.nethernet_key, payload, hashlib.sha256).digest()
        if not hmac.compare_digest(data[: cls.nethernet_mac_size], expected):
            raise QueryResponseInvalidError("NetherNet packet checksum mismatch")
        header = cls.nethernet_header
        if len(payload) < header.size:
            raise QueryResponseInvalidError("NetherNet packet header is truncated")
        length, packet_id, sender_id = header.unpack_from(payload)
        if len(payload) < length:
            raise QueryResponseInvalidError("NetherNet packet is shorter than declared")
        return packet_id, sender_id, payload[header.size :]

    @staticmethod
    def decode_nethernet_response_body(body: bytes) -> bytes:
        """Return the application data of a NetherNet discovery response body."""
        if len(body) < 4:
            raise QueryResponseInvalidError("NetherNet response is truncated")
        (length,) = struct.unpack_from("<I", body)
        encoded = body[4 : 4 + length]
        try:
            return bytes.fromhex(encoded.decode("ascii"))
        except (UnicodeDecodeError, ValueError) as error:
            raise QueryResponseInvalidError(
                "NetherNet application data is not hex"
            ) from error

    @classmethod
    def _encrypt_nethernet(cls, data: bytes) -> bytes:
        padder = padding.PKCS7(algorithms.AES.block_size).padder()
        padded = padder.update(data) + padder.finalize()
        encryptor = Cipher(algorithms.AES(cls.nethernet_key), modes.ECB()).encryptor()
        return encryptor.update(padded) + encryptor.finalize()

    @classmethod
    def _decrypt_nethernet(cls, data: bytes) -> bytes:
        if not data or len(data) % 16:
            raise QueryResponseInvalidError("Invalid NetherNet ciphertext length")
        decryptor = Cipher(algorithms.AES(cls.nethernet_key), modes.ECB()).decryptor()
        padded = decryptor.update(data) + decryptor.finalize()
        unpadder = padding.PKCS7(algorithms.AES.block_size).unpadder()
        try:
            return unpadder.update(padded) + unpadder.finalize()
        except ValueError as error:
            raise QueryResponseInvalidError("Invalid NetherNet padding") from error

    @staticmethod
    def _parse_int_field(fields: list[str], index: int) -> int | None:
        try:
            return int(fields[index])
        except (IndexError, ValueError):
            return None

    @staticmethod
    def _parse_str_field(fields: list[str], index: int) -> str | None:
        return fields[index] if index < len(fields) and fields[index] else None

    @staticmethod
    def _read_varuint(r: Reader) -> int:
        result = 0
        for shift in range(0, 35, 7):
            byte = r.read_u8()
            result |= (byte & 0x7F) << shift
            if not byte & 0x80:
                return result
        raise QueryResponseInvalidError("VarUInt32 is too long")

    @classmethod
    def _read_zigzag_varint(cls, r: Reader) -> int:
        value = cls._read_varuint(r)
        return (value >> 1) ^ -(value & 1)

    @classmethod
    def _read_string(cls, r: Reader) -> str:
        return r.read(cls._read_varuint(r)).decode("utf-8", errors="replace")

    @staticmethod
    async def _await_first_success(
        *queries: Coroutine[None, None, QueryResult[MinecraftBedrockRaw]],
    ) -> QueryResult[MinecraftBedrockRaw]:
        """Return the first query to succeed, raising the first error if all fail."""
        tasks = [asyncio.ensure_future(query) for query in queries]
        errors: list[BaseException] = []
        try:
            for next_done in asyncio.as_completed(tasks):
                try:
                    return await next_done
                except (QueryError, TimeoutError, OSError) as error:
                    errors.append(error)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        # Prefer a non timeout error, it tells more about what went wrong.
        raise next((e for e in errors if not isinstance(e, TimeoutError)), errors[0])
