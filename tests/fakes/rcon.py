"""Fake Source RCON server."""

import asyncio
import struct


async def _send(
    writer: asyncio.StreamWriter, request_id: int, kind: int, body: str
) -> None:
    payload = struct.pack("<ii", request_id, kind) + body.encode() + b"\x00\x00"
    writer.write(struct.pack("<i", len(payload)) + payload)
    await writer.drain()


async def _read(reader: asyncio.StreamReader) -> tuple[int, int, str]:
    (size,) = struct.unpack("<i", await reader.readexactly(4))
    data = await reader.readexactly(size)
    request_id, kind = struct.unpack("<ii", data[:8])
    return request_id, kind, data[8:-2].decode()


def build_rcon_handler(password: str, outputs: dict[str, str]):
    """Authenticate with ``password`` and answer commands from ``outputs``."""

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        request_id, kind, body = await _read(reader)
        assert kind == 3
        # Like many servers, send an empty response value before the auth result.
        await _send(writer, request_id, 0, "")
        await _send(writer, request_id if body == password else -1, 2, "")
        while True:
            request_id, kind, body = await _read(reader)
            assert kind == 2
            await _send(writer, request_id, 0, outputs[body])

    return handle
