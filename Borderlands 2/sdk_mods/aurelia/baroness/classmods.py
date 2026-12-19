"""Her class mods and cosmetics (M7; RESEARCH.md §6.5, §6.16).

Both come from her DLC's always-loaded package, `Crocus_Startup_SF`, converted with tools/tps2bl2.py's "startup"
profile (her class mods, the skill-grade attributes they raise, her 104 customizations with their drop items and
pools, her class identifier's drop tables, her UI movies). This module makes that package work in BL2:

- **TPS's class-mod framework is BL2's under other names.** `GD_Cork_ClassMods.*` and
  `GD_Cork_ItemGrades.ClassMods.BalDef_ClassMod_AllParts` match BL2's `GD_ClassMods.*` / `GD_ItemGrades.*` object for
  object (specialisation, stat and penalty part lists, stat-bonus curves, the title). Her package imports 35 of
  them, so copies of BL2's are built at TPS's paths before it loads, like the cryo objects. The one TPS-only
  name, the Eridian Vanquisher prefix, is BL2's Slayer of Terramorphous prefix renamed.
- **Her items belong to her class and save.** Her balances point at TPS's class id and DLC item set; they are
  pointed at ours, and the DLC item set cleared (a DLC item set makes the save writer drop the item, S3).
  TPS's own asset sublibraries for her items come with the package and are appended to the base game's
  libraries like her other items, so the layout keeper covers them.
- **Drops.** A class's drops hang off its class identifier, in both games: six class-mod pools (common to
  Slayer of Terramorphous) and `CharacterCustomizations`, which maps BL2's shared reward pools
  (`GD_CustomItemPools_MainGame.Rewards.*`) to the class's own cosmetic pools. Our class identifier (a copy of
  Gaige's) gets hers, so she rolls her own class mods and cosmetics instead of Gaige's. TPS names its numbered
  head rewards Head003-Head012 where BL2 has Head1-Head10, so those are renamed in order. Two of TPS's seasonal
  rewards have a BL2 Headhunter twin (SEASONAL: Bloody Harvest, Mercenary Day), keyed to that pack's skin reward;
  the other TPS-only rewards (Snickit, Claptastic Voyage, Manufacturer Unity, Pandoracorn) have no BL2 source and
  are left out ("Unlock all cosmetics" unlocks them).
- **Her customizations** fit her body's slot (ExtraPlayerO), like her defaults.
- **The lines on a class mod's card** ("+5 Avalanche Skill", "Slam Damage") aren't drawn from the item: the game
  looks each attribute up in two lists of presentations its globals name, and a slot whose attribute has none says
  nothing. TPS's Baroness Pack brings its own two lists through its DLC item set, which her items can't carry (S3).
  Up to 0.4.1 they came with her package, unused, and were collected at once: her class mods raised her skills and
  never said which (the user's report, 2026-10-04). Her presentations now go into the game's lists before any save
  is read: an item decides which of its slots have a line when it is made (`_card_lines`; RESEARCH.md §6.40).
- **Another mod may write one of those lists anew**, and hers are gone from it. The Unofficial Community Patch does
  (`set ...ClassModOverridePresentationList Attributes (...)`, executed from the console after the mod's setup): a
  class mod made after that had no line for Freeze Chance, Cryo Damage or Slam Damage, and for Max Health the
  game's own wording, which reads a number as a share: "+149742% Maximum Health". So a card of one of her class mods
  is given her lines for its stats as it is drawn, whatever the lists hold (`own_lines`; RESEARCH.md §6.88).
"""

from __future__ import annotations

import copy
from typing import Any

import unrealsdk
from mods_base import ButtonOption, get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ..core import items
from . import roster

STARTUP_PACKAGE = "Crocus_Startup_SF"
TPS_CLASS_ID = "GD_CrocusPackageDef.PlayerClassId.Baroness"
BALANCE_OUTER = "GD_Crocus_ItemGrades.ClassMods"
DEFINITION_OUTER = "Crocus_ClassMods.A_Item_Baroness"
CUSTOMIZATION_OUTERS = ("GD_AllCustoms_crocus.Baroness", "GD_DefaultCustoms_Crocus.Baroness",
                        "GD_AllCustoms_Marigold.Baroness")      # her Claptastic Voyage looks (tools/herlooks.py)
LOOKS_PACKAGE = "Aurelia_Marigold_SF"                           # their definitions, items and pools, when built
SUBLIBRARY_PACKAGES = ("Crocus_ClassMods", "GD_Crocus_ItemGrades", "GD_Baroness_Items_crocus")

# Her package's imports of TPS's class-mod framework (tools: read from its import table, 2026-10-01).
ALIASES = (
    "GD_Cork_ClassMods.Misc.Att_TeamConstraint", "GD_Cork_ClassMods.Misc.Init_BaseSkillPointCalculation",
    "GD_Cork_ClassMods.Misc.Init_StatBonus_AmmoRegen", "GD_Cork_ClassMods.Misc.Init_StatBonus_Medium",
    "GD_Cork_ClassMods.Misc.Init_StatBonus_Medium_Negative", "GD_Cork_ClassMods.Misc.Init_StatBonus_Strong",
    "GD_Cork_ClassMods.Misc.Init_StatBonus_Weak", "GD_Cork_ClassMods.Misc.Init_StatBonus_Weak_Negative",
    "GD_Cork_ClassMods.Specialization.Spec_AS1", "GD_Cork_ClassMods.Specialization.Spec_AS1_-BS2_CS3",
    "GD_Cork_ClassMods.Specialization.Spec_AS1_BS2", "GD_Cork_ClassMods.Specialization.Spec_AS1_BS2_-CS3",
    "GD_Cork_ClassMods.Specialization.Spec_AS1_BS2_CS3", "GD_Cork_ClassMods.Specialization.Spec_AS1_BS3",
    "GD_Cork_ClassMods.Specialization.Spec_AS2", "GD_Cork_ClassMods.Specialization.Spec_AS2_-BS1_CS3",
    "GD_Cork_ClassMods.Specialization.Spec_AS2_BS1", "GD_Cork_ClassMods.Specialization.Spec_AS2_BS1_-CS3",
    "GD_Cork_ClassMods.Specialization.Spec_AS2_BS1_CS3", "GD_Cork_ClassMods.Specialization.Spec_AS2_BS3",
    "GD_Cork_ClassMods.Specialization.Spec_AS3", "GD_Cork_ClassMods.Specialization.Spec_AS3_-BS1_CS2",
    "GD_Cork_ClassMods.Specialization.Spec_AS3_BS1", "GD_Cork_ClassMods.Specialization.Spec_AS3_BS1_-CS2",
    "GD_Cork_ClassMods.Specialization.Spec_AS3_BS1_CS2", "GD_Cork_ClassMods.Specialization.Spec_AS3_BS2",
    "GD_Cork_ClassMods.Specialization.Spec_Legendary", "GD_Cork_ClassMods.Specialization.Spec_NoSkill",
    "GD_Cork_ClassMods.Specialization.Z_PartsList_SpecializationParts",
    "GD_Cork_ClassMods.StatPenalty.Z_PartsList_StatPenaltyParts",
    "GD_Cork_ClassMods.StatPrimary.Z_PartsList_PrimaryStatParts",
    "GD_Cork_ClassMods.StatPrimary02.Z_PartsList_PrimaryStat02Parts",
    "GD_Cork_ClassMods.Title.Title_ClassMod",
    "GD_Cork_ItemGrades.ClassMods.BalDef_ClassMod_AllParts",
)
# TPS-only: built from BL2's nearest (source, display name).
RENAMED_ALIASES = {
    "GD_Cork_ClassMods.Prefix_Z_Legendary.Prefix_Eridian_Vanquisher":
        ("GD_ClassMods.Prefix_Z_Legendary.Prefix_Z_SlayerOfTerramorphous", "Eridian Vanquisher"),
}
# Stand-in drop mesh, for a definition whose own doesn't load. Hers (`BaronessClassMod_Drop`) does: measured in game
# 2026-10-02, every one of her class mods drops with it (material parent Common_Materials.Items.Master_ClassMod_02).
STAND_IN_CLASS_MOD = "GD_ClassMods.A_Item_Siren.ClassMod_Siren_Binder"
CLASS_MOD_POOLS = ("CommonClassMods", "UncommonClassMods", "RareClassMods", "VeryRareClassMods", "LegendaryClassMods",
                   "SlayerOfTerramorphousClassMods")
# TPS's numbered head rewards -> BL2's (in order; BL2's Head10 stays empty).
REWARDS = "GD_CustomItemPools_MainGame.Rewards"
HEAD_REWARDS = {f"{REWARDS}.Head{tps:03d}": f"{REWARDS}.Head{bl2}"
                for bl2, tps in enumerate((3, 4, 5, 6, 7, 8, 9, 11, 12), start=1)}
# TPS's seasonal rewards that have a BL2 Headhunter twin: her pool -> the pack's skin reward (keyed per class, like
# the main game's). Bloody Harvest is T.K. Baha's Bloody Harvest (Flax); Mercenary Day is How Marcus Saved Mercenary
# Day (Allium, its "Xmas" pools). Without the pack, its reward isn't resident and the entry is skipped.
SEASONAL = {"BloodyHarvest": "GD_CustomItemPools_Flax.Rewards.FlaxSkins",
            "MercenaryDay": "GD_CustomItemPools_allium.Rewards.AlliumXmasSkins"}
# Her customizations' profile unlock entries (see _fit_customizations): TPS's numbers, moved past everyone else's,
# each pack by its own amount (TPS reuses numbers between packs). The same as the BL2 TPS Vault Hunters mod's
# (its core/looks.py), so a profile both have played reads alike.
TPS_PROFILE_INDEXES = (300, 999)
PACK_INDEX_OFFSETS = {"GD_AllCustoms_crocus": 681, "GD_DefaultCustoms_Crocus": 681, "GD_AllCustoms_Marigold": 1100}


def _pack_of(custom: UObject) -> str:
    outer = custom.Outer
    while outer is not None and outer.Outer is not None:
        outer = outer.Outer
    return outer.Name if outer is not None else ""


def tps_index(custom: UObject) -> int:
    """The TPS number a customization of hers came from (her unlock number's move undone)."""
    index, offset = int(custom.ProfileEntryIndex), PACK_INDEX_OFFSETS.get(_pack_of(custom), 0)
    if offset and TPS_PROFILE_INDEXES[0] + offset <= index <= TPS_PROFILE_INDEXES[1] + offset:
        return index - offset
    return index

# Her class mods' card lines: her package's list of presentations -> the list of the game's globals the card reads.
GLOBALS = "GD_Globals.General.Globals"
PRESENTATION_LISTS = (
    ("GD_Crocus_AttributePres._AttributeList.DefaultPresentationList", "DefaultAttributePresentation"),
    ("GD_Crocus_AttributePres._AttributeList.ClassModOverridePresentationList", "ClassModAttributePresentationOverride"),
)
UNLOCK_BIT = 1                     # of an entry's two bits in a profile's unlock mask: unlocked

_RF_ROOTSET = 0x4000
_done: dict[str, bool] = {}


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] class mods: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> UObject:
    obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET
    return obj


def _package(path: str) -> UObject:
    pkg = _find("Package", path)
    if pkg is None:
        outer, _, name = path.rpartition(".")
        pkg = unrealsdk.construct_object("Package", _package(outer) if outer else None, name)
    return _root(pkg)


def _alias(tps_path: str, bl2_path: str, name: str | None = None) -> bool:
    """A copy of BL2's object at TPS's path (once). False if BL2's isn't resident."""
    source = _find("Object", bl2_path)
    if source is None:
        return False
    if _find(source.Class.Name, tps_path) is None:
        outer, _, leaf = tps_path.rpartition(".")
        copy = unrealsdk.construct_object(source.Class, _package(outer), leaf, 0, source)
        if name is not None:
            copy.PartName = name
        _root(copy)
    return True


def _original(obj: UObject | None) -> UObject | None:
    """BL2's own object for one of our TPS-path copies (not the renamed ones), else None."""
    if obj is None:
        return None
    path = obj._path_name()
    if path in RENAMED_ALIASES or not path.startswith(("GD_Cork_ClassMods.", "GD_Cork_ItemGrades.")):
        return None
    return _find(obj.Class.Name,
                 path.replace("GD_Cork_ClassMods", "GD_ClassMods", 1).replace("GD_Cork_ItemGrades", "GD_ItemGrades", 1))


def _repointed_parts(data: Any) -> Any | None:
    """An item slot's weighted parts with our copies swapped for BL2's own (a fresh struct), or None if unchanged."""
    entries = list(data.WeightedParts)
    if not any(_original(e.Part) is not None for e in entries):
        return None
    fresh = []
    for e in entries:
        fields = {"Part": _original(e.Part) or e.Part, "Manufacturers": list(e.Manufacturers)}
        for name in ("MinGameStageIndex", "MaxGameStageIndex", "DefaultWeightIndex", "MinGameStage", "MaxGameStage",
                     "DefaultWeight"):
            if hasattr(e, name):
                fields[name] = getattr(e, name)
        fresh.append(unrealsdk.make_struct(e._type.Name, **fields))     # ItemPartGradeWeightData for item parts
    return unrealsdk.make_struct(data._type.Name, bEnabled=data.bEnabled, WeightedParts=fresh)


ITEM_SLOTS = ("Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Material")


def repoint_aliases() -> int:
    """Her items name BL2's own class-mod parts, not our copies. The copies exist so her package's imports resolve
    when it loads, but they are in no asset library, so a saved item can't name them: an item rolled with one saved
    it as None (measured 2026-10-02: her legendaries lost their Spec_Legendary part and the "Class Mod" title on Save
    & Quit; the stat parts survived only because they come through copied lists that still hold BL2's parts). Run
    after her package loads; idempotent. Returns how many references moved."""
    moved = 0
    for coll in unrealsdk.find_all("ItemPartListCollectionDefinition", exact=False):
        path = coll._path_name()
        if not path.startswith((BALANCE_OUTER, "GD_AureliaLegendaries.", "Crocus_ClassMods.")):
            continue
        for slot in ITEM_SLOTS:
            data = getattr(coll, f"{slot}PartData", None)
            fresh = _repointed_parts(data) if data is not None else None
            if fresh is not None:
                setattr(coll, f"{slot}PartData", fresh)
                moved += 1
    for plist in unrealsdk.find_all("ItemPartListDefinition", exact=False):
        if not plist._path_name().startswith(("Crocus_ClassMods.", "GD_Crocus_ItemGrades.")):
            continue
        entries = list(plist.WeightedParts)
        if any(_original(e.Part) is not None for e in entries):
            fresh = _repointed_parts(unrealsdk.make_struct("ItemCustomPartTypeData", bEnabled=True,
                                                           WeightedParts=[copy.copy(e) for e in entries]))
            plist.WeightedParts = list(fresh.WeightedParts)
            moved += 1
    for definition in [*_children("ClassModDefinition", DEFINITION_OUTER),
                       *_children("ClassModDefinition", "GD_AureliaLegendaries")]:
        for field in ("TitleList", "PrefixList"):
            names = list(getattr(definition, field))
            if any(_original(n) is not None for n in names):
                setattr(definition, field, [_original(n) or n for n in names])
                moved += 1
        for slot in ITEM_SLOTS:
            field = f"{slot}Parts"
            plist = getattr(definition, field, None)
            if _original(plist) is not None:
                setattr(definition, field, _original(plist))
                moved += 1
    for balance in [*_children("ClassModBalanceDefinition", BALANCE_OUTER),
                    *_children("ClassModBalanceDefinition", "GD_AureliaLegendaries")]:
        if _original(balance.BaseDefinition) is not None:
            balance.BaseDefinition = _original(balance.BaseDefinition)
            moved += 1
    return moved


def ensure_aliases() -> int:
    """TPS's class-mod framework at TPS's paths, from BL2's. Before her startup package loads."""
    missing = [p for p in ALIASES
               if not _alias(p, p.replace("GD_Cork_ClassMods", "GD_ClassMods", 1).replace("GD_Cork_ItemGrades", "GD_ItemGrades", 1))]
    missing += [p for p, (src, name) in RENAMED_ALIASES.items() if not _alias(p, src, name)]
    if missing:
        _log(f"no BL2 source for {missing}")
    return len(ALIASES) + len(RENAMED_ALIASES) - len(missing)


def load_startup() -> bool:
    """Her converted DLC startup package, loaded once (it must be in the game's cooked folder)."""
    if _find("ClassModBalanceDefinition", f"{BALANCE_OUTER}.BalDef_ClassMod_Baroness") is not None:
        return True
    try:
        unrealsdk.load_package(STARTUP_PACKAGE)
    except Exception as ex:  # noqa: BLE001 - not built/installed yet: her class mods and cosmetics are off
        _log(f"{STARTUP_PACKAGE} isn't installed ({type(ex).__name__}); no class mods or cosmetics")
        return False
    _load_looks()
    return _find("ClassModBalanceDefinition", f"{BALANCE_OUTER}.BalDef_ClassMod_Baroness") is not None


def _children(cls: str, outer: str) -> list[UObject]:
    return [o for o in unrealsdk.find_all(cls, exact=False) if o._path_name().startswith(outer + ".")]


def _patch_items(class_id: UObject) -> int:
    for balance in _children("ClassModBalanceDefinition", BALANCE_OUTER):
        balance.DlcItemSet = None                          # a DLC item set makes the save writer drop it (S3)
        balance.PlayerClassId = class_id
        _root(balance)
    definitions = _children("ClassModDefinition", DEFINITION_OUTER)
    stand_in = _find("ClassModDefinition", STAND_IN_CLASS_MOD)
    for definition in definitions:
        definition.RequiredPlayerClass = class_id
        if definition.NonCompositeSkeletalMesh is None and stand_in is not None:
            definition.NonCompositeSkeletalMesh = stand_in.NonCompositeSkeletalMesh
            if definition.OverrideMaterial is None:
                definition.OverrideMaterial = stand_in.OverrideMaterial
        _root(definition)
    return len(definitions)


def _append_sublibraries() -> int:
    """TPS's own sublibraries for her items, appended to the base game's matching libraries."""
    manager = items._manager()
    if manager is None:
        return 0
    base = next((s for s in manager.RuntimeAssetLibraries if s.Id == 0), None)
    configs = list(manager.LibraryConfigs)
    count = 0
    for sub in unrealsdk.find_all("PackageAssetSublibrary", exact=False):
        top = sub._path_name().split(".")[0]
        if top not in SUBLIBRARY_PACKAGES or base is None:
            continue
        index = next((i for i, c in enumerate(configs) if c.LibraryType == sub.LibraryType), None)
        if index is None:
            continue
        sub.CachedPackageName = top                         # the encoder matches sublibraries by package name
        if items._append(base.Libraries[index], _root(sub)):
            count += 1
    return count


def _drop_tables(class_id: UObject) -> int:
    """Our class identifier's class-mod pools and cosmetic rewards, from TPS's identifier.

    A cosmetic entry pairs a reward pool's key with the class's own pool; the reward's path is editor-only data
    that doesn't load (measured in game 2026-10-01). TPS numbers its reward pools differently from BL2 (its
    BanditCommon is 9, BL2's 300), so keys aren't copied. Each of her pools is named after the reward it answers
    (`GD_CustomItemPools_crocus.Baroness.BanditCommon` for `Rewards.BanditCommon`, all 84), which gives the
    reward's path; TPS's heads move onto BL2's (HEAD_REWARDS); BL2's reward pool object gives the key."""
    tps = _find("PlayerClassIdentifierDefinition", TPS_CLASS_ID)
    if tps is None:
        return 0
    for field in CLASS_MOD_POOLS:
        setattr(class_id, field, getattr(tps, field))
    entries = []
    for entry in tps.CharacterCustomizations:
        pool = entry.CustomizationItemPool
        if pool is None:
            continue
        path = SEASONAL.get(pool.Name) or HEAD_REWARDS.get(f"{REWARDS}.{pool.Name}", f"{REWARDS}.{pool.Name}")
        reward = _find("KeyedItemPoolDefinition", path)
        if reward is None:
            continue                                        # TPS-only reward sources (Snickit, Claptastic Voyage...)
        entries.append(unrealsdk.make_struct("CustomizationItemData", ItemPoolKey=reward.Key, CustomizationItemPool=pool))
    class_id.CharacterCustomizations = entries
    return len(entries)


HIGH_DEF = "Crocus_ClassMods.A_Item_Baroness.ClassMod_Baroness_HighDef"
HIGH_DEF_BALANCES = tuple(f"GD_Crocus_ItemGrades.ClassMods.BalDef_Pet_ClassMod_Baroness_{grade}"
                          for grade in ("01_Common", "02_Uncommon", "03_Rare", "04_VeryRare"))
HIGH_DEF_SHARE = 0.1        # one family of eleven: her ordinary balance picks among ten families


def _high_def(class_id: UObject) -> int:
    """High Definition drops: its balances join her common to very rare pools as an eleventh family.

    TPS keeps it on balances of its own (`BalDef_Pet_ClassMod_Baroness_0N`, beside Chronicler of Elpis) that no pool
    of BL2's names, so it never dropped, Grendel's rare class-mod reward included (the user, 2026-10-29: level 80 and
    never seen). Chronicler of Elpis comes off those balances (it is The Warrior's drop: legendaries.py), and each
    joins the pool of its grade at a tenth of the pool's own entry. Idempotent; returns how many pools hold it."""
    high_def = _find("ClassModDefinition", HIGH_DEF)
    if high_def is None:
        return 0
    joined = 0
    for field, balance_path in zip(CLASS_MOD_POOLS, HIGH_DEF_BALANCES):
        balance = _find("ClassModBalanceDefinition", balance_path)
        pool = getattr(class_id, field, None)
        if balance is None or pool is None:
            continue
        if [d for d in balance.ClassModDefinitions if d is not None] != [high_def]:
            balance.ClassModDefinitions = [high_def]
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
        weight.BaseValueScaleConstant = float(weight.BaseValueScaleConstant) * HIGH_DEF_SHARE
        entry.Probability = weight
        pool.BalancedItems = [*entries, entry]
        joined += 1
    return joined


def _load_looks() -> None:
    """Her Claptastic Voyage looks' definitions, when built (only with that DLC: tools/herlooks.py)."""
    from pathlib import Path  # noqa: PLC0415

    if (Path.cwd().parents[1] / "WillowGame" / "CookedPCConsole" / f"{LOOKS_PACKAGE}.upk").is_file():
        unrealsdk.load_package(LOOKS_PACKAGE)


def _fit_customizations() -> int:
    """Her customizations fit her body's slot, unlock through their own profile entries, and count as owned.

    A customization's unlock is two bits in profile setting 300 (`ProfileEntryID`), at its `ProfileEntryIndex`; the
    low bit is "unlocked" (measured 2026-10-02 against the game's own answers: 77 of 77). Setting 300 holds 1001
    bytes, about 4,000 entries. TPS numbered hers 519-595, which BL2's own customizations already use (Gaige's heads,
    the Sandskiff's skins...): unlocking one of hers would unlock theirs, and theirs showed hers unlocked. They move
    to TPS's number + 681 (1200-1283; the Claptastic Voyage's 759-848 + 1100: PACK_INDEX_OFFSETS): past BL2's 887 and Doppelganger's 900-1028, and fixed, since a
    profile keeps its unlocks by number. Index -1 is always unlocked: her defaults, and what TPS gave everyone (two
    heads and the 18 F/G/H colour skins). Her defaults named TPS's DLC customization set, which BL2 doesn't license,
    so its menus listed them as unauthorized: they drop it, as the rest do. Of her seven TPS seasonal ones (596-602),
    Bloody Harvest and Mercenary Day drop from BL2's Headhunter twins (SEASONAL); the other five have no BL2 source
    and stay locked until "Unlock all cosmetics" is pressed."""
    usage = unrealsdk.find_class(roster.OWN_USAGE.split(".")[-1])
    fitted = 0
    for outer in CUSTOMIZATION_OUTERS:
        for custom in _children("CustomizationDefinition", outer):
            if list(custom.UsageFlags) != [usage]:
                custom.UsageFlags = [usage]
            index = int(custom.ProfileEntryIndex)
            offset = PACK_INDEX_OFFSETS.get(_pack_of(custom), 0)
            if offset and TPS_PROFILE_INDEXES[0] <= index <= TPS_PROFILE_INDEXES[1]:
                custom.ProfileEntryIndex = index + offset
            custom.DlcCustomizationSetDef = None
            _root(custom)       # nothing else references the always-unlocked ones: the next GC freed 27 of them
            fitted += 1
    return fitted


ROUND_DOWN = 2          # EAttributeInitializationRounding.ATTRROUNDING_IntFloor: how BL2 words its own skills' lines


def floor_skill_numbers() -> int:
    """Every skill line on a class mod's card rounds down, as the skill tree counts it: BL2's own 92 skill
    presentations do (IntFloor), TPS's round to the nearest (IntRound), so a purple's "-" slot (3.66 grades: the
    shared specialization parts) read "+4" on its card and gave 3 in the skill tree, as it did in TPS (the user,
    2026-10-29: "purple coms all show 5/4/4 ... that only boost 5/4/3"). The rounding is read as the card is drawn.
    Idempotent; returns how many were changed."""
    globals_def = _find("GlobalsDefinition", GLOBALS)
    changed = 0
    for _path, field in PRESENTATION_LISTS:
        theirs = getattr(globals_def, field, None) if globals_def is not None else None
        for presentation in (theirs.Attributes if theirs is not None else ()):
            attribute = presentation.Attribute if presentation is not None else None
            if attribute is not None and ".SkillGradeModifiers." in attribute._path_name()                     and int(presentation.RoundingMode) != ROUND_DOWN:
                presentation.RoundingMode = ROUND_DOWN
                changed += 1
    return changed


def _card_lines() -> int:
    """Her presentations into the lists the game's cards read (see the module notes); idempotent. An attribute the
    game's list already words keeps the game's wording (the card takes the first it finds; her Max Health). Rooted:
    nothing else references her lists or what is in them. Returns how many are in the game's lists."""
    globals_def = _find("GlobalsDefinition", GLOBALS)
    count = 0
    for path, field in PRESENTATION_LISTS:
        hers = _find("AttributePresentationListDefinition", path)
        theirs = getattr(globals_def, field, None) if globals_def is not None else None
        if hers is None or theirs is None:
            continue
        _root(hers)
        entries = list(theirs.Attributes)
        worded = [e.Attribute for e in entries if e is not None and e.Attribute is not None]
        fresh = []
        for presentation in hers.Attributes:
            if presentation is None:
                continue
            _root(presentation)
            if presentation in entries:
                count += 1
            elif presentation.Attribute is not None and presentation.Attribute not in worded:
                fresh.append(presentation)
        if fresh:
            theirs.Attributes = entries + fresh
            count += len(fresh)
    return count


# A card's stat lines (the rows under the class requirement) are the item's `UIStatModifiers`: one for each entry of
# its definition's `UIStatList`, each with the presentation the game's lists gave that entry's attribute when the item
# was made (none: no row, but the number is kept). The lists are the game's, and anyone's to write: see the module
# notes. Her class mods' own lines for their own attributes don't depend on them.
HER_CLASS_MODS = ("Crocus_ClassMods.", "GD_AureliaLegendaries.")        # where her class mods' definitions are
_own_lines: dict[UObject, UObject] = {}             # an attribute -> her line for it on a class mod's card


def _her_lines() -> dict[UObject, UObject]:
    if not _own_lines:
        hers = _find("AttributePresentationListDefinition", PRESENTATION_LISTS[1][0])
        for presentation in (hers.Attributes if hers is not None else ()):
            if presentation is not None and presentation.Attribute is not None:
                _own_lines[presentation.Attribute] = presentation
    return _own_lines


def own_lines(item: Any) -> int:
    """A class mod of hers says her lines for the stats she has a line for (Freeze Chance, Cryo Damage, Slam Damage,
    Max Health, Ammo Regen, Sniper Rifle Max Ammo), whatever it found in the game's lists when it was made. Any other
    item, and any other stat, is left as it is. Returns how many of its lines changed."""
    definition = item.DefinitionData.ItemDefinition
    if definition is None or not definition._path_name().startswith(HER_CLASS_MODS):
        return 0
    lines = _her_lines()
    listed = definition.UIStatList
    stats = item.UIStatModifiers
    in_step = len(stats) == len(listed)
    changed = 0
    for index, stat in enumerate(stats):
        entry = index if in_step else int(stat.DefinitionIndex)
        mine = lines.get(listed[entry].Attribute) if 0 <= entry < len(listed) else None
        if mine is not None and stat.AttributePresentation != mine:
            stat.AttributePresentation = mine           # an array's element is read in place: this lands in it
            changed += 1
    return changed


@hook("WillowGame.ItemCardGFxObject:SetItemCardEx", Type.PRE)
def _card_begins(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A card is about to read its item's lines (and those of the item it is compared with)."""
    for item in (args.InventoryItem, args.CompareAgainstInventoryItem):
        if item is None or item.Class.Name != "WillowClassMod":
            continue
        try:
            own_lines(item)
        except Exception as ex:  # noqa: BLE001 - a card's wording never breaks the card
            if "own lines" not in _done:
                _done["own lines"] = True
                _log(f"a class mod's card keeps the game's lines: {type(ex).__name__}: {ex}")


def register(class_id: UObject | None) -> bool:
    """Idempotent. Before any save is read (roster.register), after the roster objects exist."""
    if class_id is None:
        return False
    if not _done.get("aliases"):
        _done["aliases"] = ensure_aliases() > 0
    if not load_startup():
        return False
    mods = _patch_items(class_id)
    repointed = repoint_aliases()
    added = _append_sublibraries()
    rewards = _drop_tables(class_id)
    high_def = _high_def(class_id)
    fitted = _fit_customizations()
    lines = _card_lines()
    floored = floor_skill_numbers()
    if not _done.get("logged"):
        _done["logged"] = True
        _log(f"{mods} class mods, {repointed} part references moved to BL2's own, {added} sublibraries appended, "
             f"{rewards} cosmetic rewards, {fitted} customizations, {lines} card lines, "
             f"{floored} skill lines rounding down, High Definition in {high_def} pools")
    return True


# ---------------------------------------------------------------- unlock all cosmetics
def locked_cosmetics(pc: Any) -> list[tuple[UObject, int, int, int]]:
    """Her heads and skins this player hasn't unlocked: (customization, its profile setting, the byte of that
    setting's mask, the bit). A customization's unlock is two bits of a profile setting (300 for hers) at its
    `ProfileEntryIndex`, the lower of them "unlocked" (see _fit_customizations).

    On the main menu the game hasn't read the profile's unlocks yet (no masks): they are read first, or every one of
    hers looked unlocked and the button said so (2026-10-28: 67 of 84 were locked)."""
    if not bool(pc.bCustomizationUnlocksInitialized) or len(pc.CustomizationUnlocks) == 0:
        pc.ReadCustomizationUnlocksFromProfile()
    masks = {int(entry.ProductID): [int(b) for b in entry.UnlockedMask] for entry in pc.CustomizationUnlocks}
    out = []
    for outer in CUSTOMIZATION_OUTERS:
        for custom in _children("CustomizationDefinition", outer):
            index = int(custom.ProfileEntryIndex)
            mask = masks.get(int(custom.ProfileEntryID))
            byte, bit = (2 * index) // 8, (2 * index) % 8
            if index >= 0 and mask is not None and byte < len(mask) and not mask[byte] >> bit & UNLOCK_BIT:
                out.append((custom, int(custom.ProfileEntryID), byte, bit))
    return out


def unlock_all(pc: Any) -> int:
    """Unlock every head and skin of hers in this player's profile, as finding each one does: its unlock bit, in the
    controller's copy of the profile's unlock masks, which the game then writes into the profile. Returns how many
    were locked."""
    locked = locked_cosmetics(pc)
    if not locked:
        return 0
    entries = list(pc.CustomizationUnlocks)
    for entry in entries:
        mine = [(byte, bit) for _custom, product, byte, bit in locked if product == int(entry.ProductID)]
        if mine:
            mask = [int(b) for b in entry.UnlockedMask]
            for byte, bit in mine:
                mask[byte] |= UNLOCK_BIT << bit
            entry.UnlockedMask = mask
    pc.CustomizationUnlocks = entries
    pc.WriteCustomizationUnlocksToProfile()
    pc.WriteProfile(False)                 # the profile to disk now, without the game's saving dialog
    return len(locked)


def _say(message: str) -> None:
    _log(message)
    try:
        from ui_utils import TrainingBox  # noqa: PLC0415 - the menu's own dependency
        TrainingBox(title="Aurelia", message=message).show()
    except Exception as ex:  # noqa: BLE001 - the log line above is the fallback
        _log(f"notice not shown ({type(ex).__name__}: {ex})")


def _unlock_pressed(_button: ButtonOption) -> None:
    pc = get_pc()
    if pc is None:
        return
    try:
        count = len(locked_cosmetics(pc))
    except Exception as ex:  # noqa: BLE001 - her package isn't loaded, or the profile isn't read yet
        _say(f"Her cosmetics can't be unlocked right now ({type(ex).__name__}).")
        return
    if count == 0 and (len(pc.CustomizationUnlocks) == 0
                       or not any(_children("CustomizationDefinition", o) for o in CUSTOMIZATION_OUTERS)):
        _say("Her cosmetics can't be read right now. Try again in game, playing any character.")
        return
    if count == 0:
        _say("Every head and skin of Aurelia's is already unlocked in your profile.")
        return
    try:
        from ui_utils import OptionBox, OptionBoxButton  # noqa: PLC0415 - the menu's own dependency
    except ImportError:
        _say(f"{unlock_all(pc)} of Aurelia's heads and skins are now unlocked in your profile.")
        return
    unlock = OptionBoxButton("Unlock them")

    def chosen(_box: Any, button: Any) -> None:
        if button is unlock:
            _say(f"{unlock_all(pc)} of Aurelia's heads and skins are now unlocked in your profile.")

    OptionBox(title="Unlock all of Aurelia's cosmetics?",
              message=f"{count} of her heads and skins are locked. This unlocks them in your profile, for every "
                      "character of hers, and stays: it can't be undone from here.",
              buttons=[unlock, OptionBoxButton("Cancel")], on_select=chosen).show()


# One press, and done (0.4.2). Up to 0.4.1 this was a switch that listed the locked ones in Quick Change while it was
# on, and wrote nothing.
unlock_all_option = ButtonOption(
    "Unlock all cosmetics", on_press=_unlock_pressed,
    description="Unlocks every head and skin of Aurelia's in your profile, for good. It asks first.")

HOOKS = (_card_begins,)
OPTIONS = (unlock_all_option,)
