from aiogsqc.protocols.valve import ValveClient


class SonsOfTheForestClient(ValveClient):
    """Sons of the Forest.

    Queries the ``QueryPort`` of ``dedicatedserver.cfg``.
    """

    default_port = 27016
