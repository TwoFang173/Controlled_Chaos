"""Her Claptastic Voyage heads and skins (0.10.0): 22 more looks, from the Claptastic Voyage's own folders.

The Baroness Pack brings 104 looks of hers (its `CD_Baroness_*` packages, the `custom` recipe). TPS's Claptastic
Voyage DLC adds 22, in `DLC/Marigold/Lic/Content` (`CD_Baroness_Head_Ma_Bar01_SF` ...), with their definitions, look
items and drop pools in `DLC/Marigold/Compat/Content/Marigold_Startup_SF.upk`. Built only when the player has it.

- **Textures.** Their big mips are in the DLC's own caches (`Compat/Textures/CharTextures_marigold.tfc`, 500 MB, and
  `Textures_marigold.tfc`, 560 MB, mostly other things'). Stored inline they would be ~17 MB a look; the caches can't
  be copied whole. `texcache.Plan` copies each block her 22 packages name, compressed and once, into a cache of hers
  (`Aurelia_Looks.tfc`, 54 MB), and points the packages at it (tps2bl2.convert's `plan`).
- **Definitions.** Her looks' definitions (`GD_AllCustoms_Marigold.Baroness`), their items and balances
  (`GD_Baroness_Items_Marigold`) and her drop pools (`GD_CustomItemPools_Marigold.Baroness`), each whole, are carried
  out of the DLC's startup package into one of the mod's (`Aurelia_Marigold_SF.upk`), keeping TPS's network
  identity (upkextract `net_identity`): BL2 has none of these packages, and two games name them to each other so.

The mod loads that package before it fits her looks (baroness/classmods.py). The same build is bl2tps's (its
converter/character.look_targets), where it was measured in the game, co-op included.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import tps2bl2
from findexport import load_any
from guidcache import read as read_guid_cache
from texcache import Plan
from upkextract import Extraction

CONTENT = Path("DLC/Marigold/Lic/Content")
STARTUP = Path("DLC/Marigold/Compat/Content/Marigold_Startup_SF.upk")
CACHE = "Aurelia_Looks"                     # her cache (a name no other cache has)
DEFINITIONS = "Aurelia_Marigold_SF.upk"
TEXTURE_GROUPS = ("CD_Heads_Baroness_Marigold", "CD_Skins_Baroness_Marigold")
GROUPS = ("GD_AllCustoms_Marigold.Baroness", "GD_Baroness_Items_Marigold.Baroness",
          "GD_Baroness_Items_Marigold.BalanceDefs", "GD_Baroness_Items_Marigold.AttributePresentation_Baroness",
          "GD_CustomItemPools_Marigold.Baroness")

_plans: dict[tuple[str, ...], Plan] = {}


def sources(tps: Path) -> list[Path]:
    """Her Claptastic Voyage look packages in the player's TPS ([] without the DLC)."""
    folder = tps / CONTENT
    if not folder.is_dir() or not (tps / STARTUP).is_file():
        return []
    return sorted(folder.glob("CD_Baroness_*_SF.upk"))


def plan(srcs: list[Path]) -> Plan:
    """Where each of their textures' blocks lands in her cache: the same for every package of one build."""
    key = tuple(str(p) for p in srcs)
    if key not in _plans:
        _plans[key] = Plan(srcs, TEXTURE_GROUPS, CACHE)
    return _plans[key]


def write_cache(srcs: list[Path], out: Path) -> int:
    """Her cache: the blocks the plan lists, copied from the DLC's caches. Returns its size."""
    return plan(srcs).write(CACHE, out)


def _bl2_packages(bl2: Path) -> frozenset[str]:
    cooked = bl2 / "WillowGame" / "CookedPCConsole"
    caches = [cooked / "GuidCache.upk", cooked / "GuidCache_maingamerefs.upk",
              *sorted((bl2 / "DLC").glob("*/Compat/Content/GuidCache_*.upk"))]
    return frozenset(k[0].lower() for path in caches if path.is_file() for k in read_guid_cache(path))


def extract_definitions(tps: Path, bl2: Path, out: Path) -> int:
    """Her looks' definitions, items, balances and pools (GROUPS) into one package. Returns how many exports."""
    known = _bl2_packages(bl2)
    if not known:
        raise RuntimeError(f"BL2's GUID caches aren't in {bl2}: which packages are BL2's can't be told")
    ex = Extraction("Aurelia_Marigold", any_root=True, keep_all=True,
                    net_identity=lambda top: top.lower() not in known)
    pkg = load_any(tps / STARTUP)
    if pkg is None:
        raise RuntimeError(f"{STARTUP} can't be read")
    there = {pkg.path_of(e.index) for e in pkg.exports}
    for group in GROUPS:
        if group.split(".")[0].lower() in known:
            raise RuntimeError(f"{group}: a package of BL2's own name")
        if group in there:
            ex.add(pkg, group, group)
    header = SimpleNamespace(file_version=832, licensee_version=46, package_flags=0x80880009,
                             engine_version=tps2bl2.BL2_ENGINE_VERSION,
                             cooker_version=tps2bl2.BL2_COOKER_VERSION, package_source=0)
    report = ex.write(out, header)
    return sum(n for k, n in report.items() if k.startswith("extracted"))
