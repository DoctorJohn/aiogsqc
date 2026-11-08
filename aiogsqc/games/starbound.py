from dataclasses import replace
from typing import ClassVar

from aiogsqc.protocols.valve import ValveClient, ValveRaw
from aiogsqc.result import QueryResult


class StarboundClient(ValveClient):
    """Starbound.

    Requires ``"runQueryServer": true`` in ``storage/starbound_server.config``, which
    defaults to ``false``. The query port is ``queryServerPort``, the game port by
    default. Starbound reports the placeholder map ``Unknown``, which is dropped.
    """

    default_port = 21025

    placeholder_map: ClassVar[str] = "Unknown"

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        result = super()._build_result(raw, latency)
        if raw.info.map == self.placeholder_map:
            result = replace(result, map=None)
        return result
