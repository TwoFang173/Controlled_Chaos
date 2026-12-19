"""A TPS hunter's heads and skins: his default look built from the player's TPS, and fitted to his own slot.

In TPS a hunter's default head and skin are customizations (`GD_DefaultCustoms_MainGame.<Class>.Head_Default`,
carried in his Startup objects) that name a package the game loads when it puts them on him
(`CD_<Class>_Head_Default_SF`, `CD_<Class>_Skin_Default_SF`: the head mesh, its textures and material instances). In
BL2 those packages weren't built, and his customizations named TPS's own usage class, which BL2 lacks (`UsageFlags`
[None]): no head of his fitted him, and BL2 put its placeholder cube on his shoulders (measured 2026-10-18, Jack).

Now his class takes one of BL2's spare usages, his alone (core/roster.py), his customizations are given it (and lose
TPS's DLC customization set, which BL2's menus call unauthorized, as Aurelia's do), and his default look packages
are converted from TPS with the converter's `custom` kind. A body of his that comes with no head of his (a new character, a
class change, a save from before) is given his default head, BL2's own way (`InitiateCustomizationRequest`): that needs
his package to carry a license (core/roster.py; without one the request crashed the game). His default skin is what
his body wears already.

Every other head and skin of his (2026-10-31: 126 a hunter, each pack's too) is converted the same way, with his look
definitions, look items and drop pools carried into one package of his (converter/character.look_targets). They
unlock as in TPS (a profile bit each, moved past BL2's numbers: PACK_INDEX_OFFSETS), drop from BL2's reward sources
through his class identifier (give_drops, Aurelia's mapping), and `vh cosmetics` lists, unlocks and imports them.
"""

from __future__ import annotations

import copy
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from . import roster, timers

_RF_ROOTSET = 0x4000


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] looks: {msg}")


def _children(outer_path: str) -> list[UObject]:
    try:
        outer = unrealsdk.find_object("Object", outer_path)
    except ValueError:
        return []
    return [c for c in unrealsdk.find_all("CustomizationDefinition", exact=True) if c.Outer == outer]


# A customization's unlock is two bits of profile setting 300 at its ProfileEntryIndex (modules/baroness/classmods.py
# measured it). TPS numbers its hunters' 300-848, which BL2's own customizations (to 887) and the Doppelganger mod's
# (900-1028) already use: moved past them, fixed for good since a profile keeps its unlocks by number. TPS reuses
# numbers between packs (Jack's pack 429-506, the Holodome's 507-516 and the Baroness Pack's 519-622 all fall inside
# the base game's 300-611), which it keeps apart by DLC set; BL2 doesn't license those sets, so each pack moves by its
# own amount (2026-10-31: 181 numbers were shared, Wilhelm's Hyperion skin unlocking Jack's yellow one). The Baroness
# Pack's +681 is Aurelia's since her first release (1200-1303); the base game and the Claptastic Voyage (729-848) go
# +1100 (1400-1711, 1829-1948); Jack's pack and the Holodome +1600 (2029-2116). -1: always unlocked.
PACK_INDEX_OFFSETS = {"GD_AllCustoms_crocus": 681, "GD_DefaultCustoms_Crocus": 681,
                      "GD_AllCustoms_Quince": 1600, "GD_DefaultCustoms_Quince": 1600, "GD_AllCustoms_petunia": 1600}
OTHER_PACKS_OFFSET = 1100
TPS_INDEXES = (300, 999)


def pack_of(custom: UObject) -> str:
    """The top package a customization is in (its pack: `GD_AllCustoms_<pack>`)."""
    outer = custom.Outer
    while outer is not None and outer.Outer is not None:
        outer = outer.Outer
    return outer.Name if outer is not None else ""


# Every pack's top package of looks and of drop pools in our files (TPS's base-game ones renamed: they have BL2's names,
# converter/character.OWN_TOPS).
POOL_TOPS = ("GD_CustomItemPools_TPSMainGame", "GD_CustomItemPools_Quince", "GD_CustomItemPools_crocus",
             "GD_CustomItemPools_Marigold", "GD_CustomItemPools_petunia")
ALL_CUSTOMS = ("GD_AllCustoms_TPSMainGame", "GD_AllCustoms_Quince", "GD_AllCustoms_crocus", "GD_AllCustoms_Marigold",
               "GD_AllCustoms_petunia")


# Drops. A class's cosmetic drops hang off its class identifier (`CharacterCustomizations`): each entry pairs one of
# BL2's reward pools' keys with the class's own pool. TPS names a class's pools after the rewards they answer
# (`<Class>.BanditCommon` for `Rewards.BanditCommon`); TPS keys differ from BL2's, so the reward is found by name.
# TPS's numbered head rewards -> BL2's (in order; BL2's Head10 stays empty).
REWARDS = "GD_CustomItemPools_MainGame.Rewards"
HEAD_REWARDS = {f"{REWARDS}.Head{tps:03d}": f"{REWARDS}.Head{bl2}"
                for bl2, tps in enumerate((3, 4, 5, 6, 7, 8, 9, 11, 12), start=1)}
# TPS's seasonal rewards that have a BL2 Headhunter twin -> that pack's skin reward (keyed per class, like the main
# game's). Bloody Harvest is T.K. Baha's Bloody Harvest (Flax); Mercenary Day is How Marcus Saved Mercenary Day
# (Allium, its "Xmas" pools). Without the pack, its reward isn't resident and the entry is skipped. TPS's other
# sources (Snickit, Manufacturer Unity, Pandoracorn, the Claptastic Voyage, the Holodome) have none in BL2.
SEASONAL = {"BloodyHarvest": "GD_CustomItemPools_Flax.Rewards.FlaxSkins",
            "MercenaryDay": "GD_CustomItemPools_allium.Rewards.AlliumXmasSkins"}


def reward_of(pool_name: str) -> UObject | None:
    """BL2's reward pool a TPS cosmetic pool of this name answers, or None."""
    path = SEASONAL.get(pool_name) or HEAD_REWARDS.get(f"{REWARDS}.{pool_name}", f"{REWARDS}.{pool_name}")
    try:
        return unrealsdk.find_object("KeyedItemPoolDefinition", path)
    except ValueError:
        return None


def give_drops(class_id: UObject | None, cls: str) -> int:
    """His cosmetic drops on his class identifier: every pool of his (each pack's, `<pool top>.<cls>`) whose reward
    BL2 has. Idempotent; returns how many entries."""
    if class_id is None or not cls:
        return 0
    entries, keys = [], set()
    for top in POOL_TOPS:
        try:
            outer = unrealsdk.find_object("Object", f"{top}.{cls}")
        except ValueError:
            continue
        for pool in unrealsdk.find_all("ItemPoolDefinition", exact=True):
            if pool.Outer != outer:
                continue
            reward = reward_of(pool.Name)
            if reward is None or reward.Key in keys:
                continue
            keys.add(reward.Key)
            entries.append(unrealsdk.make_struct("CustomizationItemData", ItemPoolKey=reward.Key,
                                                 CustomizationItemPool=pool))
    old = [(e.ItemPoolKey, e.CustomizationItemPool) for e in class_id.CharacterCustomizations]
    if entries and old != [(e.ItemPoolKey, e.CustomizationItemPool) for e in entries]:
        class_id.CharacterCustomizations = entries
    world_looks(class_id, cls)
    return len(entries)


# World drops for the looks no BL2 reward answers (2026-11-18, the user's ask): his Claptastic Voyage and Holodome
# looks and TPS's Snickit, Manufacturer Unity and Pandoracorn skins, 25 a hunter. BL2's world drop (Pool_GunsAndGear,
# what enemies and chests roll) has five cosmetic rewards at legendary weight, each giving the player's class its own
# skin: a reward holds every class's pool for its key, filled by the game at the session's first game start, and the
# player's class's pool is rolled. His 25 go into his own pool of each of the five, beside his skin: a sixth of those
# drops are one of his 25 (WORLD_SHARE), as a sixth reward of the same weight would have given. BL2's classes and the
# world pool are untouched. Measured 2026-11-18: the game fills each reward again at every map load (before the map's
# InitGame: the main menu's with every class's pool, a game's with the classes playing), and leaves out a class pool
# that isn't as loaded - a reward the mod made stayed empty, and his pool with the 25 added (or nested, or a pool of
# the mod's in its place) was left out, his five skins then dropping nothing. So after each map starts (_apply) his
# pools take the 25 and are put back in the five rewards. A reward's entry is weighted by an initialization the game
# makes per class (1 for a player of that class, 0 otherwise: a PlayerClassAttributeValueResolver), his own entry too
# (_class_weight).
# TPS gives these looks by mission, never as a drop: their items are in his built files but nothing names them, and the
# game discards them after load; keep_look_items keeps every look item as his files load (loading a file again to get
# them back left his pools out of the rewards too).
WORLD_POOL = "GD_Itempools.GeneralItemPools.Pool_GunsAndGear"
WORLD_SHARE = 0.2                           # his 25 beside his own skin, in each of the five: 1 in 6 of them
APPLY_AFTER = 0.5                           # seconds after a map starts: the game's fill is done before it starts


def _pool_items(pool: UObject | None, seen: set[UObject] | None = None) -> set[UObject]:
    """The looks a pool can give (through nested pools)."""
    seen = set() if seen is None else seen
    out: set[UObject] = set()
    if pool is None or pool in seen:
        return out
    seen.add(pool)
    for entry in pool.BalancedItems:
        if entry.ItmPoolDefinition is not None:
            out |= _pool_items(entry.ItmPoolDefinition, seen)
        inv = getattr(entry.InvBalanceDefinition, "InventoryDefinition", None) if entry.InvBalanceDefinition else None
        look = getattr(inv, "CustomizationDef", None) if inv is not None else None
        if look is not None:
            out.add(look)
    return out


def _entry(balance: UObject | None = None, pool: UObject | None = None, weight: float = 1.0) -> Any:
    return unrealsdk.make_struct(
        "BalancedInventoryData", ItmPoolDefinition=pool, InvBalanceDefinition=balance, bDropOnDeath=True,
        Probability=unrealsdk.make_struct("AttributeInitializationData", BaseValueConstant=weight,
                                          BaseValueAttribute=None, InitializationDefinition=None,
                                          BaseValueScaleConstant=1.0))


def _world_rewards() -> dict[int, UObject]:
    """The rewards in BL2's world drop, by key."""
    world = _find_any("ItemPoolDefinition", WORLD_POOL)
    return {int(e.ItmPoolDefinition.Key): e.ItmPoolDefinition for e in (world.BalancedItems if world else ())
            if e.ItmPoolDefinition is not None and e.ItmPoolDefinition.Class.Name == "KeyedItemPoolDefinition"}


_world: dict[str, tuple[UObject, list[UObject]]] = {}    # class -> (his class identifier, his 25's balances)
_extras_looks: dict[str, set[UObject]] = {}              # class -> his 25 (not counted as dropped by his own pools)
_worlded: set[str] = set()


def world_looks(class_id: UObject | None, cls: str) -> int:
    """His looks no reward answers, found and kept for BL2's world drop; they join his pools after the game starts
    (_apply). Idempotent; returns how many looks."""
    entry = next(((n, o) for n, (_d, _u, o) in HUNTERS.items() if o and o[0].split(".")[-1] == cls), None)
    if class_id is None or entry is None:
        return 0
    dropped: set[UObject] = set()
    for e in class_id.CharacterCustomizations:
        dropped |= {c for c in _pool_items(e.CustomizationItemPool) if c not in _extras_looks.get(cls, set())}
    left = {c for c in customizations(entry[0]) if c not in dropped}
    balances = {}
    for balance in unrealsdk.find_all("InventoryBalanceDefinition", exact=True):
        inv = balance.InventoryDefinition
        look = getattr(inv, "CustomizationDef", None) if inv is not None else None
        if look in left and look not in balances:
            balances[look] = balance
    if not balances:
        return 0
    _extras_looks[cls] = set(balances)
    _world[cls] = (class_id, sorted(balances.values(), key=lambda b: b.Name))
    if cls not in _worlded:
        _worlded.add(cls)
        _log(f"{entry[0]}: {len(balances)} of {len(left)} looks without a reward kept for the world drop")
    _apply(cls)
    return len(balances)


def _apply(cls: str) -> int:
    """His 25 in his pool of each world-drop reward, and that pool in the reward (the game's fill at this map's load
    left it out). Idempotent; returns how many rewards were given his pool back."""
    class_id, added = _world.get(cls, (None, []))
    rewards = _world_rewards()
    if class_id is None or not added or not rewards:
        return 0
    put = 0
    for e in class_id.CharacterCustomizations:
        reward, pool = rewards.get(int(e.ItemPoolKey)), e.CustomizationItemPool
        if reward is None or pool is None:
            continue
        his = [copy.copy(x) for x in pool.BalancedItems if x.InvBalanceDefinition not in added]
        if len(his) == len(pool.BalancedItems):
            weight = WORLD_SHARE * len(his) / len(added)
            pool.BalancedItems = [*his, *[_entry(balance=b, weight=weight) for b in added]]
        entries = list(reward.BalancedItems)
        if entries and not any(r.ItmPoolDefinition == pool for r in entries):
            entry = copy.copy(entries[0])
            entry.ItmPoolDefinition = pool
            weight = copy.copy(entry.Probability)
            weight.InitializationDefinition = _class_weight(class_id, entries[0].Probability.InitializationDefinition)
            entry.Probability = weight
            reward.BalancedItems = [*[copy.copy(r) for r in entries], entry]
            put += 1
    return put


def _gate_of(init: UObject | None) -> UObject | None:
    """The class identifier a reward entry's weighting is for (None if it isn't one of those)."""
    attribute = init.ValueFormula.Multiplier.BaseValueAttribute if init is not None else None
    chain = list(attribute.ValueResolverChain) if attribute is not None else []
    return chain[0].PlayerClassId if chain and chain[0].Class.Name == "PlayerClassAttributeValueResolver" else None


def _class_weight(class_id: UObject, like: UObject | None) -> UObject | None:
    """The game's weighting for his entries (1 for a player of his class), or one made the same way as `like`'s."""
    for init in unrealsdk.find_all("AttributeInitializationDefinition", exact=True):
        if _gate_of(init) == class_id:
            return _keep(init)
    if _gate_of(like) is None:
        return None
    init = _keep(unrealsdk.construct_object("AttributeInitializationDefinition", like.Outer))
    attribute = unrealsdk.construct_object("AttributeDefinition", init)
    context = unrealsdk.construct_object("PlayerControllerAttributeContextResolver", attribute)
    value = unrealsdk.construct_object("PlayerClassAttributeValueResolver", attribute)
    value.PlayerClassId = class_id
    attribute.bIsSimpleAttribute = True
    attribute.ContextResolverChain = [context]
    attribute.ValueResolverChain = [value]
    formula = copy.copy(like.ValueFormula)
    multiplier = copy.copy(formula.Multiplier)
    multiplier.BaseValueAttribute = attribute
    formula.Multiplier = multiplier
    init.ValueFormula = formula
    return init


def _apply_all() -> None:
    for cls in list(_world):
        _apply(cls)


@hook("Engine.WorldInfo:NotifyMatchStarted", Type.POST)
def _map_started(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _world:
        timers.after(APPLY_AFTER, _apply_all)


def keep_look_items() -> int:
    """Every look item loaded (its balance and definition) kept from the game's clean-up: call right after a file of
    looks loads. Returns how many were newly kept."""
    kept = 0
    for balance in unrealsdk.find_all("InventoryBalanceDefinition", exact=True):
        inv = balance.InventoryDefinition
        if inv is None or inv.Class.Name != "UsableCustomizationItemDefinition" or int(balance.ObjectFlags) & _RF_ROOTSET:
            continue
        _keep(balance), _keep(inv)
        kept += 1
    return kept


def _find_any(cls_name: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls_name, path)
    except ValueError:
        return None


def _keep(obj: UObject) -> UObject:
    flags = int(obj.ObjectFlags)
    if not flags & _RF_ROOTSET:
        obj.ObjectFlags = flags | _RF_ROOTSET
    return obj


def profile_index(tps_index: int, pack: str) -> int:
    """Where a TPS customization's unlock bits live in BL2: its TPS number moved by its pack's amount."""
    if TPS_INDEXES[0] <= tps_index <= TPS_INDEXES[1]:
        return tps_index + PACK_INDEX_OFFSETS.get(pack, OTHER_PACKS_OFFSET)
    return tps_index


def all_outers(outers: tuple[str, ...]) -> tuple[str, ...]:
    """His default customizations' outers and every group of his looks (each pack's): `GD_AllCustoms_*.<Class>`."""
    cls = outers[0].split(".")[-1] if outers else ""
    return tuple(dict.fromkeys((*outers, *(f"{top}.{cls}" for top in ALL_CUSTOMS)))) if cls else outers


def fit(usage: str, outers: tuple[str, ...]) -> int:
    """His customizations (his defaults and every head and skin of his) on his usage, at their BL2 unlock numbers,
    without TPS's DLC set, and kept. Returns how many."""
    try:
        usage_class = unrealsdk.find_class(usage)
    except ValueError:
        _log(f"no usage class {usage}")
        return 0
    fitted = 0
    for outer in all_outers(outers):
        for custom in _children(outer):
            if list(custom.UsageFlags) != [usage_class]:
                custom.UsageFlags = [usage_class]
            index = int(custom.ProfileEntryIndex)
            if TPS_INDEXES[0] <= index <= TPS_INDEXES[1]:      # still TPS's number (a moved one is 981 or more)
                custom.ProfileEntryIndex = profile_index(index, pack_of(custom))
            custom.DlcCustomizationSetDef = None
            flags = int(custom.ObjectFlags)
            if not flags & _RF_ROOTSET:
                custom.ObjectFlags = flags | _RF_ROOTSET
            fitted += 1
    return fitted


HUNTERS: dict[str, tuple[str, str, tuple[str, ...]]] = {}     # his name, lower case -> (name, usage, every outer)


def register_hunter(name: str, usage: str, outers: tuple[str, ...]) -> None:
    """A hunter whose heads and skins `vh cosmetics` lists, unlocks and matches to The Pre-Sequel's profile."""
    HUNTERS[name.lower()] = (name, usage, all_outers(outers))


def tps_index(custom: UObject) -> int:
    """The TPS number a customization's moved unlock number came from (profile_index undone)."""
    index, offset = int(custom.ProfileEntryIndex), PACK_INDEX_OFFSETS.get(pack_of(custom), OTHER_PACKS_OFFSET)
    if TPS_INDEXES[0] + offset <= index <= TPS_INDEXES[1] + offset:
        return index - offset
    return index


def customizations(name: str) -> list[UObject]:
    """A registered hunter's heads and skins that have an unlock of their own (index -1 is always his), in order."""
    entry = HUNTERS.get(name.lower())
    if entry is None:
        return []
    out = [c for outer in entry[2] for c in _children(outer) if int(c.ProfileEntryIndex) >= 0]
    return sorted(out, key=lambda c: int(c.ProfileEntryIndex))


def hunter_of(pc: UObject | None) -> str | None:
    """The registered hunter the player is playing (by his class's usage), or None."""
    klass = getattr(pc, "PlayerClass", None) if pc is not None else None
    usages = {u.Name for u in getattr(klass, "EligibleUsage", ()) if u is not None} if klass is not None else set()
    return next((key for key, (_n, usage, _o) in HUNTERS.items() if usage.split(".")[-1] in usages), None)


def step(name: str, usage: str, outers: tuple[str, ...], class_id: Any = None) -> Any:
    """The setup step that fits his customizations (once his Startup objects are loaded) and gives his class
    identifier (`class_id()`, when given) his cosmetic drops."""
    from .setup import Step  # noqa: PLC0415

    use_defaults(usage, outers)
    register_hunter(name, usage, outers)

    def run() -> bool:
        count = fit(usage, outers)
        dressed = dress_new_characters(usage)
        drops = give_drops(class_id() if class_id is not None else None, outers[0].split(".")[-1] if outers else "")
        _log(f"{name}: {count} customizations on {usage}, {drops} cosmetic drops; {dressed} new-character saves "
             "given his default look")
        return True

    return Step("world", f"{name}'s heads and skins", run)


_undressed: set[str] = set()                    # usages whose defaults weren't resident when asked (said once)
_defaults: dict[str, tuple[str, ...]] = {}       # usage class name -> his default customizations' paths
# Only his head is asked for: his body already wears his default skin (its materials are in his streaming package), and
# asking for the skin crashed the game - its package carries those same materials and textures again, under the
# paths his body's are already loaded at (2026-10-18; the head's request works, with his license).
TYPES = ("CustomizationType_Head",)


def use_defaults(usage: str, outers: tuple[str, ...]) -> None:
    """Remember a hunter's defaults (`<outer>.Head_Default`, `.Skin_Default`) for his usage."""
    _defaults[usage] = tuple(f"{o}.{n}" for o in outers for n in ("Head_Default", "Skin_Default"))


def dress_new_characters(usage: str) -> int:
    """His default head and skin in his new-character saves (his class's `Profile_*`, its level-30 copy), and his
    default skin without a package to load. Returns how many saves were given them.

    New Game's class select builds a 3D stand-in of the class clicked from that save, and waits until the stand-in
    has a head and a skin before it leaves "Loading...". BL2's own saves name none, and BL2 then uses the class's
    defaults; for his class it found none, so the screen waited for good (the class-select hang, 2026-10-28: every
    TPS hunter; Aurelia's are found through her customization pools). With both in the save the stand-in is built.
    His default skin's package carries his body's materials again under the paths they're already loaded at:
    loading it crashed the game on entering a map (2026-10-18, and again with the stand-in's skin, 2026-10-28). His
    body wears that skin already, so the skin names no package and nothing is loaded for it."""
    try:
        usage_class = unrealsdk.find_class(usage)
    except ValueError:
        return 0
    paths = _defaults.get(usage, ())
    found = {}
    for path in paths:
        try:
            found[path.rpartition(".")[2]] = unrealsdk.find_object("CustomizationDefinition", path)
        except ValueError:
            pass
    head, skin = found.get("Head_Default"), found.get("Skin_Default")
    if head is None or skin is None:
        _log(f"{usage}: no default head or skin found ({paths}): New Game can't show him")
        return 0
    skin.PackageName = ""
    dressed = 0
    for save in unrealsdk.find_all("PlayerSaveGame", exact=True):
        klass = save.PlayerClassDefinition
        if klass is None or not roster.is_ours(klass) or usage_class not in list(klass.EligibleUsage):
            continue
        applied = list(save.AppliedCustomizations)
        if applied[0] is None and applied[1] is None:
            save.AppliedCustomizations = [head, skin, *applied[2:]]
            dressed += 1
    return dressed


def _fits(custom: UObject | None, usage_class: UObject) -> bool:
    return custom is not None and usage_class in list(custom.UsageFlags)


def give_defaults(pc: UObject | None) -> int:
    """His default head and skin, where the body wears none of his. Returns how many were asked for."""
    pawn = getattr(pc, "Pawn", None) if pc is not None else None
    klass = getattr(pc, "PlayerClass", None) if pc is not None else None
    if pawn is None or klass is None or not roster.is_ours(klass) or not list(klass.EligibleUsage):
        return 0
    usage_class = list(klass.EligibleUsage)[0]
    paths = _defaults.get(usage_class.Name, ())
    asked = 0
    for kind in TYPES:
        worn = pawn.GetDesiredCustomizationOfType(unrealsdk.find_class(kind))
        if _fits(worn, usage_class):
            continue
        want = next((p for p in paths if p.endswith("Head_Default" if kind.endswith("Head") else "Skin_Default")), None)
        try:
            custom = unrealsdk.find_object("CustomizationDefinition", want) if want else None
        except ValueError:
            custom = None
        if custom is not None:
            pc.PlayerReplicationInfo.InitiateCustomizationRequest(custom)
            asked += 1
    if asked:
        _log(f"{klass.Name}: his default look put on ({asked})")
    return asked


@hook("WillowGame.CharacterSelectionReduxGFxMovie:UpdatePlayerSaveGameFromSelectedCharacter")
def _before_class_select_save(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # The class select copies the clicked class's new-character save here. At the setup step his saves may not be
    # ours yet, and the level-30 ones are built later (core/boost.py), so they're dressed again here. Idempotent.
    for usage in _defaults:
        dress_new_characters(usage)


@hook("WillowGame.WillowPawn:PossessedBy", Type.POST)
def _spawned(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    pc = args.C
    if pc is not None and hasattr(pc, "PlayerReplicationInfo") and roster.is_ours(getattr(pc, "PlayerClass", None)):
        timers.after(0.5, lambda ref=WeakPointer(pc): give_defaults(ref()))   # once his own look has had its turn


# His pawn has a second, owner-only body and head: the figure the status menus show you. BL2 dresses only the world
# ones for him: the owner-only head kept TPS's placeholder (CubeForCode) and the owner-only body no material at all -
# headless in the inventory and skills menus (Nexus 1175592, 1176352), Claptrap a flat blue frame with no shell
# (1175116); measured 2026-11-19 on New Game Athena and Claptrap. The game makes that figure as a status menu opens
# and drops it when it closes: it gets the world ones' meshes and materials as the menu's movie starts.


# The mod's own pieces hung on a hunter (Nisha's whip, Athena's Aspis in first person) are owner-only skeletal meshes
# too, and stay among his components after they are taken off: taken for the figure, one was given his body mesh under
# the whip's anim tree, and the game stopped on an array assertion the next time the inventory opened (in 0.7.0: a
# melee of Nisha's, or Athena's Aspis, then the inventory; found 2026-11-20). They are named as they are made
# (`part_name`) and the figure leaves them alone.
PART_PREFIX = "BL2TPS_"
_parts = [0]


def part_name(kind: str) -> str:
    """A name for a component of the mod's own, unique in this game: the figure skips it."""
    _parts[0] += 1
    return f"{PART_PREFIX}{kind}_{_parts[0]}"


def own_figure(pawn: UObject | None) -> int:
    """His owner-only head and body dressed as his world ones (see above). Returns how many parts were fixed."""
    if pawn is None or pawn.Mesh is None:
        return 0
    parts = [c for c in pawn.AllComponents if c is not None and c.Class.Name in
             ("SkeletalMeshComponent", "CustomSkeletalMeshComponent") and not str(c.Name).startswith(PART_PREFIX)]
    fixed = 0
    # Each world part has its owner-only twin, made in the same order: Wilhelm's body is four parts (body, arm,
    # shoulder, legs), and dressing every twin as the first gave his figure four torsos and no legs (2026-11-20).
    # A part that moves with another (its ParentAnimComponent: his arm with his body) has its twin move with that
    # one's twin; dressed alone, his shoulder and arm floated apart from his figure.
    twin_of: dict[int, UObject] = {}
    pairs: list[tuple[UObject, UObject]] = []
    for kind in ("SkeletalMeshComponent", "CustomSkeletalMeshComponent"):
        worlds = [c for c in parts if c.Class.Name == kind and c.bOwnerNoSee and c.SkeletalMesh is not None
                  and c.SkeletalMesh.Name != "CubeForCode"]
        # his own figure's parts only: the guns he holds are drawn on it with owner-only skeletal meshes too (their
        # Outer is the gun), and dressing one as his body (its anim tree a gun's) left Nisha's figure a floating gun
        # and stopped the game on an array assertion (with a gun in hand; 0.7.0 too, found 2026-11-20)
        twins = [c for c in parts if c.Class.Name == kind and c.bOnlyOwnerSee and c.Outer == pawn]
        for world, comp in zip(worlds, twins):
            twin_of[world._get_address()] = comp
            pairs.append((world, comp))
    for world, comp in pairs:
        changed = False
        if comp.SkeletalMesh != world.SkeletalMesh:
            comp.SetSkeletalMesh(world.SkeletalMesh)
            changed = True
        materials = list(world.Materials)
        if list(comp.Materials) != materials:
            for index, material in enumerate(materials):
                comp.SetMaterial(index, material)
            changed = True
        fixed += changed
    for world, comp in pairs:
        parent = getattr(world, "ParentAnimComponent", None)
        twin_parent = twin_of.get(parent._get_address()) if parent is not None else None
        if twin_parent is not None and comp.ParentAnimComponent != twin_parent:
            comp.SetParentAnimComponent(twin_parent)
            fixed += 1
    return fixed


def _pawn_is_ours(pawn: UObject | None) -> bool:
    controller = getattr(pawn, "Controller", None) if pawn is not None else None
    return roster.is_ours(getattr(controller, "PlayerClass", None)) if controller is not None else False


@hook("WillowGame.StatusMenuExGFxMovie:Start", Type.POST)
def _status_menu(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # the game makes the figure as the menu's movie starts (and drops it when the menu closes): dressed then
    controller = obj.GetPrimaryPlayerWPC()
    pawn = getattr(controller, "Pawn", None) if controller is not None else None
    if _pawn_is_ours(pawn):
        try:
            own_figure(pawn)
        except Exception as ex:  # noqa: BLE001 - a menu figure is never worth a menu
            _log(f"menu figure not dressed: {type(ex).__name__}: {ex}")


# The menus' stand-ins (the main menu's character, New Game's class select, the status menus' 3D figure). BL2 builds a
# stand-in, then loads its head and skin and hands each to it (PlayerStandIn.CustomizationApplied); it shows once both
# have come. For a TPS hunter they never come (measured 2026-11-19: Aurelia's arrive, his don't, even with his look's
# data already in memory and its package in the cooked folder), so his stand-in stayed hidden - the main menu and class
# select showed no one (Nexus bugs 1175594, 1175598) - or, given his look by hand, wore TPS's placeholder head mesh
# (CubeForCode: "missing heads", 1175592, 1176352; Claptrap's blue cube). So the mod hands them over itself as the
# stand-in initializes: his head's and skin's data from their packages (`<package>.<look name without its type>`),
# kept, and the head mesh put on. His default skin has no package (loading it crashed the game: its materials are his
# body's, already loaded at the same paths), so its data is made here from those same materials.
_STAND_IN_TYPES = ("CustomizationType_Head", "CustomizationType_Skin")
_dressed: set[str] = set()


def _ours(custom: UObject | None) -> bool:
    """A look of a TPS hunter's own (not Aurelia's: her stand-ins get theirs)."""
    usages = {u.split(".")[-1] for k, (_n, u, _o) in HUNTERS.items() if k != "aurelia"}
    return custom is not None and any(u is not None and u.Name in usages for u in custom.UsageFlags)


def _look_data(custom: UObject) -> UObject | None:
    """A look's data (CustomizationData_Head/_Skin), loaded from its package and kept."""
    package = str(custom.PackageName)
    if not package or package == "None":
        return None
    path = f"{package}.{custom.Name.split('_', 1)[-1]}"
    data = _find_any("Object", path)
    if data is None:
        try:
            unrealsdk.load_package(f"{package}_SF")
        except Exception:  # noqa: BLE001 - a pack's look whose file isn't built
            return None
        data = _find_any("Object", path)
    return _keep(data) if data is not None else None


def _first_material(mesh: UObject | None) -> UObject | None:
    return next((m for m in (mesh.Materials if mesh is not None else ()) if m is not None), None)


def _default_skin_data(skin: UObject, head_data: UObject | None, body_mesh: UObject | None) -> UObject | None:
    usage = next((u for u in skin.UsageFlags if u is not None), None)
    name = f"BL2TPS_StandInSkin_{usage.Name if usage is not None else skin.Outer.Name}"
    data = _find_any("CustomizationData_Skin", f"{skin.Outer._path_name()}.{name}")
    if data is None:
        data = _keep(unrealsdk.construct_object("CustomizationData_Skin", skin.Outer, name))
    data.MyDefinition = skin
    data.BodyMaterial = _first_material(body_mesh)          # his body mesh carries his default skin's material
    data.HeadMaterial = _first_material(getattr(head_data, "HeadMesh", None) if head_data is not None else None)
    return data if data.BodyMaterial is not None else None


def dress_stand_in(stand_in: UObject | None) -> bool:
    """His stand-in's head and skin, handed over and put on (see above). True if it was his."""
    if stand_in is None or stand_in.PlayerMeshComp is None:
        return False
    head, skin = (stand_in.GetDesiredCustomizationOfType(unrealsdk.find_class(t)) for t in _STAND_IN_TYPES)
    if not _ours(head) and not _ours(skin):
        return False
    head_data = _look_data(head) if head is not None else None
    skin_data = None
    if skin is not None:
        skin_data = _look_data(skin) or _default_skin_data(skin, head_data, stand_in.PlayerMeshComp.SkeletalMesh)
    if head_data is not None:
        stand_in.CustomizationApplied(head_data)
    if skin_data is not None:
        stand_in.CustomizationApplied(skin_data)
    mesh = getattr(head_data, "HeadMesh", None) if head_data is not None else None
    for comp in stand_in.AllComponents:
        if mesh is None or comp is None or comp.Class.Name != "CustomSkeletalMeshComponent" or comp.SkeletalMesh == mesh:
            continue
        materials = list(comp.Materials)
        comp.SetSkeletalMesh(mesh)
        for index, material in enumerate(materials):
            comp.SetMaterial(index, material)
    key = head.Name if head is not None else "?"
    if key not in _dressed:
        _dressed.add(key)
        _log(f"stand-in dressed: {head.Name if head else None} ({head_data is not None}), "
             f"{skin.Name if skin else None} ({skin_data is not None})")
    return True


@hook("WillowGame.PlayerStandIn:Initialize", Type.POST)
def _stand_in_ready(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    try:
        dress_stand_in(obj)
    except Exception as ex:  # noqa: BLE001 - a menu figure is never worth a menu
        _log(f"stand-in not dressed: {type(ex).__name__}: {ex}")


def arm_material(body_class: UObject | None, body_mesh: UObject | None) -> bool:
    """His first-person arms take his body's material when their mesh has none of its own. Returns True if given.

    TPS's arms meshes carry no material (`Skel_<Class>_Arms`: an empty slot); TPS's own skin code gives them one. In
    BL2 the hands' material chain a body builds at its spawn (its CustomizationArmsMaterialInstance, two run-time
    instances deep) then rested on nothing, and the first skin put on him re-parented into that chain and stopped the
    game in the hands' render (exe+0x7289f5; measured 2026-10-31: the same with Aurelia's skin on Athena, and on a
    body re-reading a recorded skin - a save load, a respawn). With his body's material at the bottom, a skin goes on
    his body, head and hands the game's own way: asked for, and read back from a save. Aurelia's arms have their own
    material, BL2's classes too: they are left as they are."""
    hands = getattr(body_class, "FirstPersonHands", None) if body_class is not None else None
    arms = hands.SkeletalMesh if hands is not None else None
    if arms is None or any(m is not None for m in arms.Materials) or body_mesh is None:
        return False
    body = next((m for m in body_mesh.Materials if m is not None), None)
    if body is None:
        return False
    arms.Materials = [body]
    _log(f"{arms.Name}: his body's material for his arms ({body.Name})")
    return True


# Claptrap's arm-and-wheel materials (his skins' BodyMaterial, the body and first-person arms both draw them) rest on
# TPS's own player master, Master_Player_Prototype, which BL2 draws as a flat lilac (his hand "untextured": the
# user, 2026-11-20). BL2's Master_Player takes the same parameters (p_Diffuse, p_Normal, p_Masks, the colours) and draws
# them: measured, re-parented his hand shows its metal and red trim.
TPS_ONLY_MASTERS = frozenset({"Master_Player_Prototype"})
BL2_PLAYER_MASTER = "Common_Materials.Player.Master_Player"


def fit_masters(*materials: UObject | None) -> int:
    """Material instances resting on a TPS-only player master put on BL2's (idempotent). Returns how many."""
    fitted = 0
    for material in materials:
        parent = getattr(material, "Parent", None)
        if parent is None or parent.Name not in TPS_ONLY_MASTERS:
            continue
        try:
            master = unrealsdk.find_object("Material", BL2_PLAYER_MASTER)
        except ValueError:
            return fitted
        material.SetParent(master)
        fitted += 1
        _log(f"{material.Name}: on BL2's player master (was {parent.Name})")
    return fitted


def fit_orphans(paths: tuple[str, ...]) -> int:
    """Material instances whose TPS master BL2 lacks altogether (the build left their parent None: they drew as the
    engine's flat default) put on BL2's player master, which takes TPS's p_Diffuse/p_Normal/p_Masks. Wilhelm's Wolf
    and Saint (Master_CreatureEthereal: "texture less", the user, 2026-11-20). Returns how many were fitted now."""
    fitted = 0
    for path in paths:
        try:
            material = unrealsdk.find_object("MaterialInstanceConstant", path)
        except ValueError:
            continue
        if material.Parent is None:
            material.SetParent(unrealsdk.find_object("Material", BL2_PLAYER_MASTER))
            fitted += 1
            _log(f"{material.Name}: on BL2's player master (its TPS master isn't in BL2)")
    return fitted


@hook("WillowGame.CustomizationData_Skin:ApplyCustomization")
def _skin_applied(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    try:
        fit_masters(getattr(obj, "BodyMaterial", None), getattr(obj, "HeadMaterial", None))
    except Exception as ex:  # noqa: BLE001 - a look is never worth a skin
        _log(f"skin master not fitted: {type(ex).__name__}: {ex}")


def _before_looks(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # once his body class is chosen (BodySelectClass) and before it is applied, his looks after it (in that order:
    # dev/spawn_trace.py; at PostBeginPlay the body class isn't his yet), on every machine a body comes up on (a
    # co-op guest's game builds its own copy of each body). Idempotent.
    try:
        mesh = obj.Mesh.SkeletalMesh if obj.Mesh is not None else None
        if mesh is not None:
            fit_masters(*mesh.Materials)
        arm_material(getattr(obj, "BodyClass", None), mesh)
    except Exception as ex:  # noqa: BLE001 - a look is never worth a body
        _log(f"arms material not given: {type(ex).__name__}: {ex}")


_after_body_select = hook("WillowGame.WillowPlayerPawn:BodySelectClass", Type.POST)(_before_looks)
_before_body_values = hook("WillowGame.WillowPlayerPawn:ApplyBodyClassStartingValues", Type.PRE)(_before_looks)


HOOKS = (_before_class_select_save, _spawned, _after_body_select, _before_body_values, _map_started,
         _stand_in_ready, _status_menu, _skin_applied)
