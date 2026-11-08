class QueryError(Exception):
    """Base class for all errors raised while querying a game server."""


class QueryTimeoutError(QueryError, TimeoutError):
    """The server did not respond in time."""


class QueryConnectionError(QueryError, ConnectionError):
    """The server could not be reached or closed the connection unexpectedly."""


class QueryResponseInvalidError(QueryError):
    """The server responded with data that does not match the expected protocol."""


class QueryAuthenticationError(QueryError):
    """The server rejected the provided credentials."""


class QueryServerNotFoundError(QueryError):
    """A master server list does not contain the requested server."""
