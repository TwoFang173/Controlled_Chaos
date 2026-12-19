"""Her level-30 boost entry (M7; RESEARCH.md §6.5): "new level 30 Aurelia" in Load Character.

Commander Lilith & the Fight for Sanctuary (Anemone) gives every class a boosted start: a second name id
(`GD_Level30Character.<Class>.<Class>30`, CharacterName "<Name>30") whose default save is a level-30 profile with the
story done up to The Talon of God, 25 skill points, five guns, a shield, a grenade mod, a relic and a class mod. Its
`DlcCharDef` is the DLC's own character definition, so the entry shows only for owners of the DLC; the character
select hides it from the class tiles (its default save is level 30) and Load Character offers it as a new level-30
character once it is in `WillowGlobals.PlayerNameIdentifiers`.

Hers is built from Gaige's pair: the profile with her class, her package id and her name, and Gaige's Jill of Trades
replaced by one of her own uncommon class mods (Privileged: Frigid Touch, Culling the Herd, Bitter Riposte, two of
her trees, as Jill of Trades spans Gaige's); her name id with her base entry's texts. The parts stay the generic
ones both games' class mods share, and its title is BL2's own "Class Mod", as on every class mod of hers the game
rolls: up to 0.6.2 the profile named the copy of it at TPS's path, which no item library holds, so a new level 30
Aurelia's class mod came out without a title ("Privileged Class"; RESEARCH.md §6.88). Without the DLC's objects
there is no boosted entry, as for every class.
"""

from __future__ import annotations

import copy

import unrealsdk
from unrealsdk.unreal import UObject

TEMPLATE_NAME_ID = "GD_Level30Character.Mechromancer.Mechromancer30"
TEMPLATE_PROFILE = "GD_Level30Character.Mechromancer.Profile_Mechromancer30"
DLC_CHARACTER = "GD_Level30Character.AnemoneDLCCharacterDef"
NAME_ID = "PlayerNameId_Aurelia30"
PROFILE = "Profile_Aurelia30"
CHARACTER_NAME = "Aurelia30"
CLASS_MOD = {                       # her uncommon Privileged, in the item's definition fields
    "ItemDefinition": ("ClassModDefinition", "Crocus_ClassMods.A_Item_Baroness.ClassMod_Baroness_Privileged"),
    "BalanceDefinition": ("ClassModBalanceDefinition",
                          "GD_Crocus_ItemGrades.ClassMods.BalDef_ClassMod_Baroness_02_Uncommon"),
    "ManufacturerDefinition": ("ManufacturerDefinition", "GD_Manufacturers.Manufacturers.Hyperion"),
    "PrefixItemNamePartDefinition": ("ItemNamePartDefinition",
                                     "Crocus_ClassMods.Prefix_Baroness.Prefix_Priviliged_01_Class"),
    "TitleItemNamePartDefinition": ("ItemNamePartDefinition", "GD_ClassMods.Title.Title_ClassMod"),
}
# Copied from her base entry: its texts, icons, portraits and HUD wiring (properties by prefix).
MIRRORED = ("Localized", "GFxActionSkill", "Scaleform", "CharacterIcon", "CoopCharacterIcon", "StatusMenuGFx",
            "PlayerRegistrationPortrait", "CharacterSelectionGFx", "XlastCharacterIdOffset")

_RF_ROOTSET = 0x4000
_state = {"said": ""}
_built: dict[str, UObject] = {}


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] boost: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _say(what: str, msg: str) -> None:
    if _state["said"] != what:
        _state["said"] = what
        _log(msg)


def _make(cls: str, pkg: UObject, name: str, template: UObject) -> UObject:
    obj = _find(cls, f"{pkg._path_name()}.{name}")
    if obj is None:
        obj = unrealsdk.construct_object(cls, pkg, name, 0, template)
    obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET
    return obj


def _profile(pkg: UObject, template: UObject, base_profile: UObject, class_def: UObject, package_id: int) -> UObject:
    profile = _make("PlayerSaveGame", pkg, PROFILE, template)
    profile.PlayerClassDefinition = class_def
    profile.DLCPlayerClassPackageId = package_id
    profile.bIsDlcPlayerClass = True
    ui = profile.UIPreferences
    ui.CharacterName = base_profile.UIPreferences.CharacterName or "Aurelia"
    profile.UIPreferences = ui
    resolved = {field: _find(cls, path) for field, (cls, path) in CLASS_MOD.items()}
    # copies: struct elements read from an array point into it, and an array given a list of its own elements
    # corrupts their own arrays (the save writer crashed on it three times, 2026-10-02)
    items = [copy.copy(entry) for entry in profile.ItemData]
    for entry in items:
        definition = entry.DefinitionData.ItemDefinition
        if definition is None or definition.Class.Name != "ClassModDefinition":
            continue
        if resolved["ItemDefinition"] is None or resolved["BalanceDefinition"] is None:
            items.remove(entry)                     # Gaige's class mod would be dead weight on her
            _log("her class mod isn't resident; the boosted profile has none")
            break
        data = entry.DefinitionData
        for field, value in resolved.items():
            if value is not None:
                setattr(data, field, value)
        entry.DefinitionData = data
        break
    profile.ItemData = items
    return profile


def _mirror_into(name_id: UObject, base_id: UObject) -> None:
    for prop in dir(base_id):
        if prop.startswith(MIRRORED):
            setattr(name_id, prop, getattr(base_id, prop))


def mirror(base_id: UObject) -> None:
    """Her base entry's texts and art changed (roster.apply_ui): the boosted entry, if built, copies them again."""
    if _built:
        _mirror_into(_built["name_id"], base_id)


def register(willow_globals: UObject, base_id: UObject, class_id: UObject, class_def: UObject,
             base_profile: UObject, package_id: int) -> bool:
    """Her boosted entry in this WillowGlobals (a fresh one comes with every map). Built once, from Gaige's pair, as
    soon as the DLC's objects are resident."""
    if any(n is not None and n.Name == NAME_ID for n in willow_globals.PlayerNameIdentifiers):
        return True
    if not _built:
        template_id = _find("PlayerNameIdentifierDefinition", TEMPLATE_NAME_ID)
        template_profile = _find("PlayerSaveGame", TEMPLATE_PROFILE)
        dlc = _find("DownloadableCharacterDefinition", DLC_CHARACTER)
        if template_id is None or template_profile is None or dlc is None:
            _say("absent", "Commander Lilith's boosted entries aren't resident; no level-30 Aurelia")
            return False
        pkg = base_id.Outer
        profile = _profile(pkg, template_profile, base_profile, class_def, package_id)
        name_id = _make("PlayerNameIdentifierDefinition", pkg, NAME_ID, template_id)
        _mirror_into(name_id, base_id)
        name_id.CharacterName = CHARACTER_NAME
        name_id.CharacterClassId = class_id
        name_id.DefaultSaveGame = profile
        name_id.UISortOrder = max(int(n.UISortOrder) for n in willow_globals.PlayerNameIdentifiers if n is not None) + 1
        name_id.IsDefaultNewCharacter = False
        name_id.bShouldOwnDLCToBeVisible = True
        name_id.DlcCharDef = dlc
        _built.update(name_id=name_id, profile=profile)
        _say("on", f"level-30 Aurelia built (profile level {profile.ExpLevel}, {len(profile.ItemData)} items, "
                   f"{len(profile.WeaponData)} weapons, sort {name_id.UISortOrder})")
    willow_globals.PlayerNameIdentifiers.append(_built["name_id"])
    return True
