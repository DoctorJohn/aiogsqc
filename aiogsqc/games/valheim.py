from dataclasses import replace
from typing import ClassVar

from aiogsqc.protocols.valve import ValveClient, ValveRaw
from aiogsqc.result import QueryResult


class ValheimClient(ValveClient):
    """Valheim.

    The query port is the game port + 1. Servers answer queries by default, but not
    when started with ``-public 0``. Crossplay servers always report 0 players, the
    included start script enables crossplay with ``-crossplay``.

    Valheim reports a placeholder version and repeats the server name as the map,
    so the version is taken from the ``g`` keyword and the map is left empty.
    """

    default_port = 2457

    version_keyword: ClassVar[str] = "g"

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        result = super()._build_result(raw, latency)
        keywords = self.parse_keywords(raw.info.keywords)
        version = keywords.get(self.version_keyword) or result.version
        return replace(result, map=None, version=version)

    @staticmethod
    def parse_keywords(keywords: str | None) -> dict[str, str]:
        """Parse Valheim's ``g=1.0.21,n=41,m=`` style keywords."""
        pairs = (item.partition("=") for item in (keywords or "").split(","))
        return {key: value for key, _, value in pairs if key}
