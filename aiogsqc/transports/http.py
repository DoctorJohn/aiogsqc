"""HTTP helpers on top of httpx, mapping its errors to aiogsqc errors."""

import json
from collections.abc import Mapping
from typing import Any

import httpx

from aiogsqc.errors import (
    QueryConnectionError,
    QueryResponseInvalidError,
    QueryTimeoutError,
)

_USER_AGENT = "aiogsqc"


def build_url(host: str, port: int, path: str, *, tls: bool = False) -> str:
    name = f"[{host}]" if ":" in host else host
    return f"{'https' if tls else 'http'}://{name}:{port}{path}"


async def fetch(
    url: str,
    *,
    timeout: float,
    headers: Mapping[str, str] | None = None,
    auth: tuple[str, str] | None = None,
    verify: bool = True,
) -> httpx.Response:
    """Send a GET request, raising aiogsqc errors if the request fails.

    :param verify: Verify the TLS certificate of the server.
    :raises httpx.HTTPStatusError: The server answered with a non 2xx status. What a
        status means depends on the game, so callers convert it to an aiogsqc error.
    """
    try:
        async with httpx.AsyncClient(
            timeout=timeout, headers={"User-Agent": _USER_AGENT}, verify=verify
        ) as client:
            response = await client.get(url, headers=headers, auth=auth)
    except httpx.TimeoutException as error:
        raise QueryTimeoutError(f"{url} did not respond in time") from error
    except httpx.ProtocolError as error:
        raise QueryResponseInvalidError(
            f"{url} sent an invalid response: {error}"
        ) from error
    except httpx.TransportError as error:
        raise QueryConnectionError(f"{url} could not be reached: {error}") from error

    response.raise_for_status()
    return response


def parse_json(content: bytes | str) -> Any:
    try:
        return json.loads(content)
    except ValueError as error:
        raise QueryResponseInvalidError(
            f"Response is not valid JSON: {error}"
        ) from error
