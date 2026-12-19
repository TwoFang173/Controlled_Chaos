"""Her skill icons in BL2's skill menu (dev, M5).

TPS draws all of a character's skill icons from one shared movie and picks each picture by name
(SkillDefinition.SkillIconTextureName, a field BL2 lacks, so it is dropped when her package loads).
BL2 gives each skill a movie of its own that shows one picture. So for each of her skills a movie in
BL2's skill-icon layout is built at runtime: a minimal Scaleform SWF whose one image is the skill's
TPS picture. GFx resolves the image by file name next to the movie, so the movies are created in her
icon package, beside the pictures (textures) they show.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ...core import skillicons as core_skillicons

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
    unrealsdk.logging.info(f"[BL2TPS] skill icons: {msg}")


# The one-picture movie is core/skillicons.py's (generalised from this module for the TPS hunters).
icon_swf = core_skillicons.icon_swf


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
