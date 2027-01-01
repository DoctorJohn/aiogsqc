"""Queries against real game servers.

Each test is skipped unless its environment variable points at a running server,
for example ``AIOGSQC_MINECRAFT_JAVA=127.0.0.1:25565``. Clients that need
credentials read them from ``AIOGSQC_<NAME>_PASSWORD``, and Hytale additionally from
``AIOGSQC_HYTALE_USERNAME``.
"""

import os
from collections.abc import Callable
from typing import Any

import pytest

import aiogsqc
from aiogsqc import Client, QueryResult

pytestmark = pytest.mark.integration

PASSWORD_CLIENTS = {"FACTORIO", "PALWORLD"}

CLIENTS: dict[str, type[Client]] = {
    "ABIOTIC_FACTOR": aiogsqc.AbioticFactorClient,
    "ARK_SURVIVAL_EVOLVED": aiogsqc.ArkSurvivalEvolvedClient,
    "CORE_KEEPER": aiogsqc.CoreKeeperClient,
    "DONT_STARVE_TOGETHER_MASTER": aiogsqc.DontStarveTogetherMasterClient,
    "ECO": aiogsqc.EcoClient,
    "ENSHROUDED": aiogsqc.EnshroudedClient,
    "EURO_TRUCK_SIMULATOR_2": aiogsqc.EuroTruckSimulator2Client,
    "FACTORIO": aiogsqc.FactorioClient,
    "FACTORIO_MASTER": aiogsqc.FactorioMasterClient,
    "HYTALE": aiogsqc.HytaleClient,
    "MINDUSTRY": aiogsqc.MindustryClient,
    "MINECRAFT_BEDROCK": aiogsqc.MinecraftBedrockClient,
    "MINECRAFT_JAVA": aiogsqc.MinecraftJavaClient,
    "MINECRAFT_JAVA_QUERY": aiogsqc.MinecraftJavaQueryClient,
    "PALWORLD": aiogsqc.PalworldClient,
    "PROJECT_ZOMBOID": aiogsqc.ProjectZomboidClient,
    "SEVEN_DAYS_TO_DIE": aiogsqc.SevenDaysToDieClient,
    "SONS_OF_THE_FOREST": aiogsqc.SonsOfTheForestClient,
    "SPACE_STATION_14": aiogsqc.SpaceStation14Client,
    "STARBOUND": aiogsqc.StarboundClient,
    "STARMADE": aiogsqc.StarMadeClient,
    "UNTURNED": aiogsqc.UnturnedClient,
    "V_RISING": aiogsqc.VRisingClient,
    "VALHEIM": aiogsqc.ValheimClient,
    "VELOREN": aiogsqc.VelorenClient,
    "VINTAGE_STORY_MASTER": aiogsqc.VintageStoryMasterClient,
}


def make_client(name: str) -> Client:
    address = os.environ.get(f"AIOGSQC_{name}")
    if not address:
        pytest.skip(f"AIOGSQC_{name} is not set")
    host, _, port = address.rpartition(":") if ":" in address else (address, "", "")
    kwargs: dict[str, Any] = {}
    if name in PASSWORD_CLIENTS:
        kwargs["password"] = os.environ.get(f"AIOGSQC_{name}_PASSWORD", "")
    if name == "HYTALE":
        kwargs["username"] = os.environ.get("AIOGSQC_HYTALE_USERNAME")
        kwargs["password"] = os.environ.get("AIOGSQC_HYTALE_PASSWORD")
        kwargs["verify_tls"] = False
    factory: Callable[..., Client] = CLIENTS[name]
    return factory(host, int(port) if port else None, **kwargs)


@pytest.mark.parametrize("name", sorted(CLIENTS))
async def test_query(name: str):
    result = await make_client(name).query()

    assert isinstance(result, QueryResult)
    assert result.player_count >= 0
    assert result.max_players is None or result.max_players >= 0
    if result.players is not None:
        assert all(player.name for player in result.players)
    assert result.raw is not None
    print(f"\n{name}: {result}")
