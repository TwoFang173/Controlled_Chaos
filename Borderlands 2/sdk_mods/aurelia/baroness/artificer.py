"""Her Dragon Keep class mods: the nine Artificers (M7; RESEARCH.md §6.97).

Every class in BL2 has an **alignment set** for Tiny Tina's Assault on Dragon Keep ("Aster"): nine class mods named
"<Alignment> <D&D class>" — Axton's Ranger, Maya's Cleric, Salvador's Monk, Zer0's Rogue, Gaige's Necromancer,
Krieg's Barbarian, and in the ports Athena's Paladin, Jack's Conjurer, Nisha's Justicar. TPS gave Aurelia none, so
hers are written here. The user decided the line: **Artificer** (a D&D class no one on the roster uses), rendered
"True Neutral Artificer", "Lawful Good Artificer" ... "Chaotic Evil Artificer", as the base game words its own.

**What the alignment actually is** (read from `Aster_Startup_SF.upk`, all nine of three classes, 2026-10-08):
- the nine definitions of a class raise the **same three skills**, at the same base and the same 0.34 a grade. The
  trio is themed to the D&D name, not spread one-per-tree: Maya's Cleric raises her two healing skills and the
  Phaselock extender (Motion once, Harmony twice), Axton's Ranger takes one from each of his.
- what the alignment changes is **two stat slots**, on a 3x3 grid: Good/Neutral/Evil picks the first
  (reload speed / magazine size / critical hit damage) and Lawful/Neutral/Chaotic the second (spread tightened /
  magazine size / fire interval shortened). The base definition, "True Neutral", carries only the first.
- **the uneven skill boost is not the alignment's**: it is the specialization part the item rolls, from a list every
  class mod in the game shares (`GD_ClassMods.Specialization.*`, reached through `BalDef_ClassMod_AllParts`).
  `Spec_AS1_-BS2_CS3` is +3 to Skill1, -3 to Skill2, 0 to Skill3; the two-slot parts give +6 and +3; `Spec_NoSkill`
  gives none. So one skill good, one neutral and one dragged down is the roll's doing, in any of the three places,
  and hers get it for nothing. It also sets the rule for picking the trio: every one of the three has to be a plain
  bonus, or a -3 roll turns it perverse. (Quality Not Quantity was dropped for exactly that: its card already
  *lowers* damage on green-and-worse guns, so a negative rank would reward bad guns.)

**Hers** (the user's grid, 2026-10-08). Both of the base game's neutrals are magazine size, which only works there
because True Neutral has one slot; so the second axis's neutral is reload speed here, and all nine come out
distinct (True Neutral carries two stats like the other eight, rather than being the stub of the set):

    Good   shield capacity      Lawful   spread tightened
    Neutral magazine size       Neutral  reload speed
    Evil   critical hit damage  Chaotic  freeze chance

Freeze chance is hers (`cryo/attributes.INSTIGATED_CHANCE`, a noun attribute with a neutral base of 1.0, so it
scales like the game's own; Celestial Baroness already carries it) and classmods.py draws its card line. The skills
are all plain bonuses that work without a Servant, which matters: 8 of her 13 Contractual Aristocracy skills do
nothing without one (RESEARCH.md §5), and a class mod out of a Dragon Keep locker has no idea who is playing.

**Where they drop.** Dragon Keep's class-mod list (`Pool_ClassMod_00_Aster`: the storage lockers, the cash chests,
Butt Stallion, the Gold Golem) through the pool her class names for it, which the game fills in itself at every
character load (legendaries.py `_pack_pools`, 0.6.8). That is the slot every other class fills with its alignment
set, so hers holds the Artificers; Legendary Queen, which had it to itself up to 0.6.8, stays there as the rare
extra (`QUEEN_SHARE`) rather than moving, so a Dragon Keep locker can still give it.

The objects are built at runtime into the package legendaries.py uses, and appended to the base game's item
libraries with its own, in one sublibrary a library: they are saveable that way (core/items.py), the co-op places
are already there for that package (core/netobjects.py), and nothing an older save holds moves, because they go on
the end.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject

from ..core import items
from ..cryo import attributes as cryo_attributes

LINE = "Artificer"                    # the D&D class the nine are named for (the user, 2026-10-08)
TEMPLATE_DEF = "Crocus_ClassMods.A_Item_Baroness.ClassMod_Baroness_Lady"       # two stat slots and three skills
BASE_BAL = "GD_ItemGrades.ClassMods.BalDef_ClassMod_AllParts"          # the game's generic one, as its own Aster
BASE_BAL_TPS = "GD_Cork_ItemGrades.ClassMods.BalDef_ClassMod_AllParts"  # balances stand on (TPS's copy of it, built
                                                                        # at TPS's path by classmods.ALIASES)
TEMPLATE_PREFIX = "Crocus_ClassMods.Prefix_Baroness.Prefix_Lady_00_Lady"       # her families' name parts: _NN_<word>
BALANCE = "BalDef_ClassMod_Aster_Baroness"        # as the game names a class's: BalDef_ClassMod_Aster_<class>
# The three skills, one from each of her trees, every one a plain bonus (see the module's note on -3 rolls).
SKILLS = ("Huntress.OnlyTheBest", "ColdMoney.Frostbite", "Servant.NextToCleanliness")
MEDIUM = "GD_ClassMods.Misc.Init_StatBonus_Medium"
MEDIUM_NEGATIVE = "GD_ClassMods.Misc.Init_StatBonus_Medium_Negative"
# TPS's copies of those, built at her paths before her package loads (classmods.ALIASES): the fallback when BL2's
# own aren't found by name.
MEDIUM_TPS = "GD_Cork_ClassMods.Misc.Init_StatBonus_Medium"
MEDIUM_NEGATIVE_TPS = "GD_Cork_ClassMods.Misc.Init_StatBonus_Medium_Negative"
# A shield/health capacity bonus can't be a scale of the resource-pool attribute (the shield item carries the
# capacity, so the player attribute is 0 and a scale does nothing - it read "+1"); the game, and her own Blue Blood
# com, ADD a flat amount (ModifierType 2) sized by this formula and the mod's grade. Shared path, in both games.
HEALTH_FORMULA = "GD_Balance_HealthAndDamage.HealthAndDamage.Init_HealthBonusFromClassMods_Formula"


@dataclass(frozen=True)
class Stat:
    attribute: str
    negative: bool = False            # the bonus is a reduction of the attribute (a tighter spread, and better)
    pool: bool = False                # a shield/health resource-pool bonus: added by the health formula, not scaled
    base: float = -0.1                # a reduction's size before its initialization (the base game's own where known)


# The two axes. A definition's name ends in <lawful><moral>, as the base game's do (_LG is lawful good).
MORAL = {
    "G": Stat("D_Attributes.ShieldResourcePool.ShieldMaxValue", pool=True),
    "N": Stat("D_Attributes.Weapon.WeaponClipSize"),
    "E": Stat("D_Attributes.GameplayAttributes.PlayerCriticalHitBonus"),
}
LAWFUL = {
    "L": Stat("D_Attributes.AccuracyResourcePool.AccuracyMinValue", negative=True),
    # The reload "speed" is the reload's time: a bonus lowers it, as the base game's own reload class mods do
    # (Init_StatBonus_Medium_Negative, -0.15). Built as a plain scale it made reloads slower (Nexus 1159120).
    "N": Stat("D_Attributes.Weapon.WeaponReloadSpeed", negative=True, base=-0.15),
    "C": Stat(cryo_attributes.INSTIGATED_CHANCE),
}
WORDS = {"L": "Lawful", "N": "Neutral", "C": "Chaotic", "G": "Good", "E": "Evil"}
# Suffix and card wording. "" is the base definition, which the base game words "True Neutral" and gives one stat;
# hers gets both of the neutrals, so every one of the nine is a pair no other has.
ALIGNMENTS = ("", "LG", "LN", "LE", "NG", "NE", "CG", "CN", "CE")
QUEEN_SHARE = 0.1                     # Legendary Queen's weight beside the nine in Dragon Keep's list

_built: dict[str, dict[str, UObject]] = {}      # suffix -> definition, prefix
_RF_ROOTSET = 0x4000


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] artificer: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _make(cls: str, outer: UObject, name: str, template: UObject | None) -> UObject:
    found = _find(cls, f"{outer._path_name()}.{name}")
    if found is None:
        found = (unrealsdk.construct_object(cls, outer, name, 0, template) if template is not None
                 else unrealsdk.construct_object(cls, outer, name))
    found.ObjectFlags = int(found.ObjectFlags) | _RF_ROOTSET
    return found


def title(suffix: str) -> str:
    """What the card says: "True Neutral Artificer", "Lawful Good Artificer", ..."""
    if not suffix:
        return f"True Neutral {LINE}"
    return f"{WORDS[suffix[0]]} {WORDS[suffix[1]]} {LINE}"


def _axes(suffix: str) -> tuple[Stat, Stat]:
    """(the moral axis's stat, the lawful axis's stat). The base definition is both neutrals."""
    lawful, moral = ("N", "N") if not suffix else (suffix[0], suffix[1])
    return MORAL[moral], LAWFUL[lawful]


def _initialization(negative: bool) -> UObject | None:
    first, second = ((MEDIUM_NEGATIVE, MEDIUM_NEGATIVE_TPS) if negative else (MEDIUM, MEDIUM_TPS))
    return (_find("AttributeInitializationDefinition", first)
            or _find("AttributeInitializationDefinition", second))


def _stat_slot(slot: Any, stat: Stat) -> Any:
    """One of the template's stat slots, pointed at `stat`. The game's own alignment mods scale the attribute and
    take their size from an initialization, so these do too; a reduction uses the negative one."""
    entry = copy.copy(slot)
    # Which class holds one differs (AttributeDefinition, DesignerAttributeDefinition, and hers are built at runtime).
    attribute = next((found for cls in ("AttributeDefinition", "DesignerAttributeDefinition", "Object")
                      if (found := _find(cls, stat.attribute)) is not None), None)
    if attribute is None:
        return None
    entry.AttributeToModify = attribute
    if stat.pool:
        # Add a flat capacity (ModifierType 2) sized by the class-mod health formula and the mod's grade, as the game
        # and her Blue Blood com do; a scale of this attribute does nothing and renders "+1" (its value lives on the
        # shield item, not the player). Verified: +924 shown == +924 to max shield.
        formula = _find("AttributeInitializationDefinition", HEALTH_FORMULA)
        if formula is None:
            return None
        entry.ModifierType = 2
        base = copy.copy(entry.BaseModifierValue)
        base.BaseValueConstant, base.BaseValueAttribute, base.InitializationDefinition, base.BaseValueScaleConstant = (
            1.0, None, formula, 1.0)
        entry.BaseModifierValue = base
        grade = copy.copy(entry.PerGradeUpgrade)
        grade.BaseValueConstant, grade.BaseValueAttribute, grade.InitializationDefinition, grade.BaseValueScaleConstant = (
            1.0, None, None, 1.0)
        entry.PerGradeUpgrade = grade
        return entry
    initialization = _initialization(stat.negative)
    if initialization is None:
        return None
    base = copy.copy(entry.BaseModifierValue)
    base.BaseValueConstant = stat.base if stat.negative else 1.0
    base.BaseValueAttribute = None
    base.InitializationDefinition = initialization
    base.BaseValueScaleConstant = 1.0
    entry.BaseModifierValue = base
    grade = copy.copy(entry.PerGradeUpgrade)
    grade.BaseValueConstant = -0.01 if stat.negative else 0.01
    grade.BaseValueAttribute = None
    grade.InitializationDefinition = None
    grade.BaseValueScaleConstant = 1.0
    entry.PerGradeUpgrade = grade
    return entry


def _skill_attributes() -> list[UObject] | None:
    from .legendaries import TREES  # noqa: PLC0415 - the tree packages, named there

    found = []
    for skill in SKILLS:
        tree, name = skill.split(".")
        attribute = _find("InventoryAttributeDefinition", f"{TREES[tree]}.SkillGradeModifiers.{name}")
        if attribute is None:
            return None
        found.append(attribute)
    return found


def _definition(pkg: UObject, suffix: str, template: UObject, prefix: UObject,
                skills: list[UObject]) -> UObject | None:
    """One of the nine, from her Lady (two stat slots and three skills, the shape the game's own have)."""
    name = f"ClassMod_Baroness_{LINE}" + (f"_{suffix}" if suffix else "")
    definition = _make("ClassModDefinition", pkg, name, template)
    moral, lawful = _axes(suffix)
    slots, skill_index, stat_index, stat_swaps = [], 0, 0, []
    for slot in template.AttributeSlotEffects:
        slot_name = str(slot.SlotName)
        if slot_name.startswith("Skill"):
            if skill_index >= len(skills):
                continue
            entry = copy.copy(slot)
            entry.AttributeToModify = skills[skill_index]
            skill_index += 1
        elif slot_name.startswith("PrimaryStatBonus"):
            was = slot.AttributeToModify
            entry = _stat_slot(slot, (moral, lawful)[stat_index])
            stat_index += 1
            if entry is None or stat_index > 2:
                return None
            stat_swaps.append((was, entry.AttributeToModify))
        else:
            entry = copy.copy(slot)
        slots.append(entry)
    if skill_index != len(skills) or stat_index != 2:
        return None
    definition.AttributeSlotEffects = slots
    definition.PrefixList = [prefix]
    _repoint_stat_rows(definition, stat_swaps)
    return definition


def _attr_path(attribute: Any) -> str | None:
    return attribute._path_name() if attribute is not None else None


def _repoint_stat_rows(definition: Any, swaps: list[tuple[Any, Any]]) -> None:
    """A card's stat rows are its definition's `UIStatList`, one row per entry, found by its attribute (RESEARCH.md
    §6.88; classmods.py). Repointing the two stat slots above left this list naming the Lady template's old attributes,
    so the new magazine / reload / crit / shield / spread / freeze bonuses had no row and showed nothing on the card.
    Point each old row at the attribute its slot now modifies (cryo/gear.py does the same when it adds a slot). The
    five standard stats already have a card line in BL2's own presentation lists; freeze chance gets hers from the
    class-mod card hook (classmods.py `own_lines`), which now has a row to label."""
    rows = [copy.copy(row) for row in definition.UIStatList]
    for was, now in swaps:
        if now is None:
            continue
        row = next((r for r in rows if _attr_path(r.Attribute) == _attr_path(was)), None) if was is not None else None
        if row is not None:
            row.Attribute = now
        elif rows:
            line = copy.copy(rows[0])
            line.Attribute = now
            rows.append(line)
    definition.UIStatList = rows


def build(pkg: UObject) -> dict[str, dict[str, UObject]]:
    """The nine and their prefixes (once). The caller appends them to the item libraries with its own and holds the
    balance; nothing here touches a pool. Before any save is read."""
    if _built:
        return _built
    template = _find("ClassModDefinition", TEMPLATE_DEF)
    template_prefix = _find("ItemNamePartDefinition", TEMPLATE_PREFIX)
    skills = _skill_attributes()
    if template is None or template_prefix is None or skills is None:
        _log("not built: her Lady class mod, its prefix or one of the three skills isn't in the game")
        return {}
    for suffix in ALIGNMENTS:
        leaf = suffix or "TN"
        prefix = _make("ItemNamePartDefinition", pkg, f"Prefix_{LINE}_{leaf}", template_prefix)
        prefix.PartName = title(suffix)
        definition = _definition(pkg, suffix, template, prefix, skills)
        if definition is None:
            _log(f"{title(suffix)}: a slot or an attribute is missing; the set is left out")
            _built.clear()
            return {}
        _built[suffix] = {"definition": definition, "prefix": prefix}
    _log(f"{len(_built)} built ({title('')} to {title('CE')}), raising "
         f"{', '.join(s.rpartition('.')[2] for s in SKILLS)}")
    return _built


def balance(pkg: UObject, class_id: UObject | None) -> UObject | None:
    """Their one balance, built as a class's own Aster balance is. None while they aren't built.

    **It must not stand on one of her rarity balances.** A roll walks `BaseDefinition` for the definitions it may
    pick, and every one of hers leads to `BalDef_ClassMod_Baroness`, which holds her ten families: templated from
    her very rare one, this balance rolled Ladies and Masters and never an Artificer (measured 2026-10-08). The
    game's own alignment balances stand on the generic `BalDef_ClassMod_AllParts` instead, which carries the parts
    (the specialization spreads, the stat and penalty parts, the rarity) and no definitions, so the nine named here
    are the only ones a roll can give. `InventoryDefinition` stays unset, as theirs is."""
    if not _built:
        return None
    base = next((found for path in (BASE_BAL, BASE_BAL_TPS)
                 if (found := _find("ClassModBalanceDefinition", path)) is not None), None)
    if base is None:
        _log("not named: the game's generic class-mod balance (BalDef_ClassMod_AllParts) isn't in the game")
        return None
    found = _make("ClassModBalanceDefinition", pkg, BALANCE, None)
    found.ClassModDefinitions = [b["definition"] for b in _built.values()]
    found.BaseDefinition = base
    found.ItemPartListCollection = _make("ItemPartListCollectionDefinition", found, "PartList", None)
    found.DlcItemSet = None                     # a DLC item set makes the save writer drop the item (items.py)
    found.PlayerClassId = class_id
    return found


def built_balance(pkg: UObject) -> UObject | None:
    """The balance as it was built, looked up and not touched. `balance()` writes its fields, so whoever only wants
    to read it asks here (the repair pass in legendaries.py blanked its class id by asking for the other one)."""
    return _find("ClassModBalanceDefinition", f"{pkg._path_name()}.{BALANCE}")


def definitions() -> list[UObject]:
    return [b["definition"] for b in _built.values()]


def prefixes() -> list[UObject]:
    return [b["prefix"] for b in _built.values()]


def status() -> list[str]:
    return [f"{title(suffix)}: {b['definition']._path_name()}" for suffix, b in _built.items()]
