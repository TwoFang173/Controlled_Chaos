"""Her four new legendary class mods, and where her legendaries drop (M7; RESEARCH.md §6.5, §6.16).

BL2 gives each class six legendary class mods: "Legendary <class>", three "Legendary <role>" (world drops), the
Slayer of Terramorphous and the Dragon Keep one (the Gold Golem). TPS gave her three: Celestial Baroness (the
class one), Eridian Vanquisher (Terramorphous here) and Chronicler of Elpis (The Warrior here). The four new ones are
proposals, each on one of TPS's own families the way BL2's role legendaries are: BL2's "Legendary Binder" is the
Binder - its stat, its card rows, its three skills - with two more skills (read from the Tubbies' pack, 2026-10-29).
So each of hers is its family's definition with its family's stats and three skills, two skills more, and the
legendary grades of Celestial Baroness's skill slots (up to 0.9.0 all four carried Celestial Baroness's stats - ammo
regeneration, critical hit bonus, freeze chance - and four skills of their own, so all four read alike: the user):
- **Legendary Big Game Hunter**, **Legendary Blue Blood**, **Legendary Mistress**: her world-drop legendary pool,
  beside Celestial Baroness, and with it the Tubby enemies' class-mod list (level 62 and up, as for every class);
- **Legendary Queen**: Dragon Keep's class-mod list, which the Gold Golem drops at its boss-unique odds.
Only skills TPS gave a skill-grade attribute can be raised (25 of hers).

**The two lists a pack added (0.6.8; RESEARCH.md §6.95).** The game fills its class-mod lists itself, at every
character load: for each class identifier, one entry a list, holding the pool that class names for it and weighted
by that class's own drop weight (a present class's mods come about six times as often as an absent one's from an
enemy, and alone when the player is the source). Six of the lists a class names itself (`CommonClassMods` to
`SlayerOfTerramorphousClassMods`: hers came over from TPS, which is why her ordinary class mods always dropped).
Dragon Keep's list and the Tubbies' came with packs, for classes that had shipped: a pack names its pools for a
class on a `DLCLegacyPlayerClassIdentifierDefinition`, which says the class by path, and the game copies
`AsterClassMods` and `LobeliaClassMods` from there onto the class identifier at each load (set on the class
identifier directly they are gone at the next). So her class gets one of those objects (`_pack_pools`), and the game
does the rest: no list is written by the mod, nothing has to be put back after a load, and her entries carry her
own weight. Up to 0.6.7 the mod wrote an entry into Dragon Keep's list itself, a copy of the first one, and with it
that entry's weight, which is Zer0's: Legendary Queen came as his class's mod, never as hers; and the Tubbies' list
had nothing of hers.

Chronicler of Elpis drops from The Warrior: his death spawns raid-boss gear (`Behavior_SpawnItems_16` in his AI
graph); a pool holding only it joins that spawn at CHRONICLER_CHANCE while an Aurelia is playing.

The runtime definitions, balances and name parts sit in their own package with their own sublibraries, appended to the
base game's libraries like her other items (items.py), so they save; the layout keeper keeps their positions.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

import unrealsdk
from mods_base import get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ..core import items, maps
from . import artificer, roster

PACKAGE = "GD_AureliaLegendaries"
TEMPLATE_DEF = "Crocus_ClassMods.A_Item_Baroness.ClassMod_Baroness_Z_CelestialBaroness"
TEMPLATE_BAL = "GD_Crocus_ItemGrades.ClassMods.BalDef_ClassMod_Baroness_05_Legendary"
TEMPLATE_PREFIX = "Crocus_ClassMods.Prefix_Baroness.Prefix_CelestialBaroness"
MATERIALS = "Item_Crocus_ClassMods.Materials.Mati_ClassMod_Baroness_"
TREES = {"Huntress": "Crocus_Baroness_Huntress", "ColdMoney": "Crocus_Baroness_ColdMoney",
         "Servant": "Crocus_Baroness_Servant"}
# A stock class's own pool for each list a pack added: there when the pack is installed, and the pattern for hers.
ASTER_STOCK = "GD_Aster_ItemPools.ClassModPools.Pool_ClassMod_Siren_Aster"
LOBELIA_STOCK = "GD_Lobelia_Itempools.ClassModPools.Pool_ClassMod_Lobelia_Siren"
LEGACY_ID = "LegacyPlayerClassId_Baroness"
WARRIOR_DROP = "GD_FinalBoss.Character.AIDef_FinalBoss.AIBehaviorProviderDefinition_1.Behavior_SpawnItems_16"
CHRONICLER = "GD_Crocus_ItemGrades.ClassMods.BalDef_ClassMod_Baroness_07_ChroniclerOfElpis"
CHRONICLER_CHANCE = 0.1           # about BL2's dedicated boss drops


FAMILIES = "Crocus_ClassMods.A_Item_Baroness.ClassMod_Baroness_"


@dataclass(frozen=True)
class Legendary:
    name: str                     # its object names
    title: str                    # what the card says
    family: str                   # the family it is the legendary of: its stats, card rows, look and three skills
    extra: tuple[str, ...]        # the two skills it raises besides the family's ("Tree.Skill")
    source: str                   # "world" or "golem"


LEGENDARIES = (
    Legendary("LegendaryBigGameHunter", "Legendary Big Game Hunter", "BigGameHunter",
              ("Huntress.WaitForIt", "Huntress.LargeCaliber"), "world"),
    Legendary("LegendaryBlueBlood", "Legendary Blue Blood", "BlueBlood",
              ("ColdMoney.Frostbite", "ColdMoney.WintersVeil"), "world"),
    Legendary("LegendaryMistress", "Legendary Mistress", "Mistress",
              ("Servant.SaveTheQueen", "Servant.KeepYourChinUp"), "world"),
    Legendary("LegendaryQueen", "Legendary Queen", "Queen",
              ("Huntress.Markswoman", "Servant.Duchess"), "golem"),
)

_RF_ROOTSET = 0x4000
_built: dict[str, dict[str, UObject]] = {}
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] legendaries: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> UObject:
    obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET
    return obj


def _make(cls: str, outer: UObject, name: str, template: UObject | None) -> UObject:
    found = _find(cls, f"{outer._path_name()}.{name}")
    if found is None:
        found = (unrealsdk.construct_object(cls, outer, name, 0, template) if template is not None
                 else unrealsdk.construct_object(cls, outer, name))
    return _root(found)


def _init(constant: float) -> WrappedStruct:
    return unrealsdk.make_struct("AttributeInitializationData", BaseValueConstant=constant, BaseValueAttribute=None,
                                 InitializationDefinition=None, BaseValueScaleConstant=1.0)


def _skill_attribute(skill: str) -> UObject | None:
    tree, name = skill.split(".")
    return _find("InventoryAttributeDefinition", f"{TREES[tree]}.SkillGradeModifiers.{name}")


def _definition(pkg: UObject, legendary: Legendary, template: UObject, prefix: UObject) -> UObject | None:
    """Its family's definition, made legendary: the family's stat slots and card rows, the family's three skills and
    `extra`, each on one of Celestial Baroness's (the `template`'s) skill slots, which carry the legendary grades."""
    family = _find("ClassModDefinition", FAMILIES + legendary.family)
    if family is None:
        return None
    definition = _make("ClassModDefinition", pkg, f"ClassMod_Baroness_{legendary.name}", family)
    # copies throughout: never assign an array a list of its own struct elements (they point into it)
    family_slots = [copy.copy(s) for s in family.AttributeSlotEffects]
    attributes = [s.AttributeToModify for s in family_slots if str(s.SlotName).startswith("Skill")]
    attributes += [_skill_attribute(s) for s in legendary.extra]
    if any(a is None for a in attributes):
        return None
    skill_slots = [copy.copy(s) for s in template.AttributeSlotEffects if str(s.SlotName).startswith("Skill")]
    if len(skill_slots) < len(attributes):
        return None
    for entry, attribute in zip(skill_slots, attributes):
        entry.AttributeToModify = attribute
    definition.AttributeSlotEffects = ([s for s in family_slots if not str(s.SlotName).startswith("Skill")]
                                       + skill_slots[:len(attributes)])
    used = {str(s.SlotName) for s in skill_slots[:len(attributes)]}
    # which slots the item switches on: the family's own (its stats) and Celestial Baroness's for the skill slots used;
    # with the family's alone the skill slots stayed off and the item rolled an ordinary specialization (2026-10-29)
    definition.AttributeSlotUpgrades = (
        [copy.copy(u) for u in family.AttributeSlotUpgrades if not str(u.SlotName).startswith("Skill")]
        + [copy.copy(u) for u in template.AttributeSlotUpgrades if str(u.SlotName) in used])
    definition.UIStatList = [copy.copy(e) for e in family.UIStatList]
    # the balance's manufacturer: its legendary specialization (+5 on every skill slot, as BL2's role legendaries
    # roll) is offered only for it, and with the family's (Vladof...) the item rolled an ordinary one
    definition.ManufacturerOverride = template.ManufacturerOverride
    definition.TitleList = list(template.TitleList)        # "Class Mod", as Celestial Baroness's: not the family's
    definition.PrefixList = [prefix]
    material = _find("MaterialInstanceConstant", MATERIALS + legendary.family)
    if material is not None:
        definition.OverrideMaterial = material
    return definition


def build(class_id: UObject | None) -> int:
    """Her four new legendaries (once), registered for saving and put in their pools. Before any save is read."""
    if _built or class_id is None:
        return len(_built)
    template = _find("ClassModDefinition", TEMPLATE_DEF)
    template_bal = _find("ClassModBalanceDefinition", TEMPLATE_BAL)
    template_prefix = _find("ItemNamePartDefinition", TEMPLATE_PREFIX) or _find("Object", TEMPLATE_PREFIX)
    if template is None or template_bal is None or template_prefix is None:
        return 0
    pkg = items.package(PACKAGE)
    for legendary in LEGENDARIES:
        prefix = _make(template_prefix.Class.Name, pkg, f"Prefix_{legendary.name}", template_prefix)
        prefix.PartName = legendary.title
        definition = _definition(pkg, legendary, template, prefix)
        if definition is None:
            _log(f"{legendary.title}: a skill has no grade attribute; left out")
            continue
        balance = _make("ClassModBalanceDefinition", pkg, f"BalDef_ClassMod_Baroness_{legendary.name}", template_bal)
        balance.ClassModDefinitions = [definition]
        balance.InventoryDefinition = definition
        balance.DlcItemSet = None
        balance.PlayerClassId = class_id
        _built[legendary.name] = {"definition": definition, "balance": balance, "prefix": prefix}
    # Her Dragon Keep set is built into the same package and goes into the same sublibraries (one a library, see
    # core/items.py), after her legendaries: nothing an older save holds moves, and the set is saveable too.
    artificer.build(pkg)
    artificer_balance = artificer.balance(pkg, class_id)
    for lib, key, theirs in ((items.LIB_ITEM_TYPES, "definition", artificer.definitions()),
                             (items.LIB_ITEM_PARTS, "prefix", artificer.prefixes()),
                             (items.LIB_BALANCE, "balance", [artificer_balance] if artificer_balance else [])):
        items.append_to_base(lib, pkg, [b[key] for b in _built.values()] + theirs)
    world = _add_to_pool(class_id.LegendaryClassMods, [n for n, b in _built.items() if _source(n) == "world"])
    try:
        packs = _pack_pools(class_id, template_bal, artificer_balance)
    except Exception as ex:  # noqa: BLE001 - her other class mods drop without it
        packs = [f"not named for the packs' lists ({type(ex).__name__}: {ex})"]
    _log(f"{len(_built)} built; {world} in her legendary pool; {', '.join(packs) or 'no pack list to join'}")
    return len(_built)


def _pack_pools(class_id: UObject, celestial: UObject, artificer_balance: UObject | None = None) -> list[str]:
    """Her pools for the lists a pack added, named for her class as a pack names its own for a stock class: on a
    legacy class identifier, which the game reads at every character load (the module's text). A pack that isn't
    installed has no list to join.

    Dragon Keep's list is the slot every class fills with its alignment set, so hers holds the nine Artificers
    (artificer.py); Legendary Queen, which had that slot to itself up to 0.6.8, stays in it as the rare extra at
    `artificer.QUEEN_SHARE`, so a Dragon Keep locker can still give it."""
    world = [b["balance"] for name, b in _built.items() if _source(name) == "world"]
    golem = [b["balance"] for name, b in _built.items() if _source(name) == "golem"]
    aster: list[tuple[UObject, float]] = [(b, artificer.QUEEN_SHARE) for b in golem]
    if artificer_balance is not None:
        aster.insert(0, (artificer_balance, 1.0))
    legacy = _make("DLCLegacyPlayerClassIdentifierDefinition", items.package(PACKAGE), LEGACY_ID, None)
    legacy.AssociatedPlayerClassIdentifierPath = class_id._path_name()
    named = []
    for field, stock_path, pool_name, weighted, label in (
            ("AsterClassMods", ASTER_STOCK, "Pool_ClassMod_Baroness_Aster", aster, "Dragon Keep's list"),
            ("LobeliaClassMods", LOBELIA_STOCK, "Pool_ClassMod_Baroness_Lobelia",
             [(b, 1.0) for b in [celestial, *world]], "the Tubbies' list")):
        stock = _find("ItemPoolDefinition", stock_path)
        if stock is None or not weighted:
            continue
        pool = _weighted_pool(pool_name, weighted)
        pool.MinGameStageRequirement = stock.MinGameStageRequirement    # the level a stock class's own asks for
        setattr(legacy, field, pool)
        named.append(f"{len(weighted)} for {label}")
    return named


def _source(name: str) -> str:
    return next(lg.source for lg in LEGENDARIES if lg.name == name)


def _add_to_pool(pool: UObject | None, names: list[str]) -> int:
    """Her balances into a pool, at the weight its first entry has (Celestial Baroness's in hers). Copies, once."""
    if pool is None:
        return 0
    entries = [copy.copy(e) for e in pool.BalancedItems]
    have = {e.InvBalanceDefinition._path_name() for e in entries if e.InvBalanceDefinition is not None}
    added = 0
    for name in names:
        balance = _built[name]["balance"]
        if balance._path_name() in have:
            continue
        entry = copy.copy(entries[0]) if entries else None
        if entry is None:
            continue
        entry.ItmPoolDefinition = None
        entry.InvBalanceDefinition = balance
        entries.append(entry)
        added += 1
    if added:
        pool.BalancedItems = entries
    return added


def _own_pool(name: str, balances: list[UObject], chance: float = 1.0) -> UObject:
    return _weighted_pool(name, [(b, chance) for b in balances])


def _weighted_pool(name: str, weighted: list[tuple[UObject, float]]) -> UObject:
    """A pool of ours, each balance at its own weight (Dragon Keep's holds the nine Artificers at 1 and Legendary
    Queen at a tenth of that)."""
    pkg = items.package(PACKAGE)
    pool = _make("ItemPoolDefinition", pkg, name, None)
    pool.BalancedItems = [unrealsdk.make_struct("BalancedInventoryData", ItmPoolDefinition=None, InvBalanceDefinition=b,
                                                Probability=_init(chance), bDropOnDeath=True)
                          for b, chance in weighted]
    return pool


def _aurelia_playing() -> bool:
    pc = get_pc()
    return pc is not None and roster.is_ours(getattr(pc, "PlayerClass", None))


def place_boss_drops() -> list[str]:
    """On the map that holds him: Chronicler of Elpis on The Warrior."""
    done = []
    warrior = _find("Behavior_SpawnItems", WARRIOR_DROP)
    chronicler = _find("ClassModBalanceDefinition", CHRONICLER)
    if warrior is not None and chronicler is not None and _aurelia_playing():
        mine = _own_pool("Pool_ClassMod_Baroness_ChroniclerOfElpis", [chronicler])
        entries = [copy.copy(e) for e in warrior.ItemPoolList]
        if not any(e.ItemPool == mine for e in entries):
            entries.append(unrealsdk.make_struct("ItemPoolInfo", ItemPool=mine, PoolProbability=_init(CHRONICLER_CHANCE)))
            warrior.ItemPoolList = entries
            done.append(f"Chronicler of Elpis on The Warrior ({CHRONICLER_CHANCE:.0%})")
    return done


def _own_balances() -> dict[str, UObject]:
    """Each of the mod's own class-mod definitions by path, with the balance that belongs to it: her four
    legendaries one each, her nine Artificers the one balance they share."""
    mine = {b["definition"]._path_name(): b["balance"] for b in _built.values()}
    theirs = artificer.built_balance(items.package(PACKAGE))
    if theirs is not None:
        mine.update({definition._path_name(): theirs for definition in artificer.definitions()})
    return mine


def repair_saved(pc: UObject | None) -> int:
    """A class mod of the mod's own that came out of a save with another balance, or none, gets the one that belongs
    to its definition (RESEARCH.md §6.97).

    How a save names an item is its place in the asset libraries, and a place only means the same thing while the
    libraries are arranged as they were when the save was written. The layout keeper (core/layout.py) sees to that
    per save from 0.4.5 on, but a save written before it, or one whose arrangement changed while another item mod
    came or went, can hold a class mod whose balance reads as another one's or as nothing at all - and the next save
    writes that down for good (three in the dev copy's own test save, all of them from before the keeper: a Blue
    Blood and a Maya Cat with no balance, a Big Game Hunter carrying Mistress's). A balance that didn't resolve is
    worse than wrong: the save writer needs it, so the item can go altogether. For the mod's own class mods the
    definition says which balance belongs to it, so they are put right here, at every map, for whoever holds one."""
    if pc is None:
        return 0
    inventory = pc.GetPawnInventoryManager()
    if inventory is None:
        return 0
    mine = _own_balances()
    if not mine:
        return 0
    things = [thing for thing in inventory.Backpack if thing is not None]
    worn = inventory.ItemChain
    while worn is not None:
        things.append(worn)
        worn = worn.Inventory
    mended = 0
    for thing in things:
        if thing.Class.Name != "WillowClassMod":
            continue
        data = thing.DefinitionData
        definition = data.ItemDefinition
        if definition is None:
            continue
        belongs = mine.get(definition._path_name())
        if belongs is None:
            continue
        fixes = []
        if data.BalanceDefinition != belongs:
            fixes.append(f"balance read as {data.BalanceDefinition.Name if data.BalanceDefinition is not None else 'nothing'}")
            data.BalanceDefinition = belongs
        # The mod's own class mods are unique: one prefix and one title each (the alignment or legendary name, then
        # "Class Mod"). A save whose arrangement drifted can hold the wrong name part or none, and then the card shows
        # only "Class Mod" or another one's name (the balance repair above doesn't touch the name). Reset both from the
        # definition, which carries the one that belongs (RESEARCH.md §6.102).
        prefix = definition.PrefixList[0] if len(definition.PrefixList) == 1 else None
        title = definition.TitleList[0] if len(definition.TitleList) == 1 else None
        if prefix is not None and data.PrefixItemNamePartDefinition != prefix:
            fixes.append("prefix name")
            data.PrefixItemNamePartDefinition = prefix
        if title is not None and data.TitleItemNamePartDefinition != title:
            fixes.append("title name")
            data.TitleItemNamePartDefinition = title
        if not fixes:
            continue
        thing.DefinitionData = data
        mended += 1
        _log(f"{definition.Name}: put right ({', '.join(fixes)})")
    return mended


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    try:
        for line in place_boss_drops():
            if line not in _said:
                _said.add(line)
                _log(line)
    except Exception as ex:  # noqa: BLE001 - drops never break a map load
        _log(f"boss drops not placed: {type(ex).__name__}: {ex}")
    try:
        mended = repair_saved(get_pc())
        if mended:
            _log(f"{mended} class mod(s) of hers came out of the save with the wrong balance, and were put right")
    except Exception as ex:  # noqa: BLE001 - never break a map load over an old save's item
        _log(f"saved class mods not looked at: {type(ex).__name__}: {ex}")


HOOKS = (_on_new_map,)
