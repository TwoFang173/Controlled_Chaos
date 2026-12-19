"""Console commands for players (`vh ...` in the game's console, the ~ key): items, the character, cosmetics, helpers.

Aurelia's `au` commands (her commands.py, 0.9.0), as BL2TPS's `vh`, for every hunter here. `vh help` lists them.
Every command works on the player at this keyboard; in co-op only the host's (or a single player's) changes are the
game's own, as items and levels are the host's to hand out.

How each works, and why that way (measured in bl2-test, 2026-10-28):
- Items are rolled by the game's own balance roll (`ItemPool.SpawnBalancedInventoryFromInventoryBalanceDefinition`), as
  a drop is, so every part is legal and the item saves. A wanted family, alignment or element is rolled for: the roll
  is repeated until it comes out so (at most `MAX_ROLLS` in one call: a frame runs out at a few hundred rolls).
- A level is the experience the game wants for it, the level on the player and the body, and `level - 4` skill points
  (the action skill is free); a level below what is spent resets the skill tree first. The game's own `ExpLevelUp`
  only goes up, one level at a time.
- Currencies are the game's `SetCurrencyOnHand` (0 money, 1 Eridium, 2 Seraph crystals, 4 Torgue tokens).
- Cosmetics are every hunter's unlock bits in the profile (core/looks.py: each hunter's heads and skins, at their
  moved unlock numbers); `cosmetics tps` reads The Pre-Sequel's profile file (its unlock bits at TPS's numbers) and
  copies them.
"""

from __future__ import annotations

import ctypes
import shlex
import struct
import sys
from argparse import REMAINDER, Namespace
from collections.abc import Callable
from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import command, get_pc

MAX_ROLLS = 80
RARITIES = {"common": 1, "white": 1, "uncommon": 2, "green": 2, "rare": 3, "blue": 3, "veryrare": 4, "purple": 4,
            "epic": 4, "legendary": 5, "orange": 5, "etech": 5, "e-tech": 5, "alien": 5, "pearl": 6, "seraph": 6}
RARITY_NAMES = {1: "Common", 2: "Uncommon", 3: "Rare", 4: "VeryRare", 5: "Legendary"}
# cryo shortcuts: a kind -> the balance rolled (rarity number put in), and how a rolled one is known to be cryo
_GUN = {"pistol": "GD_Weap_Pistol.A_Weapons.Pistol_Maliwan_{n}", "smg": "GD_Weap_SMG.A_Weapons.SMG_Maliwan_{n}",
        "shotgun": "GD_Weap_Shotgun.A_Weapons.SG_Hyperion_{n}", "ar": "GD_Weap_AssaultRifle.A_Weapons.AR_Vladof_{n}",
        "sniper": "GD_Weap_SniperRifles.A_Weapons.Sniper_Maliwan_{n}",
        "launcher": "GD_Weap_Launchers.A_Weapons.RL_Maliwan_{n}"}
_GUN_GRADES = {2: "2_Uncommon", 3: "3_Rare", 4: "4_VeryRare", 5: "5_Alien"}
_KIND_ALIASES = {"rifle": "ar", "assault": "ar", "assaultrifle": "ar", "rocket": "launcher", "rl": "launcher",
                 "sg": "shotgun", "sr": "sniper", "snipers": "sniper", "pistols": "pistol", "smgs": "smg"}
ALIGNMENTS = {("lawful", "good"): "LG", ("lawful", "neutral"): "LN", ("lawful", "evil"): "LE",
              ("neutral", "good"): "NG", ("neutral", "evil"): "NE", ("chaotic", "good"): "CG",
              ("chaotic", "neutral"): "CN", ("chaotic", "evil"): "CE"}
CURRENCIES = {"money": 0, "cash": 0, "eridium": 1, "seraph": 2, "torgue": 4}
TITLE = "vh"
CRYO_PACKAGES = ("GD_AureliaCryo",)        # where the mod's cryo parts live (GD_AureliaCryo, GD_AureliaCryoGear)
# a cryo relic is BL2's own relic with the slot cryo/gear.py added enabled: Elemental's Effect3, Resistance's Effect7
CRYO_RELIC_SLOTS = {"Artifact_Elemental": "_Effect3", "Artifact_Resistance": "_Effect7"}

_last_found: list[Any] = []
_commands: dict[str, tuple[Callable[[list[str]], None], str, str, str]] = {}    # name -> (run, usage, help, group)


def _say(message: str) -> None:
    for line in message.splitlines() or [""]:
        unrealsdk.logging.info(line)


class Refused(Exception):
    """A command that can't do what it was asked: its message is said, nothing else happens."""


def _player() -> Any:
    pc = get_pc()
    if pc is None or pc.Pawn is None:
        raise Refused("Load a character first: this works in game.")
    return pc


def _int(text: str, what: str) -> int:
    try:
        return int(text.replace(",", "").replace("_", ""))
    except ValueError:
        raise Refused(f"{what} must be a number, not {text!r}.") from None


def _options(words: list[str]) -> tuple[list[str], dict[str, Any]]:
    """Take `lvl N` / `level N`, `x N` / `count N`, a rarity word and `cryo` out of `words`."""
    rest, opts = [], {"level": None, "count": 1, "rarity": None, "cryo": False}
    i = 0
    while i < len(words):
        word = words[i].lower()
        if word in ("lvl", "level", "lv") and i + 1 < len(words):
            opts["level"] = _int(words[i + 1], "The level")
            i += 2
            continue
        if word in ("x", "count", "times") and i + 1 < len(words):
            opts["count"] = max(1, min(_int(words[i + 1], "The count"), 20))
            i += 2
            continue
        if word.startswith("x") and word[1:].isdigit():
            opts["count"] = max(1, min(int(word[1:]), 20))
        elif word.replace(" ", "") in RARITIES:
            opts["rarity"] = RARITIES[word]
        elif word == "very" and i + 1 < len(words) and words[i + 1].lower() == "rare":
            opts["rarity"] = 4
            i += 1
        elif word in ("cryo", "ice"):
            opts["cryo"] = True
        else:
            rest.append(words[i])
        i += 1
    return rest, opts


# ---------------------------------------------------------------- items
def _roll(balance: Any, level: int, pc: Any) -> Any:
    pool = unrealsdk.find_class("ItemPool").ClassDefaultObject
    result = pool.SpawnBalancedInventoryFromInventoryBalanceDefinition(
        InvBalanceDefinition=balance, Quantity=1, GameStage=level, AwesomeLevel=0, ContextSource=pc,
        SpawnedInventory=[])
    for value in (result if isinstance(result, tuple) else (result,)):
        if hasattr(value, "__len__") and not isinstance(value, str):
            for item in value:
                if item is not None:
                    return item
    return None


def _roll_until(balance: Any, level: int, pc: Any, wanted: Callable[[Any], bool] | None) -> Any:
    for _ in range(MAX_ROLLS if wanted is not None else 1):
        item = _roll(balance, level, pc)
        if item is None:
            return None
        if wanted is None or wanted(item):
            return item
    return None


def _give(items: list[Any], pc: Any) -> str:
    inv = pc.GetPawnInventoryManager()
    names = []
    for item in items:
        inv.AddInventoryToBackpack(item)
        names.append(f"{item.GetShortHumanReadableName() or item.Class.Name} (level {item.GetExpLevel()})")
    return "Given: " + "; ".join(names) if names else "Nothing was given."


_PART_FIELDS = ("ElementalPartDefinition", "AlphaItemPartDefinition", "BetaItemPartDefinition",
                "GammaItemPartDefinition", "DeltaItemPartDefinition", "EpsilonItemPartDefinition",
                "ZetaItemPartDefinition", "EtaItemPartDefinition", "ThetaItemPartDefinition",
                "MaterialItemPartDefinition", "ItemDefinition")


def _is_cryo(item: Any) -> bool:
    """Any of its parts is one of the mod's cryo parts (a gun's element, a grenade's accessory, a relic's effect)."""
    data = item.DefinitionData
    definition = getattr(data, "ItemDefinition", None)
    slot = CRYO_RELIC_SLOTS.get(definition.Name) if definition is not None else None
    if slot is not None:
        return any(getattr(data, f, None) is not None and getattr(data, f).Name.endswith(slot)
                   and getattr(data, f).Name.startswith("Enable") for f in _PART_FIELDS)
    for field in _PART_FIELDS:
        part = getattr(data, field, None)
        if part is not None and part._path_name().startswith(CRYO_PACKAGES):
            return True
    return False


def _balances() -> list[Any]:
    return [b for b in unrealsdk.find_all("InventoryBalanceDefinition", exact=False) if not b.Name.startswith("Default__")]


def _matches(name: str, words: list[str]) -> bool:
    low = name.lower()
    return all(w.lower() in low for w in words)


def _cmd_find(words: list[str]) -> None:
    if not words:
        raise Refused("Say what to look for, e.g.  vh find maliwan pistol  or  vh find classmod mistress")
    found = sorted((b for b in _balances() if _matches(b._path_name(), words)), key=lambda b: b._path_name())
    _last_found[:] = found
    if not found:
        _say(f"No item balance has {' '.join(words)} in its name.")
        return
    _say(f"{len(found)} found" + (" (the first 40)" if len(found) > 40 else "") + ":  vh give #<number> gives one")
    for i, balance in enumerate(found[:40], start=1):
        _say(f"  #{i}  {balance._path_name()}")


def _resolve_balance(words: list[str]) -> Any:
    if len(words) == 1 and words[0].lstrip("#").isdigit() and words[0].startswith("#"):
        index = int(words[0][1:])
        if not 1 <= index <= len(_last_found):
            raise Refused(f"There is no #{index} in the last  vh find  list.")
        return _last_found[index - 1]
    if len(words) == 1 and "." in words[0]:
        for cls in ("InventoryBalanceDefinition", "WeaponBalanceDefinition", "ClassModBalanceDefinition",
                    "ItemBalanceDefinition"):
            try:
                return unrealsdk.find_object(cls, words[0])
            except ValueError:
                continue
        raise Refused(f"No item balance {words[0]} is loaded.")
    found = [b for b in _balances() if _matches(b._path_name(), words)]
    exact = [b for b in found if b.Name.lower() == "".join(words).lower()]
    if len(exact) == 1 or len(found) == 1:
        return (exact or found)[0]
    _last_found[:] = sorted(found, key=lambda b: b._path_name())
    if not found:
        raise Refused(f"No item balance has {' '.join(words)} in its name. Try  vh find <words>.")
    lines = [f"{len(found)} balances match; pick one with  vh give #<number>:"]
    lines += [f"  #{i}  {b._path_name()}" for i, b in enumerate(_last_found[:25], start=1)]
    raise Refused("\n".join(lines))


def _cmd_give(words: list[str]) -> None:
    pc = _player()
    words, opts = _options(words)
    if not words:
        raise Refused("Say what to give: an  vh find  number (#3), a balance's full name, or words of its name.")
    balance = _resolve_balance(words)
    level = opts["level"] or int(pc.PlayerReplicationInfo.ExpLevel)
    items = [_roll_until(balance, level, pc, _is_cryo if opts["cryo"] else None) for _ in range(opts["count"])]
    if any(item is None for item in items):
        _say(f"{balance.Name} didn't roll{' as cryo' if opts['cryo'] else ''} in {MAX_ROLLS} tries"
             if opts["cryo"] else f"{balance.Name} rolled nothing.")
    _say(_give([i for i in items if i is not None], pc))


def _cmd_cryo(words: list[str]) -> None:
    pc = _player()
    words, opts = _options(words)
    kind = (words[0].lower() if words else "")
    kind = _KIND_ALIASES.get(kind, kind)
    rarity = opts["rarity"] or 4
    level = opts["level"] or int(pc.PlayerReplicationInfo.ExpLevel)
    if kind in _GUN:
        path = _GUN[kind].format(n=_GUN_GRADES.get(rarity, _GUN_GRADES[4] if rarity < 2 else _GUN_GRADES[5]))
    elif kind in ("grenade", "grenades", "nade"):
        path = "GD_GrenadeMods.A_Item.GM_Standard" + {2: "_2_Uncommon", 3: "_3_Rare", 4: "_4_VeryRare"}.get(rarity, "_4_VeryRare" if rarity > 4 else "")
    elif kind in ("nova", "spike") or (kind == "shield" and len(words) > 1):
        sub = kind if kind != "shield" else words[1].lower()
        if sub not in ("nova", "spike"):
            raise Refused("A cryo shield is a nova or a spike:  vh cryo nova  /  vh cryo spike")
        grade = {1: "01_Common", 2: "02_Uncommon", 3: "03_Rare", 4: "04_VeryRare", 5: "05_Legendary"}[min(max(rarity, 1), 5)]
        path = f"GD_AureliaCryoGear.ItemGrade_Gear_Shield_{sub.capitalize()}_Ice_{grade}"
    elif kind in ("relic", "artifact", "elemental"):
        path = "GD_Artifacts.A_Item.A_Elemental" + ("_Rare" if rarity >= 3 else "")
    elif kind in ("resist", "resistance"):
        path = "GD_Artifacts.A_Item.A_Resistance" + ("_Rare" if rarity >= 3 else "")
    else:
        raise Refused("vh cryo <pistol|smg|shotgun|ar|sniper|launcher|grenade|nova|spike|relic|resist> [rarity] [lvl N] [x N]")
    try:
        balance = unrealsdk.find_object("InventoryBalanceDefinition", path)
    except ValueError:
        raise Refused(f"{path} isn't loaded (its DLC or the mod's cryo gear isn't in this game).") from None
    wanted = None if kind in ("nova", "spike", "shield") else _is_cryo
    items = [_roll_until(balance, level, pc, wanted) for _ in range(opts["count"])]
    if any(item is None for item in items):
        _say(f"It didn't come out cryo in {MAX_ROLLS} tries. Is \"Cryo Item Drops\" on in the Cryo options?")
    _say(_give([i for i in items if i is not None], pc))


def _family_key(definition: Any) -> str:
    name = definition.Name
    if name.startswith("ClassMod_"):
        name = name[len("ClassMod_"):]
    return name.lower().replace("_", "")


def _class_ids(pc: Any) -> set[str]:
    out = set()
    klass = pc.PlayerClass
    if klass is not None:
        out.add(klass._path_name())
        name_id = getattr(klass, "CharacterNameId", None)
        class_id = getattr(name_id, "CharacterClassId", None) if name_id is not None else None
        if class_id is not None:
            out.add(class_id._path_name())
    return out


def _family_prefix(definition: Any) -> str:
    """`ClassMod_Baroness_Mistress` -> `baroness`: the class a family's name starts with."""
    parts = definition.Name.split("_")
    return parts[1].lower() if len(parts) > 2 and parts[0] == "ClassMod" else ""


def _my_prefixes(mine: set[str]) -> set[str]:
    """The family-name starts of the player's class: from the class mods that require it, and the TPS hunter's own
    key (`ClassMod_Athena_Paladin`: their Dragon Keep ones require no class)."""
    out = {_family_prefix(d) for d in unrealsdk.find_all("ClassModDefinition", exact=True)
           if d.RequiredPlayerClass is not None and d.RequiredPlayerClass._path_name() in mine} - {""}
    try:
        from . import roster  # noqa: PLC0415
        pc = get_pc()
        config = roster._owning_config(pc.PlayerClass) if pc is not None else None
        if config is not None:
            out.add(config.key.lower())
    except Exception:  # noqa: BLE001 - a stock class: the required-class answer stands
        pass
    return out


def _fits_player(definition: Any, mine: set[str], prefixes: set[str] | None = None) -> bool:
    """Its required class is the player's; or it names none (alignment mods built from a template) and its name
    starts as the player's class's other class mods do."""
    required = getattr(definition, "RequiredPlayerClass", None)
    if required is not None:
        return required._path_name() in mine
    return _family_prefix(definition) in (prefixes if prefixes is not None else _my_prefixes(mine))


def _balances_of(definition: Any) -> list[Any]:
    """Every class-mod balance whose own list, or a list it is based on, holds `definition`."""
    out = []
    for balance in unrealsdk.find_all("ClassModBalanceDefinition", exact=True):
        current = balance
        for _ in range(6):
            if current is None:
                break
            if any(d == definition for d in current.ClassModDefinitions if d is not None):
                out.append(balance)
                break
            current = current.BaseDefinition
    return out


def _cmd_com(words: list[str]) -> None:
    pc = _player()
    words, opts = _options(words)
    if not words:
        raise Refused("Say which class mod:  vh com mistress  /  vh com artificer lawful good legendary  /  vh coms")
    low = [w.lower() for w in words]
    suffix = None
    for pair, code in ALIGNMENTS.items():
        if all(p in low for p in pair):
            suffix = code
            low = [w for w in low if w not in pair]
    if "true" in low and "neutral" in low:
        low = [w for w in low if w not in ("true", "neutral")]
        suffix = ""
    wanted_words = [w.replace("_", "") for w in low]
    mine = _class_ids(pc)
    candidates = []
    for definition in unrealsdk.find_all("ClassModDefinition", exact=True):
        if definition.Name.startswith("Default__"):
            continue
        key = _family_key(definition)
        if not all(w in key for w in wanted_words):
            continue
        if suffix is not None:
            ends = key.endswith(suffix.lower()) if suffix else not any(key.endswith(c.lower()) for c in ALIGNMENTS.values())
            if not ends:
                continue
        candidates.append(definition)
    if not candidates:
        raise Refused(f"No class mod is called {' '.join(words)}. vh coms lists your class's.")
    prefixes = _my_prefixes(mine)
    ours = [d for d in candidates if _fits_player(d, mine, prefixes)] or candidates
    if opts["rarity"] == 5:                 # "mistress legendary": her Legendary Mistress, where there is one
        legendary = [d for d in ours if "legendary" in _family_key(d)]
        if legendary:
            ours = legendary
            opts["rarity"] = None
    ours.sort(key=lambda d: (len(d.Name), d.Name))
    definition = ours[0]
    balances = [b for b in _balances_of(definition) if "Pet_" not in b.Name] or _balances_of(definition)
    if not balances:
        raise Refused(f"{definition.Name} has no balance to roll it from.")
    rarity = opts["rarity"]
    pick = None
    if rarity is not None:
        grade = RARITY_NAMES.get(min(rarity, 5), "")
        pick = next((b for b in balances if grade and grade in b.Name), None)
    pick = pick or next((b for b in balances if any(d == definition for d in b.ClassModDefinitions)), None)
    pick = pick or next((b for b in balances if "VeryRare" in b.Name), balances[0])
    level = opts["level"] or int(pc.PlayerReplicationInfo.ExpLevel)
    items = [_roll_until(pick, level, pc, lambda item: item.DefinitionData.ItemDefinition == definition)
             for _ in range(opts["count"])]
    if any(item is None for item in items):
        _say(f"{definition.Name} didn't come out of {pick.Name} in {MAX_ROLLS} tries.")
    _say(_give([i for i in items if i is not None], pc))


def _cmd_coms(words: list[str]) -> None:
    pc = _player()
    mine = _class_ids(pc)
    prefixes = _my_prefixes(mine)
    show_all = bool(words) and words[0].lower() == "all"
    rows = []
    for definition in unrealsdk.find_all("ClassModDefinition", exact=True):
        if definition.Name.startswith("Default__") or not (show_all or _fits_player(definition, mine, prefixes)):
            continue
        if not _balances_of(definition):
            continue
        rows.append(definition.Name[len("ClassMod_"):] if definition.Name.startswith("ClassMod_") else definition.Name)
    if not rows:
        _say("No class mods found for your class.  vh coms all  lists every class's.")
        return
    _say(f"{len(rows)} class mods (give one with  vh com <name> [rarity] [lvl N]):")
    for i in range(0, len(rows), 4):
        _say("  " + ",  ".join(sorted(rows)[i:i + 4]))


# ---------------------------------------------------------------- the character
def _exp_pool(pc: Any) -> Any:
    for pool in pc.ResourcePoolManager.ResourcePools:
        if pool is not None and pool.Definition is not None and pool.Definition.Name == "ExperiencePool":
            return pool
    raise Refused("The experience pool isn't there yet; try again in a moment.")


def _spent(pc: Any) -> int:
    tree = pc.PlayerSkillTree
    action = tree.GetActionSkill()
    return sum(int(r.Grade) for r in tree.Skills if r.Definition is not None and r.Definition != action)


def set_level(pc: Any, level: int) -> str:
    pri = pc.PlayerReplicationInfo
    before = int(pri.ExpLevel)
    _exp_pool(pc).SetCurrentValue(float(pc.GetExpPointsRequiredForLevel(level)))
    pri.ExpLevel = level
    pc.Pawn.SetExpLevel(level)
    reset = _spent(pc) > max(0, level - 4)
    if reset:
        pc.ResetSkillTree(False, False)
    pri.GeneralSkillPoints = max(0, level - 4) - _spent(pc)
    pc.OnExpLevelChange(False, False)
    return (f"Level {before} -> {level}. {int(pri.GeneralSkillPoints)} skill points to spend"
            + (" (your skills were reset: you had spent more than this level gives)." if reset else "."))


def _cmd_level(words: list[str]) -> None:
    pc = _player()
    cap = int(pc.GetMaximumPossiblePlayerLevelCap())
    if not words:
        _say(f"Level {int(pc.PlayerReplicationInfo.ExpLevel)} (this game's cap: {cap}).  vh level <1-{cap}>")
        return
    level = _int(words[0], "The level")
    if not 1 <= level <= cap:
        raise Refused(f"The level must be 1 to {cap} (the cap rises with the Ultimate Vault Hunter Upgrade Packs).")
    _say(set_level(pc, level))


def _cmd_xp(words: list[str]) -> None:
    pc = _player()
    if not words:
        raise Refused("vh xp <amount>")
    amount = _int(words[0], "The experience")
    before = int(pc.PlayerReplicationInfo.ExpLevel)
    pc.ExpEarn(amount, 0, 0)
    _say(f"{amount:,} experience given. Level {before} -> {int(pc.PlayerReplicationInfo.ExpLevel)}.")


def _cmd_op(words: list[str]) -> None:
    pc = _player()
    pri = pc.PlayerReplicationInfo
    top = int(pc.GetMaxOverpowerLevel())
    if not words:
        _say(f"Overpower levels unlocked: {int(pri.NumOverpowerLevelsUnlocked)} of {top}.  vh op <0-{top}>")
        return
    value = _int(words[0], "The overpower level")
    if not 0 <= value <= top:
        raise Refused(f"Overpower levels go from 0 to {top}.")
    pri.NumOverpowerLevelsUnlocked = value
    _say(f"Overpower levels unlocked: {value}. Pick one when you next choose Ultimate Vault Hunter Mode.")


def _cmd_points(words: list[str]) -> None:
    pc = _player()
    pri = pc.PlayerReplicationInfo
    if not words:
        _say(f"{int(pri.GeneralSkillPoints)} skill points to spend.  vh points <number>")
        return
    pri.GeneralSkillPoints = max(0, _int(words[0], "The skill points"))
    _say(f"{int(pri.GeneralSkillPoints)} skill points to spend.")


def _cmd_respec(_words: list[str]) -> None:
    pc = _player()
    pc.ResetSkillTree(False, False)
    level = int(pc.PlayerReplicationInfo.ExpLevel)
    pc.PlayerReplicationInfo.GeneralSkillPoints = max(0, level - 4) - _spent(pc)
    _say(f"Skills reset: {int(pc.PlayerReplicationInfo.GeneralSkillPoints)} skill points to spend.")


def _currency(name: str) -> Callable[[list[str]], None]:
    kind = CURRENCIES[name]

    def run(words: list[str]) -> None:
        pc = _player()
        pri = pc.PlayerReplicationInfo
        have = int(pri.GetCurrencyOnHand(kind))
        if not words:
            _say(f"{name.capitalize()}: {have:,}.  vh {name} <amount>  (or +amount / -amount)")
            return
        text = words[0]
        value = _int(text.lstrip("+"), "The amount")
        value = have + value if text.startswith(("+", "-")) else value
        pri.SetCurrencyOnHand(kind, max(0, value))
        _say(f"{name.capitalize()}: {have:,} -> {int(pri.GetCurrencyOnHand(kind)):,}. The game keeps it under its own "
             "cap when it saves (Eridium's rises with Eridium storage SDUs).")
    return run


def _cmd_backpack(words: list[str]) -> None:
    pc = _player()
    inv = pc.GetPawnInventoryManager()
    if not words:
        _say(f"Backpack slots: {int(inv.InventorySlotMax_Misc)}.  vh backpack <12-200>")
        return
    value = _int(words[0], "The slots")
    if not 12 <= value <= 200:
        raise Refused("The backpack holds 12 to 200 slots.")
    inv.InventorySlotMax_Misc = value
    pc.MaxBackpackSlotsLoadedFromSavegame = value
    _say(f"Backpack slots: {value}. It is kept with your next save.")


def _cmd_ammo(_words: list[str]) -> None:
    pc = _player()
    count = 0
    for pool in pc.ResourcePoolManager.ResourcePools:
        if pool is not None and pool.Definition is not None and pool.Definition.Name.startswith("Ammo_"):
            pool.SetCurrentValue(pool.GetMaxValue())
            count += 1
    _say(f"Ammo refilled ({count} kinds, grenades included).")


# ---------------------------------------------------------------- helpers
def _cmd_god(words: list[str]) -> None:
    pc = _player()
    want = (not bool(pc.bGodMode)) if not words else words[0].lower() in ("on", "1", "yes", "true")
    pc.SetGodMode(want)
    _say(f"God mode {'on' if pc.bGodMode else 'off'}.")


def _cmd_heal(_words: list[str]) -> None:
    pc = _player()
    pawn = pc.Pawn
    pawn.SetHealth(pawn.GetMaxHealth())
    try:
        pawn.SetShieldStrength(pawn.GetMaxShieldStrength())
    except Exception:  # noqa: BLE001 - no shield worn
        pass
    _say("Health and shield full.")


def _cmd_cooldown(_words: list[str]) -> None:
    pc = _player()
    pc.ResetSkillCooldown()
    _say("Action skill cooldown reset.")


def _stations() -> list[tuple[str, str, Any]]:
    out = {}
    for station in unrealsdk.find_all("FastTravelStationDefinition", exact=True):
        if station.Name.startswith("Default__") or not str(station.StationLevelName or ""):
            continue
        out.setdefault(station.Name, (station.Name, str(station.StationDisplayName or station.Name), station))
    return sorted(out.values(), key=lambda s: (s[1].lower(), s[0]))


def _cmd_travel(words: list[str]) -> None:
    pc = _player()
    stations = _stations()
    if not words:
        _say(f"{len(stations)} fast travel stations (vh travel <name>):")
        for i in range(0, len(stations), 3):
            _say("  " + ",  ".join(f"{label} [{name}]" for name, label, _s in stations[i:i + 3]))
        return
    wanted = " ".join(words).lower()
    hits = [s for s in stations if wanted == s[0].lower() or wanted == s[1].lower()]
    hits = hits or [s for s in stations if wanted in s[0].lower() or wanted in s[1].lower()]
    if not hits:
        raise Refused(f"No station is called {wanted}.  vh travel  lists them.")
    if len(hits) > 1 and not any(wanted == h[1].lower() for h in hits):
        raise Refused("Which one?  " + ",  ".join(f"{label} [{name}]" for name, label, _s in hits[:12]))
    _name, label, station = hits[0]
    pc.ServerTeleportPlayerToStation(station)        # what the fast travel menu does: the map loads, then the station
    _say(f"Travelling to {label}.")


def _cmd_playthrough(words: list[str]) -> None:
    pc = _player()
    pri = pc.PlayerReplicationInfo
    names = {"1": 1, "tvhm": 1, "2": 2, "uvhm": 2, "nvhm": 0, "0": 0}
    if not words or words[0].lower() not in names:
        _say(f"Completed playthroughs: {int(pri.HighestCompletedPlayThrough)}.  "
             "vh playthrough tvhm  unlocks True Vault Hunter Mode, uvhm  Ultimate as well.")
        return
    value = names[words[0].lower()]
    pri.HighestCompletedPlayThrough = value
    save = pc.GetCachedSaveGame()
    if save is not None:
        save.PlaythroughsCompleted = value
    _say(f"Completed playthroughs: {value}. Save and quit; the menu then offers "
         f"{['Normal Mode', 'True Vault Hunter Mode', 'Ultimate Vault Hunter Mode'][value]}.")


# ---------------------------------------------------------------- cosmetics (every hunter's: core/looks.py)
def _masks(pc: Any) -> dict[int, list[int]]:
    if not bool(pc.bCustomizationUnlocksInitialized) or len(pc.CustomizationUnlocks) == 0:
        pc.ReadCustomizationUnlocksFromProfile()
    return {int(e.ProductID): [int(b) for b in e.UnlockedMask] for e in pc.CustomizationUnlocks}


def _is_unlocked(masks: dict[int, list[int]], custom: Any) -> bool:
    index, mask = int(custom.ProfileEntryIndex), masks.get(int(custom.ProfileEntryID))
    return mask is not None and (2 * index) // 8 < len(mask) and bool(mask[(2 * index) // 8] >> ((2 * index) % 8) & 1)


def _write_unlocks(pc: Any, changes: dict[Any, bool]) -> int:
    """Set each customization's unlock bit to its value, then write the profile. Returns how many changed."""
    entries = list(pc.CustomizationUnlocks)
    changed = 0
    for entry in entries:
        mask = [int(b) for b in entry.UnlockedMask]
        touched = False
        for custom, on in changes.items():
            if int(custom.ProfileEntryID) != int(entry.ProductID):
                continue
            index = int(custom.ProfileEntryIndex)
            byte, bit = (2 * index) // 8, (2 * index) % 8
            if byte >= len(mask):
                continue
            new = mask[byte] | (1 << bit) if on else mask[byte] & ~(3 << bit) & 0xFF
            if new != mask[byte]:
                mask[byte] = new
                touched = True
                changed += 1
        if touched:
            entry.UnlockedMask = mask
    if changed:
        pc.CustomizationUnlocks = entries
        pc.WriteCustomizationUnlocksToProfile()
        pc.WriteProfile(False)
    return changed


def _documents() -> Path:
    """The user's Documents folder, wherever it is (OneDrive moves it)."""
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:     # CSIDL_PERSONAL
            return Path(buf.value)
    except Exception:  # noqa: BLE001 - not Windows, or no shell
        pass
    return Path.home() / "Documents"


def tps_unlocked_indexes() -> set[int]:
    """The customization numbers The Pre-Sequel's profile has unlocked (product 300; the newest profile found)."""
    root = _documents() / "My Games" / "Borderlands The Pre-Sequel" / "WillowGame" / "SaveData"
    profiles = sorted(root.glob("*/profile.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not profiles:
        raise Refused(f"No Pre-Sequel profile found in {root}.")
    # the converter's LZO reader ships with its engine (`from .converter import build` is the build function, not
    # the module: this raised AttributeError from 0.4.0 to 0.4.2)
    from .converter.build import engine  # noqa: PLC0415
    (upk,) = engine("upk")
    data = profiles[0].read_bytes()
    raw = upk.lzo1x_decompress(data[24:], struct.unpack(">I", data[20:24])[0])
    count, pos = struct.unpack(">I", raw[:4])[0], 4
    blob = b""
    for _ in range(count):
        setting, kind = struct.unpack(">I", raw[pos + 1:pos + 5])[0], raw[pos + 5]
        pos += 6
        if kind in (1, 5):
            value, pos = raw[pos:pos + 4], pos + 4
        elif kind in (2, 7):
            value, pos = raw[pos:pos + 8], pos + 8
        elif kind == 8:
            value, pos = raw[pos:pos + 1], pos + 1
        elif kind in (3, 4, 6):
            size = struct.unpack(">i", raw[pos:pos + 4])[0]
            value, pos = raw[pos + 4:pos + 4 + size], pos + 4 + size
        else:
            value = b""
        pos += 1
        if setting == 300:
            blob = bytes(value)
    return {i for i in range(len(blob) * 4) if blob[2 * i // 8] >> (2 * i % 8) & 1}


def _cmd_cosmetics(words: list[str]) -> None:
    """Any hunter's heads and skins (core/looks.py registers them): the one played, or the one named first."""
    from . import looks  # noqa: PLC0415

    pc = get_pc()
    if pc is None:
        raise Refused("The game isn't ready yet.")
    names = sorted(looks.HUNTERS)
    who = words[0].lower() if words and words[0].lower() in looks.HUNTERS else None
    if who is not None:
        words = words[1:]
    who = who or looks.hunter_of(pc) or ("aurelia" if "aurelia" in looks.HUNTERS else None)
    if who is None:
        raise Refused(f"Name a hunter: vh cosmetics <{'|'.join(names)}> ...")
    display = looks.HUNTERS[who][0]
    theirs = looks.customizations(who)
    if not theirs:
        raise Refused(f"{display}'s cosmetics aren't loaded yet; try again in game (as {display}, or with his "
                      "package loaded).")
    masks = _masks(pc)
    action = words[0].lower() if words else "list"
    target = " ".join(words[1:]).lower()
    if action == "list":
        unlocked = [c for c in theirs if _is_unlocked(masks, c)]
        _say(f"{display}: {len(unlocked)} of {len(theirs)} heads and skins unlocked (the rest of them are always yours).")
        for custom in theirs:
            kind = "Head" if "Head" in custom.Name else "Skin"
            _say(f"  [{'x' if _is_unlocked(masks, custom) else ' '}] {kind}: {custom.CustomizationName}")
        _say(f"vh cosmetics [{'|'.join(names)}] unlock <name|all>,  lock <name|all>,  tps (match The Pre-Sequel's "
             "profile)")
        return
    if action in ("unlock", "lock"):
        if not target:
            raise Refused(f"vh cosmetics {action} <name|all>")
        chosen = theirs if target == "all" else [c for c in theirs if target in str(c.CustomizationName).lower()]
        if not chosen:
            raise Refused(f"None of {display}'s heads or skins is called {target}.  vh cosmetics {who}  lists them.")
        changed = _write_unlocks(pc, {c: action == "unlock" for c in chosen})
        _say(f"{display}: {changed} {'unlocked' if action == 'unlock' else 'locked'}"
             f" ({len(chosen)} named; the rest already were). Your profile is saved.")
        return
    if action == "tps":
        unlocked_there = tps_unlocked_indexes()
        changes = {c: looks.tps_index(c) in unlocked_there for c in theirs}
        changed = _write_unlocks(pc, changes)
        _say(f"{display}: matched The Pre-Sequel, {sum(changes.values())} of {len(theirs)} unlocked there, so here too "
             f"({changed} changed). Your profile is saved.")
        return
    raise Refused(f"vh cosmetics [{'|'.join(names)}] [list] | unlock <name|all> | lock <name|all> | tps")


# ---------------------------------------------------------------- the command
def _cmd_help(words: list[str]) -> None:
    groups: dict[str, list[str]] = {}
    for name, (_run, usage, text, group) in _commands.items():
        if words and words[0].lower() not in (name, group.lower()):
            continue
        groups.setdefault(group, []).append(f"  {TITLE} {usage:<44} {text}")
    for group, lines in groups.items():
        _say(f"{group}:")
        for line in lines:
            _say(line)
    if not groups:
        _say(f"No command {words[0]}.  {TITLE} help  lists them.")


def _register(name: str, run: Callable[[list[str]], None], usage: str, text: str, group: str,
              aliases: tuple[str, ...] = ()) -> None:
    _commands[name] = (run, usage, text, group)
    for alias in aliases:
        _aliases[alias] = name


_aliases: dict[str, str] = {}
_register("help", _cmd_help, "help [command|group]", "this list", "Help")
_register("find", _cmd_find, "find <words>", "item balances with those words in their name", "Items")
_register("give", _cmd_give, "give <#n|name|words> [rarity] [lvl N] [xN] [cryo]",
          "roll an item from a balance into your backpack", "Items")
_register("com", _cmd_com, "com <name> [alignment] [rarity] [lvl N] [xN]",
          "a class mod by name: mistress, queen, artificer lawful good...", "Items", ("classmod",))
_register("coms", _cmd_coms, "coms [all]", "the class mods your class can be given", "Items", ("classmods",))
_register("cryo", _cmd_cryo, "cryo <pistol|smg|shotgun|ar|sniper|launcher|grenade|nova|spike|relic|resist> [rarity] [lvl N] [xN]",
          "cryo gear", "Items")
_register("level", _cmd_level, "level [N]", "set your level (up or down)", "Character", ("lvl",))
_register("xp", _cmd_xp, "xp <amount>", "earn experience", "Character", ("exp",))
_register("op", _cmd_op, "op [N]", "overpower levels unlocked", "Character")
_register("points", _cmd_points, "points [N]", "skill points to spend", "Character", ("skillpoints",))
_register("respec", _cmd_respec, "respec", "reset your skills, points back", "Character")
for _name in ("money", "eridium", "seraph", "torgue"):
    _register(_name, _currency(_name), f"{_name} [N|+N|-N]", f"set or add {_name}", "Character",
              ("cash",) if _name == "money" else ())
_register("backpack", _cmd_backpack, "backpack [N]", "backpack slots", "Character")
_register("ammo", _cmd_ammo, "ammo", "refill all ammo and grenades", "Character")
_register("cosmetics", _cmd_cosmetics, "cosmetics [hunter] [list|unlock <x|all>|lock <x|all>|tps]",
          "a hunter's heads and skins (yours, or the one named)", "Cosmetics", ("cosmetic", "skins"))
_register("god", _cmd_god, "god [on|off]", "take no damage", "Helpers")
_register("heal", _cmd_heal, "heal", "full health and shield", "Helpers")
_register("cooldown", _cmd_cooldown, "cooldown", "action skill ready now", "Helpers", ("cd",))
_register("travel", _cmd_travel, "travel [station]", "list fast travel stations, or go to one", "Helpers", ("tp",))
_register("playthrough", _cmd_playthrough, "playthrough <tvhm|uvhm>", "unlock a playthrough", "Helpers", ("pt",))


def run_line(words: list[str]) -> None:
    """One `au` line, already split."""
    if not words:
        _cmd_help([])
        return
    name = words[0].lower()
    name = _aliases.get(name, name)
    entry = _commands.get(name)
    if entry is None:
        _say(f"No command {words[0]}.  {TITLE} help  lists them.")
        return
    try:
        entry[0](words[1:])
    except Refused as ex:
        _say(str(ex))
    except Exception as ex:  # noqa: BLE001 - a console command never takes the game down
        _say(f"{TITLE} {name}: {type(ex).__name__}: {ex}")


def _split(line: str) -> list[str]:
    try:
        words = shlex.split(line, posix=False)
    except ValueError:
        words = line.split()
    return [w.strip("\"'") for w in words]


def _on_command(args: Namespace) -> None:
    run_line(list(args.words))


vh = command(TITLE, _split, description="BL2 TPS Vault Hunters' console commands: vh help lists them.")(_on_command)
vh.add_argument("words", nargs=REMAINDER)
