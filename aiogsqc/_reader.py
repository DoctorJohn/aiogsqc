import struct
from typing import Literal

from aiogsqc.errors import QueryResponseInvalidError


class Reader:
    """Sequential reader for binary protocol data."""

    def __init__(
        self, data: bytes, byteorder: Literal["little", "big"] = "little"
    ) -> None:
        self.data = data
        self.offset = 0
        self._prefix = "<" if byteorder == "little" else ">"

    def count_remaining(self) -> int:
        return len(self.data) - self.offset

    def is_done(self) -> bool:
        return self.offset >= len(self.data)

    def read(self, size: int) -> bytes:
        if size < 0 or self.count_remaining() < size:
            raise QueryResponseInvalidError(
                f"Unexpected end of data: needed {size} bytes, {self.count_remaining()} left"
            )
        chunk = self.data[self.offset : self.offset + size]
        self.offset += size
        return chunk

    def skip(self, size: int) -> None:
        self.read(size)

    def read_rest(self) -> bytes:
        chunk = self.data[self.offset :]
        self.offset = len(self.data)
        return chunk

    def _unpack(self, fmt: str) -> int | float:
        size = struct.calcsize(fmt)
        return struct.unpack(self._prefix + fmt, self.read(size))[0]

    def read_u8(self) -> int:
        return self.read(1)[0]

    def read_i8(self) -> int:
        return int(self._unpack("b"))

    def read_u16(self) -> int:
        return int(self._unpack("H"))

    def read_i16(self) -> int:
        return int(self._unpack("h"))

    def read_u32(self) -> int:
        return int(self._unpack("I"))

    def read_i32(self) -> int:
        return int(self._unpack("i"))

    def read_u64(self) -> int:
        return int(self._unpack("Q"))

    def read_i64(self) -> int:
        return int(self._unpack("q"))

    def read_f32(self) -> float:
        return float(self._unpack("f"))

    def read_f64(self) -> float:
        return float(self._unpack("d"))

    def read_cstring(self, encoding: str = "utf-8") -> str:
        """Read a null terminated string."""
        end = self.data.find(b"\x00", self.offset)
        if end == -1:
            raise QueryResponseInvalidError("Unterminated string")
        raw = self.data[self.offset : end]
        self.offset = end + 1
        return raw.decode(encoding, errors="replace")

    def read_pascal_string(self, length_size: int = 1, encoding: str = "utf-8") -> str:
        """Read a string prefixed with its length in bytes."""
        length = self.read_u8() if length_size == 1 else self.read_u16()
        return self.read(length).decode(encoding, errors="replace")

    def read_varint(self) -> int:
        """Read a Minecraft style VarInt (LEB128, at most 5 bytes, two's complement)."""
        result = 0
        for position in range(5):
            byte = self.read_u8()
            result |= (byte & 0x7F) << (7 * position)
            if not byte & 0x80:
                return result - (1 << 32) if result & (1 << 31) else result
        raise QueryResponseInvalidError("VarInt is too long")


def encode_varint(value: int) -> bytes:
    value &= 0xFFFFFFFF
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)
