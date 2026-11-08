from dataclasses import replace
from typing import ClassVar

from aiogsqc._text import clean
from aiogsqc.protocols.valve import ValveClient, ValveRaw
from aiogsqc.result import QueryResult


class ProjectZomboidClient(ValveClient):
    """Project Zomboid.

    Queries the game port (``DefaultPort``). Rules are requested by default because
    Project Zomboid reports its description (``PublicDescription``) there. The
    placeholder A2S version is replaced with the game version from the keywords,
    for example ``hidden;vanilla;pvp;VERSION:42.21``.
    """

    default_port = 16261
    default_rules = True

    version_keyword: ClassVar[str] = "VERSION:"
    version_rule: ClassVar[str] = "version"
    description_rule: ClassVar[str] = "description"

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        result = super()._build_result(raw, latency)
        rules = raw.rules or {}
        version = self._find_keyword_version(raw.info.keywords)
        return replace(
            result,
            version=version or rules.get(self.version_rule) or result.version,
            description=clean(rules.get(self.description_rule)),
        )

    @classmethod
    def _find_keyword_version(cls, keywords: str | None) -> str | None:
        for keyword in (keywords or "").split(";"):
            if keyword.startswith(cls.version_keyword):
                return keyword.removeprefix(cls.version_keyword)
        return None
