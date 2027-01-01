# AIOGSQC

[![Versions][versions-image]][versions-url]
[![PyPI][pypi-image]][pypi-url]
[![Downloads][downloads-image]][downloads-url]
[![Codecov][codecov-image]][codecov-url]
[![License][license-image]][license-url]

[versions-image]: https://img.shields.io/pypi/pyversions/aiogsqc
[versions-url]: https://github.com/DoctorJohn/aiogsqc/blob/main/pyproject.toml
[pypi-image]: https://img.shields.io/pypi/v/aiogsqc
[pypi-url]: https://pypi.org/project/aiogsqc/
[downloads-image]: https://img.shields.io/pypi/dm/aiogsqc
[downloads-url]: https://pypistats.org/packages/aiogsqc
[codecov-image]: https://codecov.io/gh/DoctorJohn/aiogsqc/branch/main/graph/badge.svg
[codecov-url]: https://codecov.io/gh/DoctorJohn/aiogsqc
[license-image]: https://img.shields.io/pypi/l/aiogsqc
[license-url]: https://github.com/DoctorJohn/aiogsqc/blob/main/LICENSE

Fully typed, asynchronous game server query clients for Python.

## Installation

```sh
pip install aiogsqc
```

## Usage

```python
import asyncio

from aiogsqc import MinecraftBedrockClient


async def main():
    client = MinecraftBedrockClient("127.0.0.1")
    result = await client.query()
    print(result.name, result.player_count, result.max_players)


asyncio.run(main())
```

### Results

The `query()` method returns a `QueryResult` with fields shared by all clients.
Additional data delivered by the underlying query protocol can be accessed through `raw`.

| Field                   | Description                               |
|-------------------------|-------------------------------------------|
| `name`                  | Server name                               |
| `description`           | Server description or message of the day  |
| `map`                   | Map, level or world                       |
| `version`               | Game or server version                    |
| `player_count`          | Players online, as reported by the server |
| `max_players`           | Player limit                              |
| `players`               | Tuple of `Player(name=...)`               |
| `is_password_protected` | Whether joining requires a password       |
| `game_port`             | Port players use to join                  |
| `latency`               | Round trip time in seconds                |
| `raw`                   | Everything the protocol delivered         |

### Errors

Querying a game server may raise a `QueryError` such as `QueryTimeoutError`, `QueryConnectionError`, `QueryResponseInvalidError`, `QueryAuthenticationError` or `QueryServerNotFoundError`.

## Supported games

| Game                   | Client                           | Protocol             | Default port | Player names |
|------------------------|----------------------------------|----------------------|--------------|--------------|
| 7 Days to Die          | `SevenDaysToDieClient`           | Valve A2S (+ telnet) | 26900        | with telnet  |
| Abiotic Factor         | `AbioticFactorClient`            | Valve A2S            | 27015        | yes          |
| ARK: Survival Evolved  | `ArkSurvivalEvolvedClient`       | Valve A2S            | 27015        | yes          |
| Core Keeper            | `CoreKeeperClient`               | Valve A2S            | 1235         | yes          |
| Don't Starve Together  | `DontStarveTogetherMasterClient` | Klei lobby           | 10999        | no           |
| Eco                    | `EcoClient`                      | HTTP (web server)    | 3001         | yes          |
| Enshrouded             | `EnshroudedClient`               | Valve A2S            | 15637        | yes          |
| Euro Truck Simulator 2 | `EuroTruckSimulator2Client`      | Valve A2S            | 27016        | yes          |
| Factorio               | `FactorioClient`                 | RCON                 | 27015        | yes          |
| Factorio               | `FactorioMasterClient`           | Matchmaking server   | 34197        | yes          |
| Hytale                 | `HytaleClient`                   | Nitrado Query plugin | 5523         | yes          |
| Mindustry              | `MindustryClient`                | arc-net discovery    | 6567         | no           |
| Minecraft: Bedrock     | `MinecraftBedrockClient`         | RakNet / NetherNet   | 19132 / 7551 | no           |
| Minecraft: Java        | `MinecraftJavaClient`            | Server List Ping     | 25565        | sample       |
| Minecraft: Java        | `MinecraftJavaQueryClient`       | GameSpy 4            | 25565        | yes          |
| Palworld               | `PalworldClient`                 | REST API             | 8212         | yes          |
| Project Zomboid        | `ProjectZomboidClient`           | Valve A2S            | 16261        | yes          |
| Sons of the Forest     | `SonsOfTheForestClient`          | Valve A2S            | 27016        | yes          |
| Space Station 14       | `SpaceStation14Client`           | HTTP (status API)    | 1212         | no           |
| Starbound              | `StarboundClient`                | Valve A2S            | 21025        | yes          |
| StarMade               | `StarMadeClient`                 | StarMade server info | 4242         | no           |
| Unturned               | `UnturnedClient`                 | Valve A2S            | 27015        | yes          |
| V Rising               | `VRisingClient`                  | Valve A2S            | 9877         | yes          |
| Valheim                | `ValheimClient`                  | Valve A2S            | 2457         | yes          |
| Veloren                | `VelorenClient`                  | Veloren query server | 14006        | no           |
| Vintage Story          | `VintageStoryMasterClient`       | Master server        | 42420        | no           |

### Game notes

Some servers need extra setup before they can be queried:

- **7 Days to Die**: player names require telnet access,
  `SevenDaysToDieClient(host, telnet_password="...", telnet_port=8081)`.
- **Core Keeper**: requires the `-port` launch option, queries are answered on that
  port + 1. Without `-port`, the server opens no query port.
- **Don't Starve Together**: only servers listed online in Klei's lobby can be looked
  up, by their public address.
- **Factorio**: `FactorioClient(host, port, password="...")` requires RCON, enabled
  with `--rcon-port` and `--rcon-password`. Without RCON access,
  `FactorioMasterClient` looks up public servers by their public address.
- **Hytale**: requires Nitrado's [WebServer](https://github.com/nitrado/hytale-plugin-webserver)
  and [Query](https://github.com/nitrado/hytale-plugin-query) plugins, queried on the game
  port + 3. Grant `nitrado.query.web.read.basic`, for player names also
  `nitrado.query.web.read.players` and for the map `nitrado.query.web.read.universe`, to
  the `ANONYMOUS` group or to a service account passed as `username` and `password`. The
  default self-signed certificate requires `verify_tls=False`.
- **Minecraft: Java**: `MinecraftJavaQueryClient` lists all players and requires
  `enable-query=true` in `server.properties`.
- **Minecraft: Bedrock**: servers using the NetherNet transport, the default of recent
  versions, are queried on UDP 7551, which must be reachable as well.
- **Palworld**: requires `RESTAPIEnabled=True`, pass the `AdminPassword` as `password`.
- **Space Station 14**: active admins are missing from the player count unless
  `admin.admins_count_in_playercount` in `server_config.toml` is enabled.
- **Starbound**: requires `"runQueryServer": true` in `storage/starbound_server.config`.
- **Unturned**: current servers answer on the game port, older ones on the game
  port + 1.
- **V Rising**: requires `"ListOnSteam": true` in `ServerHostSettings.json`.
- **Valheim**: requires `-public 1`. Crossplay servers always report 0 players.
- **Veloren**: enabled by default on new servers, older ones need
  `query_address: Some("0.0.0.0:14006")` in `settings.ron`.
- **Vintage Story**: requires `Advertise` to be enabled, servers are looked up on the
  official master server by their public address.

## Supported Protocols

Protocol base classes are available too, for games not explicitly supported yet.

| Protocol  | Client            |
|-----------|-------------------|
| GameSpy 4 | `GameSpy4Client`  |
| RCON      | `RconClient`      |
| Valve A2S | `ValveClient`     |

## Development

```sh
uv run ruff check --fix aiogsqc tests
uv run ruff format aiogsqc tests
uv run ty check aiogsqc tests
uv run pytest
```

### Integration tests

Integration tests query real servers and are skipped unless configured, see
`tests/integration/test_live_servers.py`:

```sh
AIOGSQC_MINECRAFT_JAVA=127.0.0.1:25565 uv run pytest tests/integration -s
```
