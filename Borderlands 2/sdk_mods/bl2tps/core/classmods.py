"""A hunter's own class mods (common to legendary, and the Holodome's): TPS's, in his class's drops, saveable.

His build carries them from TPS into `BL2TPS_<Key>_ClassMods_SF.upk` at their TPS paths (converter/classmods.py). This
module loads that file after his skills (its references to his skill attributes resolve only to objects already in
memory) and makes it work in BL2:

- **His class.** Their balances and definitions named TPS's class identifier, which BL2 lacks (left None by the
  build): they are pointed at his. A DLC item set makes the save writer drop an item (Aurelia's S3): cleared.
- **Drops.** A class's ordinary class-mod drops are its class identifier's six pools (common to Slayer of
  Terramorphous; TPS's sixth is Eridian Vanquisher). His name his TPS pools, in place of the empty ones core/aster.py
  gave him so he could be listed at all. The Holodome's (Petunia) four grades join his common to very rare pools, as
  likely as one of his own ten (HOLODOME_SHARE), as Aurelia's High Definition does (TPS keeps them on balances no
  pool of BL2's names).
- **Saving.** An item is saved as the places of its definition, parts and balance in the game's asset libraries.
  TPS's own save lists of his packages (PackageAssetSublibrary, carried as TPS made them, so an item's place doesn't
  depend on which hunters a player has) are appended to the base game's libraries, once each, in name order. Their
  framework parts are BL2's own (the build points them there), which BL2's lists already hold.
- **The model.** TPS's own (Wilhelm's power core, Nisha's holster, Athena's shoulder pad, Claptrap's reader, Jack's
  pocket watch), carried in his file with their materials and textures (converter/classmods.models). A definition
  whose model didn't come gets BL2's (a Siren's); one TPS left without a physics asset (Nisha's Eridian Vanquisher)
  takes its model's from a sibling.
- **Two of TPS's own slips.** Claptrap's legendary balance names its one class mod only in its list, and BL2 rolls a
  balance's inventory definition (his legendary pool gave his ordinary ones): named there too. Nisha's legendary
  multiplies her skills (a scale: 5 ranks became 15) where its card and every other class mod add: made to add.
- **Card lines.** A skill line ("+5 Kill Switch Skill") needs a presentation for the skill's attribute in the game's
  list: made from BL2's own skill lines (core/aster._card_line), the skill named by the attribute's resolver.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject

from . import converter, items
from .converter.classmods import CLASSES, SAVED_TOPS, file_of

POOL_FIELDS = ("CommonClassMods", "UncommonClassMods", "RareClassMods", "VeryRareClassMods", "LegendaryClassMods",
               "SlayerOfTerramorphousClassMods")
POOL_GRADES = ("01_Common", "02_Uncommon", "03_Rare", "04_VeryRare", "05_Legendary", "06_EridianVanquisher")
POOL_OUTERS = ("GD_Cork_Itempools.ClassModPools", "GD_Quince_Itempools.ClassModPools")
HOLODOME_BALANCES = "GD_Petunia_ItemGrades.ClassMods.BalDef_Pet_ClassMod_{cls}_{grade}"
# Measured 2026-11-17 (Wilhelm's rare pool, 150 rolls): a share of 0.1 weighed the Holodome's balance twice what was
# meant (its Projector 17%, each of his ten 8%); 0.05 makes it as likely as one of his own ten.
HOLODOME_SHARE = 0.05
STAND_IN = "GD_ClassMods.A_Item_Siren.ClassMod_Siren_Binder"
DEFINITION_TOPS = ("GD_Cork_ClassMods", "GD_Cork_ClassMods_SMJ", "GD_Cork_ClassMods_TW", "GD_Quince_ClassMods",
                   "GD_Petunia_ClassMods")
BALANCE_OUTERS = ("GD_Cork_ItemGrades.ClassMods", "GD_Quince_ItemGrades.ClassMods", "GD_Petunia_ItemGrades.ClassMods")

_RF_ROOTSET = 0x4000
_loaded: set[str] = set()
_attached: set[str] = set()
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] class mods: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> UObject:
    obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET
    return obj


def load(key: str) -> bool:
    """His class-mod file, once, after his skills are in memory (core/hunter.ensure_streaming). False if not built."""
    if key in _loaded:
        return True
    if key not in CLASSES or not (Path.cwd().parents[1] / converter.COOKED / file_of(key)).is_file():
        return False
    unrealsdk.load_package(file_of(key).removesuffix(".upk"))
    _loaded.add(key)
    _log(f"{key}: loaded {file_of(key)}")
    return True


def _his(cls_name: str, outers: tuple[str, ...], class_name: str) -> list[UObject]:
    """His objects of a class directly inside one of `outers` (his class's name in theirs)."""
    lower = f"_{class_name.lower()}"
    return [o for o in unrealsdk.find_all(cls_name, exact=False)
            if o._path_name().rpartition(".")[0] in outers and lower in o.Name.lower()]


def _definitions(class_name: str) -> list[UObject]:
    return [o for o in unrealsdk.find_all("ClassModDefinition", exact=False)
            if o._path_name().split(".")[0] in DEFINITION_TOPS and f".A_Item_{class_name}." in o._path_name()]


MT_SCALE, MT_POST_ADD = 0, 2           # EAttributeModifierType


def _added_skills(definition: UObject) -> int:
    """Its skill slots add their points (+2 is two more ranks), as every other class mod's do. Nisha's legendary
    multiplied them (modifier type 0, a scale: 5 ranks became 15, measured 2026-11-17) while its card says +2.
    Returns how many slots changed."""
    effects = [copy.copy(s) for s in definition.AttributeSlotEffects]
    changed = 0
    for slot in effects:
        attribute = slot.AttributeToModify
        if (attribute is not None and ".SkillGradeModifiers." in attribute._path_name()
                and int(slot.ModifierType) == MT_SCALE):
            slot.ModifierType = MT_POST_ADD
            changed += 1
    if changed:
        definition.AttributeSlotEffects = effects
    return changed


def _patch(class_id: UObject, class_name: str) -> tuple[int, int, int, int]:
    """Returns (definitions, balances, balances given their one definition, skill slots made to add)."""
    balances = _his("ClassModBalanceDefinition", BALANCE_OUTERS, class_name)
    named = 0
    for balance in balances:
        balance.PlayerClassId = class_id
        balance.DlcItemSet = None
        # A balance of one class mod rolls it only when it names it as its inventory definition too: BL2 rolls from
        # the base balance's list otherwise (Claptrap's legendary pool gave his ordinary class mods, 2026-11-17).
        own = [d for d in balance.ClassModDefinitions if d is not None]
        if balance.InventoryDefinition is None and len(own) == 1:
            balance.InventoryDefinition = own[0]
            named += 1
        _root(balance)
    stand_in = _find("ClassModDefinition", STAND_IN)
    definitions = _definitions(class_name)
    added = 0
    for definition in definitions:
        definition.RequiredPlayerClass = class_id
        if definition.NonCompositeSkeletalMesh is None and stand_in is not None:
            definition.NonCompositeSkeletalMesh = stand_in.NonCompositeSkeletalMesh
            definition.OverrideMaterial = stand_in.OverrideMaterial
            definition.PhysicsAsset = stand_in.PhysicsAsset
        elif definition.PhysicsAsset is None:
            definition.PhysicsAsset = next((d.PhysicsAsset for d in definitions if d.PhysicsAsset is not None
                                            and d.NonCompositeSkeletalMesh == definition.NonCompositeSkeletalMesh),
                                           None)
        added += _added_skills(definition)
        _root(definition)
    return len(definitions), len(balances), named, added


def _pools(class_id: UObject, class_name: str) -> int:
    filled = 0
    for field, grade in zip(POOL_FIELDS, POOL_GRADES):
        pool = next((p for outer in POOL_OUTERS
                     if (p := _find("ItemPoolDefinition", f"{outer}.Pool_ClassMod_{class_name}_{grade}")) is not None),
                    None)
        if pool is not None:
            setattr(class_id, field, _root(pool))
            filled += 1
    return filled


def _holodome(class_id: UObject, class_name: str) -> int:
    """The Holodome's four grades in his common to very rare pools (HOLODOME_SHARE of their weight). Idempotent."""
    joined = 0
    for field, grade in zip(POOL_FIELDS[:4], POOL_GRADES[:4]):
        balance = _find("ClassModBalanceDefinition", HOLODOME_BALANCES.format(cls=class_name, grade=grade))
        pool = getattr(class_id, field, None)
        if balance is None or pool is None:
            continue
        entries = [copy.copy(e) for e in pool.BalancedItems]
        if any(e.InvBalanceDefinition == balance for e in entries):
            joined += 1
            continue
        if not entries:
            continue
        entry = copy.copy(entries[0])
        entry.ItmPoolDefinition = None
        entry.InvBalanceDefinition = balance
        weight = copy.copy(entry.Probability)
        weight.BaseValueScaleConstant = float(weight.BaseValueScaleConstant) * HOLODOME_SHARE
        entry.Probability = weight
        pool.BalancedItems = [*entries, entry]
        joined += 1
    return joined


def append_sublibraries() -> int:
    """TPS's save lists of the carried class-mod packages, appended to SKU 0's libraries once each, in name order.
    Returns how many were appended now."""
    manager = items._manager()
    base = next((s for s in manager.RuntimeAssetLibraries if s.Id == 0), None) if manager is not None else None
    if base is None:
        return 0
    configs = list(manager.LibraryConfigs)
    subs = sorted((s for s in unrealsdk.find_all("PackageAssetSublibrary", exact=False)
                   if s._path_name().split(".")[0] in SAVED_TOPS and s._path_name().count(".") == 1),
                  key=lambda s: s._path_name())
    added = 0
    for sub in subs:
        index = next((i for i, c in enumerate(configs) if c.LibraryType == sub.LibraryType), None)
        if index is None:
            continue
        sub.CachedPackageName = sub._path_name().split(".")[0]      # the encoder matches a sublibrary by package
        if items._append(base.Libraries[index], _root(sub)):
            added += 1
    return added


def _skill_of(attribute: UObject) -> str | None:
    for resolver in attribute.ContextResolverChain:
        if resolver is not None and resolver.Class.Name == "SkillAttributeContextResolver":
            parts = [str(n) for n in resolver.AssociatedSkillPathName.PathComponentNames if str(n) != "None"]
            return ".".join(parts) if parts else None
    return None


def _card_lines(key: str, class_name: str) -> int:
    from . import aster  # noqa: PLC0415

    pkg = items.package(aster.PACKAGE)
    worded, seen = 0, set()
    for definition in _definitions(class_name):
        for slot in definition.AttributeSlotEffects:
            attribute = slot.AttributeToModify
            if attribute is None or attribute in seen or ".SkillGradeModifiers." not in attribute._path_name():
                continue
            seen.add(attribute)
            skill = _skill_of(attribute)
            if skill is not None and aster._card_line(pkg, key, attribute, skill):
                worded += 1
    return worded


def attach(key: str, class_id: UObject | None) -> bool:
    """His class mods join his class (idempotent; once the file is loaded and his class registered). Called from
    roster.register and after his file loads, whichever comes last does it."""
    class_name = CLASSES.get(key)
    if class_name is None or class_id is None or key not in _loaded:
        return False
    if key in _attached:
        _pools(class_id, class_name)            # aster may have put its empty pools back: ours again
        append_sublibraries()                   # another hunter's file loaded since: its save lists too
        return True
    definitions, balances, named, added = _patch(class_id, class_name)
    pools = _pools(class_id, class_name)
    holodome = _holodome(class_id, class_name)
    subs = append_sublibraries()
    lines = _card_lines(key, class_name)
    _attached.add(key)
    _log(f"{key}: {definitions} class mods, {balances} balances ({named} given their one class mod), {pools} of 6 "
         f"drop pools, Holodome in {holodome}, {subs} save lists appended, {lines} skill lines, {added} skill slots "
         f"made to add")
    return True


def status() -> list[str]:
    return [f"{key}: {'joined' if key in _attached else 'loaded' if key in _loaded else 'not loaded'}"
            for key in CLASSES]
