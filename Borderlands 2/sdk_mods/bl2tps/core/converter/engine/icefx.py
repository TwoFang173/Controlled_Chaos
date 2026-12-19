"""TPS's ice effects for her build: Crocus_IceFX_SF.upk, from TPS's own Startup.upk (RESEARCH.md §6.30, §6.32).

TPS draws a frozen enemy's icicles, its thaw and its shatter natively, with four particle systems in its always-loaded
Startup.upk (`FX_CO_Damage_Ice.Particles`). Its cryo explosions (three sizes) and the Cryo Nova shield's blast are four
more (`FX_CO_Wep_Ice.Particles`), which iceeffects.py puts on the cryo explosions in place of shock's. They are carried
into a package of their own (upkextract.py), under Crocus_IceFX so that nothing clashes with BL2's objects, with the two
meshes the frozen effects need converted (staticmesh.py; a third, IcicleSingleLong, has a physics body the converter
doesn't take, and its emitter stays off).

TPS's materials can't load in BL2: most are left out and drawn at runtime (src/aurelia/particles.py). The explosions
share some of theirs with BL2's own explosions, and BL2's always-loaded Startup.upk has those, and the Cryo Nova's ring
mesh: the package imports BL2's own (`KEEP`), which draw as they are.

The cryo area-effect grenade's spray (`Part_Ice_AOESpray`, RESEARCH.md §6.43) is a ninth, from the same package.

TPS's slam is here too (RESEARCH.md §6.40): the ring of dust and stones every slam raises (`Part_PlayerSlam_500r`, in
TPS's Startup.upk) and the burst of snow a cryo slam adds (`PS_Slam_Ice_500r`, which only the character packages
hold: taken from the Baroness's own, the one her build already reads).

TPS's cryo SHOT effects are here too (RESEARCH.md §6.107; folded in from Pherdee's Cryo Shot FX add-on, bl2-cryo-fx):
the six gun types' cryo muzzle flashes (`FX_CO_Wep_Ice.Particles.MuzzleFlashes`), the cryo bullet tracer, the rocket's
cryo in-flight trail and the fast trail, and the five first-person barrel glows (`Part_Ice_Elemental_*`; TPS has none
for launchers) - all from TPS's Startup.upk; and the cryo bullet impact (`Part_Ice_ImpactFX`) from its WillowGame.upk.
cryo/shotfx.py puts them on her cryo guns at run time (muzzle/tracer/trail lists, the glow component, the impact), the
same way the explosions are added.

The package also carries TPS's cryo element icon for item cards (RESEARCH.md §6.33). Both games draw a card's element
icons from one sheet of UI art (SharedWillowComponents_I1F, 1024x1024, DXT5, in WillowGame.upk), and TPS's has a
snowflake in two places: the stat rows' ("elementIce") and the title's ("ice"). The DXT blocks that hold the two are
copied, as they are, into the corner of a small texture of its own, which src/aurelia/cardicons.py shows on BL2's cards.

    python tools/cli.py icefx <TPS root> <out.upk>
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import texdump
from findexport import PartialPackage
from upk import Package
from upkextract import ExtractError, Extraction

PACKAGE = "GD_BL2TPS_IceFX_SF.upk"      # BL2TPS-namespaced (was Crocus_IceFX_SF in Aurelia; avoids any clash)
TOP = "BL2TPS_IceFX"
SOURCE = Path("WillowGame/CookedPCConsole/Startup.upk")
# TPS path -> its name under Crocus_IceFX.Particles
SYSTEMS = {f"FX_CO_Damage_Ice.Particles.{name}": name
           for name in ("Part_Frozen_Icicles", "Part_Frozen_BreakingLoose", "Part_Frozen_BreakFree", "Part_Frozen_Shatter")}
SYSTEMS.update({f"FX_CO_Wep_Ice.Particles.{name}": name
                for name in ("Part_IceExplosion_Small", "Part_IceExplosion_Medium", "Part_IceExplosion_Large",
                             "Part_Ice_Nova_Shield_Explosion", "Part_Ice_AOESpray",
                             "Part_Shield_Spike_Ice")})      # the cryo Spike shield's spikes (gear.py)
SYSTEMS["FX_CO_Shared.Particles.Part_PlayerSlam_500r"] = "Part_PlayerSlam_500r"
# Cryo shot effects (folded in from Pherdee's Cryo Shot FX, bl2-cryo-fx): the six gun types' cryo muzzle flashes, the
# cryo bullet tracer, the rocket's in-flight trail and the fast trail, and the five first-person barrel glows (TPS
# has no launcher glow) - all from TPS's Startup.upk, carried like the ice effects above.
SHOT_FX = {f"FX_CO_Wep_Ice.Particles.MuzzleFlashes.Part_{kind}_MuzzleFlash_Ice": f"Part_{kind}_MuzzleFlash_Ice"
           for kind in ("Assault", "Pistol", "RL", "SG", "SMG", "SR")}
SHOT_FX.update({f"FX_CO_Wep_Ice.Particles.Part_Ice_Elemental_{kind}": f"Part_Ice_Elemental_{kind}"
                for kind in ("AR", "Pistol", "SG", "SMG", "Sniper")})
SHOT_FX.update({f"FX_CO_Wep_Ice.Particles.{name}": name
                for name in ("Part_Wep_Tracer_Ice", "Part_Ice_Trail_Fast", "Part_InFlight_Ice")})
SYSTEMS.update(SHOT_FX)
# the cryo bullet impact lives in TPS's WillowGame.upk (ICON_SOURCE), not its Startup.upk
GAME_SYSTEMS = {"FX_CO_Wep_Ice.Particles.Part_Ice_ImpactFX": "Part_Ice_ImpactFX"}
# from the Baroness's own package (TPS's Startup.upk has only the plain slam's)
SLAM_SOURCE = Path("DLC/Crocus/Compat/Content/Crocus_Baroness_Streaming_SF.upk")
SLAM_SYSTEMS = {"FX_CO_Shared.Particles.PS_Slam_Ice_500r": "PS_Slam_Ice_500r"}
# Objects BL2 has (its Startup.upk, checked 2026-10-03): imported, not carried
KEEP = frozenset({"EngineMaterials.DefaultParticle",
                  "FX_Brick.Materials.Mati_Impact_Brick_RagePunch",
                  "FX_CHAR_Siren.Materials.Mat_Stagnant_Buildup",
                  "FX_CREA_EXPLoader.Materials.Mati_XPLoader_Glint3",
                  "FX_ENV_Smoke.Materials.Mati_Wispy_Smoke_Cloud_SubUV_LowBias",
                  "FX_Fast_Travel.Mesh.Mesh_FastTravel",
                  "FX_Shared_Dirt.Materials.Mati_Dirt_Chunks_SubUV_2x2",
                  "FX_Shared_Energy.Materials.Mati_Energy_Ring",              # the cryo spike's ring and flare
                  "FX_Shared_Lighting.Materials.Mati_LensFlare02",
                  "FX_Shared_Explosions.Materials.Mati_Distortion_Ring_Add",
                  "FX_Shared_Mesh.Meshes.Planes.DecalPlane_LiquidDev",
                  # the cryo shot effects' BL2 materials (folded in from Pherdee's Cryo Shot FX keep list)
                  "Ake_Wep_Grenades.Ak_Play_Wep_Grenade_Projectile_Fire_Start",
                  "Ake_Wep_Grenades.Ak_Play_Wep_Grenade_Projectile_Fire_Stop",
                  "FX_CHAR_Damage_Matrix.Materials.Mat_Char_Damage_Corrosive_Bubble",
                  "FX_CREA_Skag.Materials.Mat_Dark_Slag_Smoke",
                  "FX_ENV_Fire.Materials.Mat_SubUV_2X2_LerpSmoke",
                  "FX_ENV_Smoke.Materials.Mati_Wispy_Smoke_Cloud_SubUV",
                  "FX_IO_Barrels.Materials.Mat_FX_Barrel_Shock2_Sparks",
                  "FX_Shared_Energy.Materials.Material_EMPShock",
                  "FX_Shared_Sparks.Materials.Mati_Spark_Generic_2",
                  "FX_WEP_Assault.Materials.MS.Mati_Glow_Modulate_Angle_Fade",
                  "FX_WEP_Assault.Materials._Default.Mati_MuzzFlash_Assault_Front",
                  "FX_WEP_Assault.Materials._Default.Mati_MuzzFlash_Assault_Side",
                  "FX_WEP_Elemental.Materials.Mat_Lightning_Vertical_NoBias",
                  "FX_WEP_Explosions.Materials.Mati_Explosive_Spikes",
                  "FX_WEP_Sniper.Materials.Mat_Weapon_Smoke",
                  "FX_WEP_Trails.Materials.Instances.Default.Mati_Default_Bullet_Trail",
                  "FX_WEP_Trails.Materials.Instances.corrosive.Mati_Corrosive_Bullet_Tracer",
                  "FX_WEP_Trails.Materials.Instances.shock.Mati_Shock_Tracer",
                  "FX_WEP_Trails.Materials.Mat_Rocketglow"})
# The cryo element icon: TPS's sheet of card art, and the DXT5 blocks (4x4 pixels each) of it that hold the icon's two
# places, (207, 939)-(244, 976) for the stat rows and (246, 939)-(283, 976) for the title (the sub-images its card
# movie names, read 2026-10-03). They go into the top left corner of a texture of ICON_SIZE, the rest transparent, so
# the icons sit at (3, 3)-(40, 40) and (42, 3)-(79, 40) there: cardicons.py's ICON_PLACES.
ICON_SOURCE = Path("WillowGame/CookedPCConsole/WillowGame.upk")
ICON_SHEET = "SharedWillowComponents.SharedWillowComponents_I1F"
ICON_SHEET_SIZE = (1024, 1024)
ICON_BLOCKS = (51, 234, 20, 10)          # first block's column and row, then columns and rows
ICON_SIZE = (128, 64)
ICON = "Icon_ElementIce"
DXT5_BLOCK = 16
# BL2's seekfree package header, as her converted packages have it (read 2026-10-03)
BL2_HEADER = SimpleNamespace(file_version=832, licensee_version=46, package_flags=0x80880009, engine_version=1712559,
                             cooker_version=134, package_source=0)


def icon_blocks(sheet: bytes) -> bytes:
    """The icon's blocks of TPS's sheet (its one mip, DXT5), in the top left corner of a texture of ICON_SIZE."""
    columns, rows = ICON_SHEET_SIZE[0] // 4, ICON_SHEET_SIZE[1] // 4
    if len(sheet) != columns * rows * DXT5_BLOCK:
        raise ExtractError(f"{ICON_SHEET}: {len(sheet)} bytes, not a {ICON_SHEET_SIZE[0]}x{ICON_SHEET_SIZE[1]} DXT5 mip")
    left, top, wide, high = ICON_BLOCKS
    out_columns, out_rows = ICON_SIZE[0] // 4, ICON_SIZE[1] // 4
    out = bytearray(out_columns * out_rows * DXT5_BLOCK)        # an all-zero block is transparent
    for row in range(high):
        start = ((top + row) * columns + left) * DXT5_BLOCK
        at = row * out_columns * DXT5_BLOCK
        out[at:at + wide * DXT5_BLOCK] = sheet[start:start + wide * DXT5_BLOCK]
    return bytes(out)


def add_icon(extraction: Extraction, game: PartialPackage) -> None:
    """TPS's cryo element icon, from the card art in its WillowGame.upk, as <TOP>.<ICON>."""
    export = next((e for e in game.exports if game.path_of(e.index) == ICON_SHEET), None)
    if export is None:
        raise ExtractError(f"{ICON_SHEET} isn't in {game.path.name}")
    game.ensure_export(export)
    values, levels = texdump.mips(game, export, [game.path.parent])
    width, height, sheet = levels[0]
    if values.get("Format") != "PF_DXT5" or (width, height) != ICON_SHEET_SIZE or sheet is None:
        raise ExtractError(f"{ICON_SHEET}: {values.get('Format')} {width}x{height}, not the sheet this was written for")
    extraction.add_texture(game, ICON_SHEET, f"{TOP}.{ICON}", [(*ICON_SIZE, icon_blocks(sheet))])


def build(startup: Path, out: Path, game: Path | None = None, baroness: Path | None = None) -> str:
    """Write the package from TPS's Startup.upk, for the cryo icon its WillowGame.upk (beside it unless given), and
    for the cryo slam the Baroness's own package (left out when not given); returns what it holds."""
    pkg = PartialPackage.open(startup)
    extraction = Extraction(TOP, keep=KEEP)
    for path, name in SYSTEMS.items():
        extraction.add(pkg, path, f"{TOP}.Particles.{name}")
    count = len(SYSTEMS)
    if baroness is not None:
        hers = Package.load(baroness)             # an ordinary package, compressed in chunks
        for path, name in SLAM_SYSTEMS.items():
            extraction.add(hers, path, f"{TOP}.Particles.{name}")
        count += len(SLAM_SYSTEMS)
    game_pkg = PartialPackage.open(game or startup.with_name(ICON_SOURCE.name))
    for path, name in GAME_SYSTEMS.items():               # the cryo bullet impact, from TPS's WillowGame.upk
        extraction.add(game_pkg, path, f"{TOP}.Particles.{name}")
    count += len(GAME_SYSTEMS)
    add_icon(extraction, game_pkg)
    report = extraction.write(out, BL2_HEADER)
    objects = sum(n for line, n in report.items() if line.startswith(("extracted", "carried")))
    meshes = sum(n for line, n in report.items() if line.startswith("carried and converted"))
    return (f"{count} particle systems, {objects} objects ({meshes} meshes) from TPS's Startup.upk"
            f"{' and her package' if baroness is not None else ''}, the cryo bullet impact and the cryo icon from "
            f"its WillowGame.upk")
