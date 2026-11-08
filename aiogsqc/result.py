from dataclasses import dataclass
from typing import Generic, TypeVar

RawT_co = TypeVar("RawT_co", covariant=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Player:
    """A player as reported by the server, in the shared format."""

    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class QueryResult(Generic[RawT_co]):
    """The result of a game server query.

    All clients return the same shared fields. Everything the protocol delivered,
    including data that has no shared equivalent, is available on ``raw`` as a
    protocol specific dataclass.

    Fields may be ``None`` when the protocol does not provide them.
    """

    name: str | None
    """Server name, without formatting codes."""

    description: str | None
    """Server description or message of the day, without formatting codes."""

    map: str | None
    """Map, level or world name."""

    version: str | None
    """Game or server version."""

    player_count: int
    """Number of players currently online, as reported by the server."""

    max_players: int | None
    """Maximum number of players, if known."""

    players: tuple[Player, ...] | None
    """Players currently online.

    The tuple may be shorter than ``player_count``,
    for example Minecraft list pings only yield a sample of up to 12 players
    and Steam servers omit players that are still connecting.
    """

    is_password_protected: bool | None
    """Whether joining requires a password, if known."""

    game_port: int | None
    """Port players use to join, if the protocol reports it."""

    latency: float | None
    """Round trip time of the query in seconds, if measured."""

    raw: RawT_co
    """Protocol specific data as delivered by the server, already parsed."""
