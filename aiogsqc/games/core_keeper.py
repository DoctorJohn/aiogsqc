from aiogsqc.protocols.valve import ValveClient


class CoreKeeperClient(ValveClient):
    """Core Keeper.

    Only servers started with ``-port`` answer queries, on that port + 1. Without
    ``-port`` the server only listens through the Steam relay and opens no query
    port.
    """

    default_port = 1235
