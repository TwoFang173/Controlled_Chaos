"""The Pre-Sequel hunters' Dragon Keep class mods: nine alignment class mods each (the user approved the draft,
docs/aster-class-mods-draft.md, 2026-10-22: "Build them all"). Aurelia's own set, the Artificer, is
modules/baroness/artificer.py; this is the same thing for the five from-scratch hunters.

What a Dragon Keep ("Aster") set is, as Borderlands 2 makes its own (read from Aster_Startup_SF for the Artificer,
Aurelia RESEARCH 6.97): nine class mods "<Lawful/Neutral/Chaotic> <Good/Neutral/Evil> <Line>" that raise the SAME
three skills, and differ in two stat slots on a 3x3 grid (good/neutral/evil picks the first, lawful/neutral/chaotic
the second); the uneven skill boost is the random specialization part every class mod rolls. One balance holds the
nine, on the game's generic `BalDef_ClassMod_AllParts`; the class's Dragon Keep pool holds the balance, named for the
class on a legacy class identifier (`AsterClassMods`), and the game puts it on Dragon Keep's class-mod list
(`Pool_ClassMod_00_Aster`: its lockers, cash chests, Butt Stallion, the Gold Golem) at the class's own weight at every
character load.

Built here:
- **The template** is Borderlands 2's own Lawful Good Cleric (Maya's): two stat slots, three skill slots, the card's
  stat rows. The hunters have no class mods of their own to start from.
- **The stats** copy a stock class mod's slot for the same attribute (its modifier type, size and per-grade step),
  so each bonus is as big as the game's own; recoil and elemental chance, which no stock class mod has, copy the
  nearest one's (spread, a status chance) with the attribute swapped.
- **The skills**: a class mod raises a skill through an inventory attribute that names the skill by path. The
  converted hunters carry such attributes only for skills TPS content happened to reference, so the rest are made
  here, fresh (never a template copy: its resolvers would be shared with the original's).
- **Saving**: every hunter's nine, their name parts and balance sit in one package, appended to the item libraries
  ONCE, in a fixed order, at the setup's last phase (after every other content's): a save names an item by its place,
  so the places never move - all five sets are built and appended even when a hunter isn't ticked; his class and his
  Dragon Keep pool are joined only when he is registered (`attach`).
- **Getting on Dragon Keep's list**: the game lists a class on its class-mod lists, Dragon Keep's too, only when
  the class's six ordinary class-mod fields name a pool (read 2026-10-22: with them empty, as 0.1.2 left them, the
  hunters were on none of the eight lists, their legacy identifiers notwithstanding). Each hunter's six name an
  empty pool of his: a roll never comes out empty on it (the game skips an entry that yields nothing).
- **Co-op**: like the mod's other run-time items in BL2TPS, these have no network places yet.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject

from . import items

PACKAGE = "GD_BL2TPS_Aster"
TEMPLATE_DEF = "GD_Aster_ClassMods.A_Item_Siren.ClassMod_Siren_Cleric_LG"
TEMPLATE_PREFIX = "GD_Aster_ClassMods.Prefix_Siren.Prefix_Cleric_00_LG"
BASE_BAL = "GD_ItemGrades.ClassMods.BalDef_ClassMod_AllParts"
WORLD_FIELDS = ("CommonClassMods", "UncommonClassMods", "RareClassMods", "VeryRareClassMods", "LegendaryClassMods",
                "SlayerOfTerramorphousClassMods")
ASTER_STOCK = "GD_Aster_ItemPools.ClassModPools.Pool_ClassMod_Siren_Aster"     # a stock class's own Dragon Keep pool
STAT_SOURCES = ("GD_ClassMods", "GD_Tulip_ClassMods", "GD_Lilac_ClassMods", "GD_Aster_ClassMods")
WORDS = {"L": "Lawful", "N": "Neutral", "C": "Chaotic", "G": "Good", "E": "Evil"}
ALIGNMENTS = ("", "LG", "LN", "LE", "NG", "NE", "CG", "CN", "CE")   # "" is True Neutral, as the game words it

# Attributes no stock class mod raises, and the stock one whose slot they copy (sign, size and step).
SWAPS = {"D_Attributes.Weapon.WeaponPerShotAccuracyImpulse": "D_Attributes.AccuracyResourcePool.AccuracyMinValue",
         "D_Attributes.Weapon.WeaponStatusEffectChanceModifier":
             "D_Attributes.StatusEffectModifiers.InstigatedCorrosiveStatusChanceModifier"}

SHIELD = "D_Attributes.ShieldResourcePool.ShieldMaxValue"
HEALTH = "D_Attributes.HealthResourcePool.HealthMaxValue_Player"
GUN_DAMAGE = "D_Attributes.Weapon.WeaponDamage"
RECOIL = "D_Attributes.Weapon.WeaponPerShotAccuracyImpulse"
RELOAD = "D_Attributes.Weapon.WeaponReloadSpeed"
FIRE_RATE = "D_Attributes.Weapon.WeaponFireInterval"
MAGAZINE = "D_Attributes.Weapon.WeaponClipSize"
CRIT = "D_Attributes.GameplayAttributes.PlayerCriticalHitBonus"
ACCURACY = "D_Attributes.AccuracyResourcePool.AccuracyMinValue"
MELEE = "D_Attributes.DamageSourceModifiers.InstigatedMeleeDamageModifier"
ELEMENTAL_CHANCE = "D_Attributes.Weapon.WeaponStatusEffectChanceModifier"
SHIELD_RECHARGE = "D_Attributes.ShieldResourcePool.ShieldOnIdleRegenerationRate"
GRENADE = "D_Attributes.DamageSourceModifiers.InstigatedGrenadeDamageModifier"
COOLDOWN = "D_Attributes.ActiveSkillCooldownResource.ActiveSkillCooldownConsumptionRate"


@dataclass(frozen=True)
class AsterSet:
    key: str                             # the hunter's module key
    line: str                            # the D&D class the nine are named for
    skills: tuple[str, str, str]         # skill definitions' paths, one from each tree
    moral: tuple[str, str, str]          # Good / Neutral / Evil: the first stat
    lawful: tuple[str, str, str]         # Lawful / Neutral / Chaotic: the second


# The approved draft (docs/aster-class-mods-draft.md). The order is the save order: only ever add at the end.
SETS = (
    AsterSet("wilhelm", "Fighter", ("GD_Enforcer_Skills.HunterKiller.FireSupport",
                                    "GD_Enforcer_Skills.CyberCommando.WelcomeToTheGunShow",
                                    "GD_Enforcer_Skills.Dreadnought.HardToKill"),
             (SHIELD, HEALTH, GUN_DAMAGE), (RECOIL, RELOAD, FIRE_RATE)),
    AsterSet("nisha", "Gunslinger", ("GD_Lawbringer_Skills.Order.LAW", "GD_Lawbringer_Skills.FanTheHammer.MagnificentSix",
                                     "GD_Lawbringer_Skills.Riflewoman.BonaFideGrit"),
             (HEALTH, MAGAZINE, CRIT), (ACCURACY, RELOAD, MELEE)),
    AsterSet("athena", "Paladin", ("GD_Gladiator_Skills.Phalanx.Stalwart", "GD_Gladiator_Skills.Xiphos.Gun-kata",
                                   "GD_Gladiator_Skills.CeraunicStorm.GatheringTempest"),
             (SHIELD, HEALTH, MELEE), (MAGAZINE, RELOAD, ELEMENTAL_CHANCE)),
    AsterSet("fragtrap", "Bard", ("GD_Prototype_Skills.Boomtrap.LoadNSplode",
                                  "GD_Prototype_Skills.ILoveYouGuys.ManiacalLaughter",
                                  "GD_Prototype_Skills.Fragmented.DeathMachine"),
             (SHIELD_RECHARGE, MAGAZINE, GRENADE), (ACCURACY, RELOAD, FIRE_RATE)),
    AsterSet("jack", "Warlock", ("Quince_Doppel_Hero.Skills.HeroPose", "Quince_Doppel_GreaterGood.Skills.Synergy",
                                 "Quince_Doppel_FreeEnterprise.Skills.TaxationofTradeRoutes"),
             (SHIELD, COOLDOWN, GUN_DAMAGE), (CRIT, RELOAD, FIRE_RATE)),
)

_RF_ROOTSET = 0x4000
_built: dict[str, dict[str, Any]] = {}          # key -> {"definitions": [...], "prefixes": [...], "balance": ...}
_attached: set[str] = set()
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] dragon keep class mods: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _make(cls: str, outer: UObject, name: str, template: UObject | None = None) -> UObject:
    found = _find(cls, f"{outer._path_name()}.{name}")
    if found is None:
        found = (unrealsdk.construct_object(cls, outer, name, 0, template) if template is not None
                 else unrealsdk.construct_object(cls, outer, name))
    found.ObjectFlags = int(found.ObjectFlags) | _RF_ROOTSET
    return found


def title(line: str, suffix: str) -> str:
    """What the card says: "True Neutral Paladin", "Lawful Good Paladin", ..."""
    if not suffix:
        return f"True Neutral {line}"
    return f"{WORDS[suffix[0]]} {WORDS[suffix[1]]} {line}"


# ---------------------------------------------------------------- stats: the game's own slots for each attribute
def _stock_stats() -> dict[str, tuple[Any, Any]]:
    """attribute path -> (a stock class mod's slot that raises it, that class mod's card row for it, or None)."""
    out: dict[str, tuple[Any, Any]] = {}
    for definition in unrealsdk.find_all("ClassModDefinition", exact=False):
        path = definition._path_name()
        if definition.Name.startswith("Default__") or not path.startswith(STAT_SOURCES):
            continue
        rows = {r.Attribute._path_name(): r for r in definition.UIStatList if r.Attribute is not None}
        for slot in definition.AttributeSlotEffects:
            attribute = slot.AttributeToModify
            if attribute is None or not str(slot.SlotName).startswith("PrimaryStatBonus"):
                continue
            key = attribute._path_name()
            if key not in out or (out[key][1] is None and key in rows):
                out[key] = (slot, rows.get(key))
    return out


def _stat_slot(stock: dict[str, tuple[Any, Any]], attribute_path: str, slot_name: str) -> tuple[Any, Any] | None:
    donor = SWAPS.get(attribute_path, attribute_path)
    if donor not in stock:
        return None
    slot, row = stock[donor]
    attribute = _find("AttributeDefinition", attribute_path)
    if attribute is None:
        return None
    entry = copy.copy(slot)
    entry.SlotName = slot_name
    entry.AttributeToModify = attribute
    entry.BaseModifierValue = copy.copy(slot.BaseModifierValue)
    entry.PerGradeUpgrade = copy.copy(slot.PerGradeUpgrade)
    return entry, row


# ---------------------------------------------------------------- skills: an attribute naming the skill by path
def _existing_skill_attributes() -> tuple[dict[str, UObject], Any]:
    """(skill path -> an inventory attribute that raises it: TPS's own, where a converted file carries one; and a
    skill path struct to copy for new ones, or None)."""
    out: dict[str, UObject] = {}
    template = None
    for attribute in unrealsdk.find_all("InventoryAttributeDefinition", exact=False):
        if attribute.Name.startswith("Default__"):
            continue
        for resolver in attribute.ContextResolverChain:
            if resolver is not None and resolver.Class.Name == "SkillAttributeContextResolver":
                parts = [str(n) for n in resolver.AssociatedSkillPathName.PathComponentNames if str(n) != "None"]
                if parts:
                    out.setdefault(".".join(parts), attribute)
                    template = template if template is not None else resolver.AssociatedSkillPathName
    return out, template


def _skill_attribute(pkg: UObject, key: str, skill_path: str, existing: dict[str, UObject],
                     path_template: Any) -> UObject:
    if skill_path in existing:
        return existing[skill_path]
    leaf = skill_path.rpartition(".")[2].replace("-", "_")
    attribute = _make("InventoryAttributeDefinition", pkg, f"Att_{key.capitalize()}_{leaf}")
    attribute.AttributeDataType = 1
    controller = _make("PlayerControllerAttributeContextResolver", attribute, "PlayerControllerAttributeContextResolver_0")
    skill = _make("SkillAttributeContextResolver", attribute, "SkillAttributeContextResolver_0")
    names = skill_path.split(".")
    path = copy.copy(path_template)
    slots = len(path.PathComponentNames)
    path.PathComponentNames = tuple(["None"] * (slots - len(names)) + names)
    path.IsSubobjectMask = 0
    skill.AssociatedSkillPathName = path
    grade = _make("ObjectPropertyAttributeValueResolver", attribute, "ObjectPropertyAttributeValueResolver_0")
    grade.PropertyName = "Grade"
    attribute.ContextResolverChain = [controller, skill]
    attribute.ValueResolverChain = [grade]
    return attribute


# ---------------------------------------------------------------- the sets
GLOBALS = "GD_Globals.General.Globals"
ROUND_DOWN = 2          # EAttributeInitializationRounding.ATTRROUNDING_IntFloor: as BL2 words its own skills' lines


def _card_line(pkg: UObject, key: str, attribute: UObject, skill_path: str) -> bool:
    """The "+5 Gun Kata Skill" line on a card: a presentation for the skill's attribute in the game's list.

    A class mod's skill line isn't drawn from the item: the game looks its attribute up in the list of presentations
    its globals name, and an attribute with none says nothing (Aurelia's RESEARCH 6.40). The hunters' skill attributes
    had none, so their Dragon Keep class mods raised their skills and every card was blank (read 2026-10-29). Made
    from one of BL2's own skill lines (its colour, rounding down as the skill tree counts), worded from the skill's
    name. Which of an item's slots have a line is decided when it is made: this runs before any save is read.
    Idempotent; True when the line is in the list."""
    globals_def = _find("GlobalsDefinition", GLOBALS)
    listed = globals_def.DefaultAttributePresentation if globals_def is not None else None
    skill = _find("SkillDefinition", skill_path)
    if listed is None or skill is None:
        return False
    entries = list(listed.Attributes)
    if any(e is not None and e.Attribute == attribute for e in entries):
        return True
    model = next((e for e in entries if e is not None and e.Attribute is not None
                  and ".SkillGradeModifiers." in e.Attribute._path_name()), None)
    if model is None:
        return False
    leaf = attribute.Name
    line = _make("AttributePresentationDefinition", pkg, f"AttrPresent_{key.capitalize()}_{leaf}", model)
    line.Attribute = attribute
    line.Description = f"{skill.SkillName} Skill"
    line.RoundingMode = ROUND_DOWN
    listed.Attributes = [*entries, line]
    return True


def _definition(pkg: UObject, aster: AsterSet, suffix: str, template: UObject, prefix: UObject,
                skills: list[UObject], stock: dict[str, tuple[Any, Any]]) -> UObject | None:
    name = f"ClassMod_{aster.key.capitalize()}_{aster.line}" + (f"_{suffix}" if suffix else "")
    definition = _make("ClassModDefinition", pkg, name, template)
    lawful, moral = ("N", "N") if not suffix else (suffix[0], suffix[1])
    stats = (aster.moral["GNE".index(moral)], aster.lawful["LNC".index(lawful)])
    slots, rows, skill_index, stat_index = [], [], 0, 0
    for slot in template.AttributeSlotEffects:
        slot_name = str(slot.SlotName)
        if slot_name.startswith("Skill") and skill_index < len(skills):
            entry = copy.copy(slot)
            entry.AttributeToModify = skills[skill_index]
            skill_index += 1
        elif slot_name.startswith("PrimaryStatBonus") and stat_index < 2:
            made = _stat_slot(stock, stats[stat_index], slot_name)
            if made is None:
                _log(f"{title(aster.line, suffix)}: no stock slot for {stats[stat_index]}")
                return None
            entry, row = made
            line = copy.copy(row if row is not None else template.UIStatList[0])
            line.Attribute = entry.AttributeToModify
            rows.append(line)
            stat_index += 1
        else:
            entry = copy.copy(slot)
        slots.append(entry)
    if skill_index != 3 or stat_index != 2:
        return None
    definition.AttributeSlotEffects = slots
    definition.UIStatList = rows
    definition.PrefixList = [prefix]
    definition.RequiredPlayerClass = None          # his class is set when he registers (attach)
    return definition


_state = {"appended": False}


def build() -> bool:
    """A setup step: every hunter's nine, their name parts and balance (once), appended to the item libraries in one
    package at a fixed point (the setup's last phase). False only while the game's item libraries aren't up (the
    setup asks again); True once appended, or when there is nothing to build (no Dragon Keep)."""
    if _state["appended"]:
        return True
    if _built:
        return _append()
    template = _find("ClassModDefinition", TEMPLATE_DEF)
    template_prefix = _find("ItemNamePartDefinition", TEMPLATE_PREFIX)
    base = _find("ClassModBalanceDefinition", BASE_BAL)
    existing, path_template = _existing_skill_attributes()
    if template is None or template_prefix is None or base is None or path_template is None:
        _log("not built: Dragon Keep's own class mods (Tiny Tina's Assault on Dragon Keep) aren't in the game")
        return True
    stock = _stock_stats()
    pkg = items.package(PACKAGE)
    for aster in SETS:
        skills = [_skill_attribute(pkg, aster.key, path, existing, path_template) for path in aster.skills]
        worded = sum(_card_line(pkg, aster.key, attribute, path)
                     for attribute, path in zip(skills, aster.skills) if attribute is not None)
        if worded != len(aster.skills):
            _log(f"{aster.line} ({aster.key}): {worded} of {len(aster.skills)} skills have a line on the card")
        definitions, prefixes = [], []
        for suffix in ALIGNMENTS:
            prefix = _make("ItemNamePartDefinition", pkg,
                           f"Prefix_{aster.key.capitalize()}_{aster.line}_{suffix or 'TN'}", template_prefix)
            prefix.PartName = title(aster.line, suffix)
            definition = _definition(pkg, aster, suffix, template, prefix, skills, stock)
            if definition is None:
                break
            definitions.append(definition)
            prefixes.append(prefix)
        if len(definitions) != len(ALIGNMENTS):
            _log(f"{aster.line} ({aster.key}): left out")
            continue
        balance = _make("ClassModBalanceDefinition", pkg, f"BalDef_ClassMod_Aster_{aster.key.capitalize()}")
        balance.ClassModDefinitions = definitions
        balance.BaseDefinition = base
        balance.ItemPartListCollection = _make("ItemPartListCollectionDefinition", balance, "PartList")
        balance.DlcItemSet = None                   # a DLC item set makes the save writer drop the item (items.py)
        _built[aster.key] = {"definitions": definitions, "prefixes": prefixes, "balance": balance, "set": aster}
    _log(f"{len(_built)} sets built ({', '.join(b['set'].line for b in _built.values())})")
    return _append()


def _append() -> bool:
    """The sets into the item libraries, in SETS order, once all three libraries take them."""
    pkg = items.package(PACKAGE)
    for lib, key in ((items.LIB_ITEM_TYPES, "definitions"), (items.LIB_ITEM_PARTS, "prefixes"),
                     (items.LIB_BALANCE, "balance")):
        assets: list[UObject] = []
        for aster in SETS:
            built = _built.get(aster.key)
            if built is not None:
                assets += built[key] if isinstance(built[key], list) else [built[key]]
        if items.append_to_base(lib, pkg, assets) is None:
            return False                            # the asset manager isn't up yet: the setup asks again
    _state["appended"] = True
    from . import roster  # noqa: PLC0415 - roster calls attach() too; the hunters already registered join now
    for key, objs in roster.registered().items():
        attach(key, objs)
    return True


def attach(key: str, objs: dict[str, UObject]) -> bool:
    """A registered hunter's set joins his class: his class on the nine and the balance, and his Dragon Keep pool
    named for his class on a legacy class identifier, which the game reads at every character load. Idempotent."""
    built = _built.get(key)
    class_id = objs.get("class_id")
    if built is None or class_id is None:
        return False
    _hold_world_places(key, class_id)
    if key in _attached:
        return True
    for definition in built["definitions"]:
        definition.RequiredPlayerClass = class_id
    built["balance"].PlayerClassId = class_id
    stock = _find("ItemPoolDefinition", ASTER_STOCK)
    pkg = items.package(PACKAGE)
    pool = _make("ItemPoolDefinition", pkg, f"Pool_ClassMod_{key.capitalize()}_Aster")
    pool.BalancedItems = [unrealsdk.make_struct(
        "BalancedInventoryData", ItmPoolDefinition=None, InvBalanceDefinition=built["balance"],
        Probability=unrealsdk.make_struct("AttributeInitializationData", BaseValueConstant=1.0, BaseValueAttribute=None,
                                          InitializationDefinition=None, BaseValueScaleConstant=1.0),
        bDropOnDeath=True)]
    if stock is not None:
        pool.MinGameStageRequirement = stock.MinGameStageRequirement
    legacy = _make("DLCLegacyPlayerClassIdentifierDefinition", pkg, f"LegacyPlayerClassId_{key.capitalize()}")
    legacy.AssociatedPlayerClassIdentifierPath = class_id._path_name()
    legacy.AsterClassMods = pool
    _attached.add(key)
    _log(f"{key}: the {built['set'].line} set joins Dragon Keep's class-mod list")
    return True


def _hold_world_places(key: str, class_id: UObject) -> None:
    """The game lists a class on every class-mod list, Dragon Keep's too, only when its six ordinary class-mod
    fields name a pool: a class with them empty is left off all eight (read 2026-10-22: Wilhelm joined Dragon Keep's
    list the moment his were filled). His own TPS class mods fill them (core/classmods.py); until they are in, or
    without them built, each field names an empty pool of his: a world roll that lands on it gives nothing. That only
    happens while he is in the game (a world roll weighs the classes present)."""
    empty = _make("ItemPoolDefinition", items.package(PACKAGE), f"Pool_ClassMod_{key.capitalize()}_None")
    for field in WORLD_FIELDS:
        if getattr(class_id, field) is None:
            setattr(class_id, field, empty)


def status() -> list[str]:
    return [f"{b['set'].line} ({key}): {len(b['definitions'])} class mods, "
            f"{'on Dragon Keep' if key in _attached else 'not registered yet'}" for key, b in _built.items()]
