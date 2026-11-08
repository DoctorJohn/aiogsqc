import base64
import binascii
from dataclasses import replace
from typing import ClassVar

from aiogsqc.protocols.valve import ValveClient, ValveRaw
from aiogsqc.result import QueryResult


class EuroTruckSimulator2Client(ValveClient):
    """Euro Truck Simulator 2.

    Queries the ``query_port`` of ``server_config.sii``. The server never sets the
    A2S password flag, so it is read from the encoded keywords instead. The lobby
    description is not exposed.
    """

    default_port = 27016

    password_flag_index: ClassVar[int] = 5
    """Index of the password flag in the base64 decoded keywords, observed on a live
    server as ``64 00 65 00 4b <password> 00 00``."""

    def _build_result(self, raw: ValveRaw, latency: float) -> QueryResult[ValveRaw]:
        result = super()._build_result(raw, latency)
        try:
            flags = base64.b64decode(raw.info.keywords or "", validate=True)
        except (binascii.Error, ValueError):
            return result
        if len(flags) > self.password_flag_index:
            password = bool(flags[self.password_flag_index])
            result = replace(result, is_password_protected=password)
        return result
