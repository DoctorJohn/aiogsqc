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
| ----------------------- | ----------------------------------------- |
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
| ---------------------- | -------------------------------- | -------------------- | ------------ | ------------ |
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

### Setup

Most game servers can be queried with their default settings.
However, the following games require some additional setup steps.

#### 7 Days to Die

Servers can be queried by default, but only reveal player names through telnet, which requires a password.
Set `TelnetPassword` in `serverconfig.xml`, located in the installation directory of the server:

```xml
<property name="TelnetPassword" value="secret"/>
```

Then pass the password to the client, and the `TelnetPort` if it was changed:

```python
import asyncio

from aiogsqc import SevenDaysToDieClient


async def main():
    client = SevenDaysToDieClient(
        "127.0.0.1",
        telnet_password="secret",
        telnet_port=8081,
    )
    result = await client.query()
    print(result.players)


asyncio.run(main())
```

#### Core Keeper

Servers only open a query port when started with the `-port` argument.
The query port is the specified port + 1, so start the server with `-port 1234` to match the default port of the client.

#### Don't Starve Together

Servers are looked up in Klei's public server list.
Pass the public IP address of the server to the client, even if the server runs on the same machine or network:

```python
import asyncio

from aiogsqc import DontStarveTogetherMasterClient


async def main():
    client = DontStarveTogetherMasterClient("203.0.113.10")
    result = await client.query()
    print(result.name, result.player_count, result.max_players)


asyncio.run(main())
```

#### Factorio (RCON)

`FactorioClient` queries servers through RCON, which is disabled by default.
Start the server with `--rcon-port 27015` and `--rcon-password secret`, then pass both values to the client:

```python
import asyncio

from aiogsqc import FactorioClient


async def main():
    client = FactorioClient("127.0.0.1", 27015, password="secret")
    result = await client.query()
    print(result.name, result.player_count, result.max_players)


asyncio.run(main())
```

#### Factorio (Master)

`FactorioMasterClient` works without RCON, but only finds servers listed in the public server browser.
To list a server, set the following values in the file passed to it with `--server-settings`.
A template is located at `data/server-settings.example.json` in the installation directory of the server.

```json
{
  "visibility": { "public": true },
  "username": "<factorio.com username>",
  "token": "<factorio.com token>"
}
```

Then pass the public IP address of the server to the client, even if the server runs on the same machine or network:

```python
import asyncio

from aiogsqc import FactorioMasterClient


async def main():
    client = FactorioMasterClient("203.0.113.10")
    result = await client.query()
    print(result.name, result.player_count, result.max_players)


asyncio.run(main())
```

#### Hytale

Servers need Nitrado's [WebServer](https://github.com/nitrado/hytale-plugin-webserver) and [Query](https://github.com/nitrado/hytale-plugin-query) plugins.
Copy both JAR files into the `mods` directory of the server, then allow anonymous queries by adding the following group to `permissions.json`, located in the server directory:

```json
{
  "groups": {
    "ANONYMOUS": [
      "nitrado.query.web.read.basic",
      "nitrado.query.web.read.players",
      "nitrado.query.web.read.universe"
    ]
  }
}
```

The `players` permission is only needed for player names, the `universe` permission only for the map.

The web server listens on the game port + 3 and uses a self-signed certificate by default, so certificate verification needs to be disabled in the client:

```python
import asyncio

from aiogsqc import HytaleClient


async def main():
    client = HytaleClient("127.0.0.1", verify_tls=False)
    result = await client.query()
    print(result.name, result.player_count, result.max_players)


asyncio.run(main())
```

To keep the data private, grant the permissions to a [service account](https://github.com/nitrado/hytale-plugin-webserver/blob/main/docs/admin/service-accounts.md) instead of the `ANONYMOUS` group.
Then pass its full name, such as `serviceaccount.example`, and its password to the client as `username` and `password`.

#### Minecraft: Java (Query)

`MinecraftJavaQueryClient` returns all players instead of just a sample like `MinecraftJavaClient`, but requires the following in `server.properties`, located in the server directory:

```properties
enable-query=true
```

#### Palworld

Servers are queried through their REST API, which is disabled by default.
Set `AdminPassword` and `RESTAPIEnabled` in `PalWorldSettings.ini`, located in `Pal/Saved/Config/LinuxServer` or `Pal/Saved/Config/WindowsServer` in the installation directory of the server.
If the file is empty, copy the contents of `DefaultPalWorldSettings.ini` from the installation directory first.

```ini
[/Script/Pal.PalGameWorldSettings]
OptionSettings=(...,AdminPassword="secret",...,RESTAPIEnabled=True,...)
```

Then pass the admin password to the client:

```python
import asyncio

from aiogsqc import PalworldClient


async def main():
    client = PalworldClient("127.0.0.1", password="secret")
    result = await client.query()
    print(result.name, result.player_count, result.max_players)


asyncio.run(main())
```

#### Space Station 14

Servers can be queried by default, but leave active admins out of the player count.
To include them, set the following in `server_config.toml`, located next to the server executable:

```toml
[admin]
admins_count_in_playercount = true
```

#### Starbound

The query server is disabled by default.
Enable it in `storage/starbound_server.config`, located in the installation directory of the server:

```json
{
  "runQueryServer": true
}
```

#### V Rising

Servers only answer queries when listed on Steam, which is disabled by default.
Enable it in `ServerHostSettings.json`, located in the `Settings` directory of the path passed to the server with `-persistentDataPath`, which defaults to `%USERPROFILE%\AppData\LocalLow\Stunlock Studios\VRisingServer`:

```json
{
  "ListOnSteam": true
}
```

#### Valheim

Crossplay servers always report 0 players.
To get the actual player count, remove the `-crossplay` argument, which the `start_server.sh` script included in the Valheim server files sets by default.
However, without the `-crossplay` argument, only Steam users can join the server.

#### Vintage Story

Servers are looked up on the official master server, but are not listed there by default.
Enable it in `serverconfig.json`, located in the data directory of the server:

```json
{
  "AdvertiseServer": true
}
```

Then pass the public IP address of the server to the client, even if the server runs on the same machine or network:

```python
import asyncio

from aiogsqc import VintageStoryMasterClient


async def main():
    client = VintageStoryMasterClient("203.0.113.10")
    result = await client.query()
    print(result.name, result.player_count, result.max_players)


asyncio.run(main())
```

## Supported protocols

Protocol base classes are available too, for games not explicitly supported yet.

| Protocol  | Client           |
| --------- | ---------------- |
| GameSpy 4 | `GameSpy4Client` |
| RCON      | `RconClient`     |
| Valve A2S | `ValveClient`    |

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
