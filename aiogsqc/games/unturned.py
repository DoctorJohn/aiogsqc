from dataclasses import replace
from typing import ClassVar

from aiogsqc._text import clean, strip_rich_text
from aiogsqc.protocols.valve import ValveClient, ValveRaw
from aiogsqc.result import QueryResult


class UnturnedClient(ValveClient):
    """Unturned.

    Current servers answer queries on the game port (``Port`` in ``Commands.dat``),
    not on the game port + 1 as older versions did. Rules are requested by default
    because Unturned reports the description (``Browser_Desc_Hint``) and the game
    version (``GameVersion``) there, the A2S version is a placeholder.
    """

    default_port = 27015
    default_rules = True

    description_rule: ClassVar[str] = "Browser_Desc_Hint"
    version_rule: ClassVar[str] = "GameVersion"

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        result = super()._build_result(raw, latency)
        if not raw.rules:
            return result
        hint = raw.rules.get(self.description_rule)
        return replace(
            result,
            description=clean(strip_rich_text(hint)) if hint else None,
            version=raw.rules.get(self.version_rule) or result.version,
        )
