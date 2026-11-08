import re
from dataclasses import replace
from typing import ClassVar

from aiogsqc._text import clean
from aiogsqc.protocols.valve import ValveClient, ValveRaw
from aiogsqc.result import QueryResult


class VRisingClient(ValveClient):
    """V Rising.

    Queries the ``QueryPort`` of ``ServerHostSettings.json``. The server only
    answers queries with ``"ListOnSteam": true``, which defaults to ``false``.
    Rules are requested by default because V Rising splits the server description
    across the ``desc0``, ``desc1``, ... rules.
    """

    default_port = 9877
    default_rules = True

    description_rule: ClassVar[re.Pattern[str]] = re.compile(r"^desc(\d+)$")

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        result = super()._build_result(raw, latency)
        if not raw.rules:
            return result
        parts = sorted(
            (int(match[1]), value)
            for key, value in raw.rules.items()
            if (match := self.description_rule.match(key))
        )
        description = clean("".join(value for _, value in parts))
        return replace(result, description=description)
