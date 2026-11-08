import asyncio
from abc import ABC, abstractmethod
from typing import ClassVar, Generic, TypeVar

from aiogsqc.errors import QueryConnectionError, QueryError, QueryTimeoutError
from aiogsqc.result import QueryResult

RawT = TypeVar("RawT")

DEFAULT_TIMEOUT = 5.0


class Client(ABC, Generic[RawT]):
    """Base class of all game server query clients.

    :param host: IP address of the server.
    :param port: Query port of the server, defaults to the game's default query port.
    :param timeout: Seconds to wait for each response from the server.
    """

    default_port: ClassVar[int]

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.host = host
        self.port = self.default_port if port is None else port
        self.timeout = timeout

    def __repr__(self) -> str:
        return f"{type(self).__name__}(host={self.host!r}, port={self.port!r})"

    async def query(self) -> QueryResult[RawT]:
        """Query the server.

        :raises QueryTimeoutError: The server did not respond in time.
        :raises QueryConnectionError: The server could not be reached.
        :raises QueryResponseInvalidError: The server sent malformed data.
        :raises QueryError: Base class of all of the above and other query errors.
        """
        try:
            return await self._query()
        except QueryError:
            raise
        except TimeoutError as error:
            raise QueryTimeoutError("The server did not respond in time") from error
        except (OSError, asyncio.IncompleteReadError) as error:
            raise QueryConnectionError(
                f"Could not query the server: {error}"
            ) from error

    @abstractmethod
    async def _query(self) -> QueryResult[RawT]: ...
