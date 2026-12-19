"""Her skill icons in BL2's skill menu (dev, M5).

TPS draws all of a character's skill icons from one shared movie and picks each picture by name
(SkillDefinition.SkillIconTextureName, a field BL2 lacks, so it is dropped when her package loads).
BL2 gives each skill a movie of its own that shows one picture. So for each of her skills a movie in
BL2's skill-icon layout is built at runtime: a minimal Scaleform SWF whose one image is the skill's
TPS picture. GFx resolves the image by file name next to the movie, so the movies are created in her
icon package, beside the pictures (textures) they show.
"""

from __future__ import annotations

import struct
from collections.abc import Iterator
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ..core import swf

SKILL_PACKAGES = "Crocus_Baroness_"      # her skills' packages (forced exports of her streaming package)
ICON_PACKAGE = "SharedSkillIcons_Cro_Aurelia"
ICON_PREFIX = "SkillIcon-"
MOVIE_SUFFIX = "_Movie"      # the picture's own name is taken by its texture
ICON_SIZE = 64               # pixels, BL2's and TPS's skill icon size

# Skill object name -> TPS picture name (after "SkillIcon-"), from tools/skillicons.py. Some skills
# use another skill's picture in TPS too (Bitter Riposte shows Whiteout's, Whiteout Let It Go's).
SKILL_ICONS = {
    "ABackhandToRemember": "Backhand_to_Remember", "ABackhandToRemember_Active": "Backhand_to_Remember",
    "ABackhandToRemember_Cooldown": "Backhand_to_Remember",
    "ABackhandToRemember_Motivate": "Backhand_to_Remember", "AllGloryToTheMaster": "All_Glory",
    "AllGloryToTheMaster_Active": "All_Glory", "AllGloryToTheMaster_DamagedByServant": "All_Glory",
    "Avalanche": "Avalanche", "Avalanche_Active": "Avalanche", "BitterRiposte": "Whiteout",
    "ColdAdvance": "Cold_Advance", "ContractualObligations": "Indentured_Servitude",
    "ContractualObligations_Cooldown": "Indentured_Servitude",
    "ContractualObligations_EndTheContract": "Indentured_Servitude",
    "ContractualObligations_Master": "Indentured_Servitude",
    "ContractualObligations_PresentContract": "Indentured_Servitude",
    "ContractualObligations_Servant": "Indentured_Servitude", "CullingTheHerd": "Culling_the_Herd",
    "CullingTheHerd_Active": "Culling_the_Herd", "CustomLoads": "Custom_Loads", "Duchess": "Duchess",
    "Duchess_Active": "Duchess", "ExcellentShotMadam": "Excellent_Shot_Madame",
    "ExcellentShotMadam_Marked": "Excellent_Shot_Madame", "FragmentRain": "Fragment_Rain",
    "FrigidTouch": "Frigid_Touch", "Frostbite": "Frostbite", "INeverMiss": "I_Never_Miss",
    "INeverMiss_Active": "I_Never_Miss", "INeverMiss_Feedback": "I_Never_Miss",
    "KeepYourChinUp": "Keep_Your_Chin_Up", "LargeCalibur": "Large_Caliber",
    "LongRangeKiller": "Long-Range_Killer", "MagicBullet": "Magic_Bullet",
    "MagicBullet_Active": "Magic_Bullet", "Markswoman": "Markswoman",
    "NextToCleanliness": "Next_to_Cleanliness", "OnlyTheBest": "Only_the_Best",
    "OnlyTheBest_SniperRifle": "Only_the_Best", "Podsnappery": "Podsnappery", "PolarVortex": "Polar_Vortex",
    "ProtectYourAssets": "Protect_Your_Assets", "PrudentPrudence": "Prudent_Prudence",
    "PrudentPrudence_Active": "Prudent_Prudence", "QualityNotQuantity": "Quality_Not_Quantity",
    "SaveTheQueen": "Save_the_Queen", "SaveTheQueen_Marked": "Save_the_Queen", "ShortSummer": "Short_Summer",
    "ShortSummer_Active": "Short_Summer", "ShortSummer_Feedback": "Short_Summer",
    "SilverLining": "Silver_Lining", "Valet": "Valet", "Valet_Active": "Valet", "WaitForIt": "Wait_for_It",
    "WaitForIt_Active": "Wait_for_It", "WaitForIt_Feedback": "Wait_for_It", "WarningShot": "Warning_Shot",
    "WarningShot_Active": "Warning_Shot", "Whiteout": "Let_It_Go", "WintersFury": "Winters_Fury",
    "WintersFury_Cooldown": "Winters_Fury", "WintersVeil": "Cold_Front", "Wintertide": "Wintertide",
    "YouFirst": "You_First",
}


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] skill icons: {msg}")


# --- A one-picture Scaleform movie, in the layout of BL2's own skill icons (e.g. Maya's
# SharedSkillIcons_Siren.SkillIcon-Accelerate): stage 550x400, the picture drawn as a bitmap-filled
# square centred on the origin, which the skill menu places at the cell's centre.

def _square_shape(shape_id: int, bitmap_id: int, size: int) -> bytes:
    half = size * 10                                   # 20 twips per pixel
    fills = (bytes([2])
             + b"\x41" + struct.pack("<H", 0xFFFF) + swf.scale_matrix(20.0, 0, 0)       # as gfxexport writes it
             + b"\x41" + struct.pack("<H", bitmap_id) + swf.scale_matrix(20.0, -half, -half))
    edges = swf.Bits().put(2, 4).put(0, 4)                # fill style bits, line style bits
    move = swf.signed_bits(-half, -half)
    edges.put(0, 1).put(0b00101, 5).put(move, 5).signed(move, -half, -half).put(2, 2)   # move, fill 2
    for vertical, delta in ((0, 2 * half), (1, 2 * half), (0, -2 * half), (1, -2 * half)):
        width = swf.signed_bits(delta)
        edges.put(0b11, 2).put(width - 2, 4).put(0, 1).put(vertical, 1).signed(width, delta)
    edges.put(0, 6)                                    # end of shape
    return (struct.pack("<H", shape_id) + swf.rect(-half, half, -half, half) + fills + b"\x00"
            + edges.done())


def icon_swf(picture: str, size: int = ICON_SIZE) -> bytes:
    """An uncompressed GFx movie showing the texture `picture` (resolved next to the movie)."""
    tags = b"".join((
        swf.tag(1000, struct.pack("<HIH", 0x036E, 0, 13) + swf.pstr("") + swf.pstr(picture)),        # exporter info
        swf.tag(69, struct.pack("<I", 0)),                                                     # file attributes
        swf.tag(9, b"\xff\xff\xff"),                                                           # background
        swf.tag(1009, struct.pack("<IHHH", 1, 13, size, size) + swf.pstr(picture) + swf.pstr(f"{picture}.tga") + b"\x00"),
        swf.tag(56, struct.pack("<HH", 1, 1) + picture.encode("ascii") + b"\x00"),             # export the image
        swf.tag(2, _square_shape(2, 1, size)),
        swf.tag(26, b"\x06" + struct.pack("<HH", 1, 2) + b"\x00"),                             # place it, depth 1
        swf.tag(1),                                                                            # show frame
        swf.tag(0),
    ))
    body = swf.rect(0, 11000, 0, 8000) + struct.pack("<HH", 24 << 8, 1) + tags
    return b"GFX" + bytes([11]) + struct.pack("<I", 8 + len(body)) + body


# --- Runtime

def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _movie(picture: str) -> UObject | None:
    texture_name = ICON_PREFIX + picture
    movie = _find("SwfMovie", f"{ICON_PACKAGE}.{texture_name}{MOVIE_SUFFIX}")
    if movie is not None:
        return movie
    package = _find("Package", ICON_PACKAGE)
    texture = _find("Texture2D", f"{ICON_PACKAGE}.{texture_name}")
    if package is None or texture is None:
        return None
    movie = unrealsdk.construct_object("SwfMovie", package, texture_name + MOVIE_SUFFIX)
    movie.RawData = list(icon_swf(texture_name))
    movie.References = [texture]
    return movie


def _her_skills() -> Iterator[UObject]:
    """Her resident skill definitions. (Walking her SkillTreeDefinition doesn't work: once the
    player's tree is built nothing references it and it is garbage-collected, while the branches and
    skills stay alive, 2026-09-30.)"""
    for skill in unrealsdk.find_all("SkillDefinition"):
        if skill.Name in SKILL_ICONS and skill._path_name().startswith(SKILL_PACKAGES):
            yield skill


def apply() -> int:
    """Give each of her resident skills its own icon movie (idempotent). Returns how many changed."""
    changed = 0
    for skill in _her_skills():
        icon = skill.SkillIcon
        if icon is not None and icon.Name.endswith(MOVIE_SUFFIX):
            continue
        movie = _movie(SKILL_ICONS[skill.Name])
        if movie is not None:
            skill.SkillIcon = movie
            changed += 1
    if changed:
        _log(f"{changed} skills given their own icon movie")
    return changed


@hook("WillowGame.WillowPlayerController:InitPlayerSkillTree", Type.POST)
def _after_skill_tree(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    apply()


@hook("WillowGame.StatusMenuExGFxMovie:SetupSkillTree")
def _before_skill_menu(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    apply()


HOOKS = (_after_skill_tree, _before_skill_menu)
