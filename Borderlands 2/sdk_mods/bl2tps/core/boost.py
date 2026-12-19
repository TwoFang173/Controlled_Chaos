"""Each TPS hunter's level-30 entry: "Create New Level 30 <hunter>" in Load Character (the Baroness's boost.py,
generalised; the user, 2026-10-21: the menu had a level-30 Baroness and no level-30 anyone else).

Commander Lilith & the Fight for Sanctuary gives every class a boosted start: a second name id whose default save is
a level-30 profile with the story done up to The Talon of God, 25 skill points, five guns, a shield, a grenade mod, a
relic and a class mod, shown only to owners of the DLC (its `DlcCharDef` is the DLC's character). A hunter's is built
from Gaige's pair: the profile with his class, his package id and his name, and Gaige's class mod taken out (a
Mechromancer's class mod is dead weight on him; the hunters have none of their own yet); the name id with his base
entry's texts and art. Without the DLC's objects there is no boosted entry, as for every class.
"""

from __future__ import annotations

import copy
from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject

TEMPLATE_NAME_ID = "GD_Level30Character.Mechromancer.Mechromancer30"
TEMPLATE_PROFILE = "GD_Level30Character.Mechromancer.Profile_Mechromancer30"
DLC_CHARACTER = "GD_Level30Character.AnemoneDLCCharacterDef"
# Copied from his base entry: its texts, icons, portraits and HUD wiring (properties by prefix).
MIRRORED = ("Localized", "GFxActionSkill", "Scaleform", "CharacterIcon", "CoopCharacterIcon", "StatusMenuGFx",
            "PlayerRegistrationPortrait", "CharacterSelectionGFx", "XlastCharacterIdOffset")

_RF_ROOTSET = 0x4000
_built: dict[str, dict[str, UObject]] = {}
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] level 30: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _make(cls: str, pkg: UObject, name: str, template: UObject) -> UObject:
    obj = _find(cls, f"{pkg._path_name()}.{name}")
    if obj is None:
        obj = unrealsdk.construct_object(cls, pkg, name, 0, template)
    obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET
    return obj


def _profile(config: Any, pkg: UObject, template: UObject, class_def: UObject) -> UObject:
    profile = _make("PlayerSaveGame", pkg, f"Profile_{config.key.capitalize()}30", template)
    profile.PlayerClassDefinition = class_def
    profile.DLCPlayerClassPackageId = config.package_id
    profile.bIsDlcPlayerClass = True
    ui = profile.UIPreferences
    ui.CharacterName = config.display_name
    profile.UIPreferences = ui
    # copies: struct elements read from an array point into it, and an array given a list of its own elements
    # corrupts their own arrays (the Baroness's save writer crashed on it three times, 2026-10-02)
    items = [copy.copy(entry) for entry in profile.ItemData]
    profile.ItemData = [entry for entry in items if entry.DefinitionData.ItemDefinition is None
                        or entry.DefinitionData.ItemDefinition.Class.Name != "ClassModDefinition"]
    return profile


def _mirror_into(name_id: UObject, base_id: UObject) -> None:
    for prop in dir(base_id):
        if prop.startswith(MIRRORED):
            setattr(name_id, prop, getattr(base_id, prop))


def mirror(key: str, base_id: UObject) -> None:
    """His base entry's texts and art changed (roster.apply_ui): the boosted entry, if built, copies them again."""
    if key in _built:
        _mirror_into(_built[key]["name_id"], base_id)


def register(config: Any, willow_globals: UObject, objs: dict[str, UObject]) -> bool:
    """His boosted entry in this WillowGlobals (a fresh one comes with every map). Built once, from Gaige's pair, as
    soon as the DLC's objects are resident. True once it is listed."""
    name = f"PlayerNameId_{config.key.capitalize()}30"
    if any(n is not None and n.Name == name for n in willow_globals.PlayerNameIdentifiers):
        return True
    if config.key not in _built:
        template_id = _find("PlayerNameIdentifierDefinition", TEMPLATE_NAME_ID)
        template_profile = _find("PlayerSaveGame", TEMPLATE_PROFILE)
        dlc = _find("DownloadableCharacterDefinition", DLC_CHARACTER)
        if template_id is None or template_profile is None or dlc is None:
            if "absent" not in _said:
                _said.add("absent")
                _log("Commander Lilith's boosted entries aren't resident: no level-30 hunters")
            return False
        base_id = objs["name_id"]
        pkg = base_id.Outer
        profile = _profile(config, pkg, template_profile, objs["class_def"])
        name_id = _make("PlayerNameIdentifierDefinition", pkg, name, template_id)
        _mirror_into(name_id, base_id)
        name_id.CharacterName = f"{config.display_name}30"
        name_id.CharacterClassId = objs["class_id"]
        name_id.DefaultSaveGame = profile
        name_id.UISortOrder = max(int(n.UISortOrder) for n in willow_globals.PlayerNameIdentifiers if n is not None) + 1
        name_id.IsDefaultNewCharacter = False
        name_id.bShouldOwnDLCToBeVisible = True
        name_id.DlcCharDef = dlc
        _built[config.key] = {"name_id": name_id, "profile": profile}
        if config.usage:                     # New Game's stand-in needs a head and a skin in it (core/looks.py)
            from . import looks  # noqa: PLC0415
            looks.dress_new_characters(config.usage)
        _log(f"{config.key}: built (profile level {profile.ExpLevel}, {len(profile.ItemData)} items, "
             f"{len(profile.WeaponData)} weapons)")
    willow_globals.PlayerNameIdentifiers.append(_built[config.key]["name_id"])
    return True
