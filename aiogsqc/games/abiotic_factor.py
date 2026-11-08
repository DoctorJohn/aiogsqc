from aiogsqc.protocols.valve import ValveClient


class AbioticFactorClient(ValveClient):
    """Abiotic Factor.

    Queries the Steam query port (``-QueryPort``).
    """

    default_port = 27015
