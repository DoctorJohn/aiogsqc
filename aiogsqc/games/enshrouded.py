from aiogsqc.protocols.valve import ValveClient


class EnshroudedClient(ValveClient):
    """Enshrouded.

    Queries the ``queryPort`` of ``enshrouded_server.json``.
    """

    default_port = 15637
