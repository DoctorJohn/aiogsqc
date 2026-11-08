import re
from dataclasses import replace
from typing import ClassVar

from aiogsqc.protocols.valve import ValveClient, ValveRaw
from aiogsqc.result import QueryResult


class ArkSurvivalEvolvedClient(ValveClient):
    """ARK: Survival Evolved.

    Queries the Steam ``QueryPort``. The version ARK appends to the server name is
    moved to ``version``.
    """

    default_port = 27015

    name_version: ClassVar[re.Pattern[str]] = re.compile(
        r"^(?P<name>.*?)\s*-\s*\(v(?P<version>[\d.]+)\)$"
    )
    """ARK appends the game version to the server name: "My Server - (v358.24)"."""
    password_rule: ClassVar[str] = "ServerPassword_b"

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        result = super()._build_result(raw, latency)
        if match := self.name_version.match(raw.info.name):
            result = replace(
                result, name=match["name"] or None, version=match["version"]
            )
        if raw.rules is not None and self.password_rule in raw.rules:
            password = raw.rules[self.password_rule] == "true"
            result = replace(result, is_password_protected=password)
        return result
