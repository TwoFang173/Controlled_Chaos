"""Python for her TPS-only skill behaviours (M5; RESEARCH.md §6.14).

The `skills` build keeps her behaviour graphs whole: each TPS-only behaviour becomes a BL2 `Behavior_DebugMessage`
that does nothing and passes on (`tools/tps2bl2.py` BEHAVIOR_SUBSTITUTES). The stubs keep their TPS export names,
so one hook on that class's ApplyBehaviorToContext runs Python exactly where her graph ran TPS's code, with the same
context objects. The stub itself still runs (it only passes on), so the graph carries on as in TPS.

Measured 2026-10-01: Silver Lining's stub gets the killing weapon as its context and the skill as its self object.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import unrealsdk
from mods_base import SpinnerOption, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from .. import cryo
from ..core import actors, calls

HER_PACKAGES = ("Crocus_Baroness_",)


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] behaviours: {msg}")


def _is(obj: Any, cls: str) -> bool:
    return obj is not None and obj.Class._inherits(unrealsdk.find_class(cls))


# --- OzBehavior_AddAmmoToClip (Silver Lining) ------------------------------------------------------------------
# TPS's behaviour calls its WillowWeapon.AddAmmoToClip(Amount, TakeFromPool), a script function (decoded from TPS's
# WillowGame.upk): with TakeFromPool off it adds the rounds to the ammo pool, then raises the magazine by as many,
# capped at the magazine size, and tells the owner's client (ClientSetReloadCounts). BL2 has every piece of that.
# Silver Lining's stub carries TPS's AmmoToAdd = 1 and TakeFromPool = False (BL2 drops the TPS-only properties).
# BL2 has guns TPS's snipers don't: a shot of an E-tech sniper or of the Pitchfork takes two rounds (`ShotCost`).
# With one round back the magazine still went down at every critical kill, which read as the skill not working
# (a player's report, 2026-10-07: "doesn't return a bullet to the mag"; measured on each kind of sniper, RESEARCH.md
# §6.89). Since 0.6.4 the killing shot's own cost comes back: one round for every other gun, as before.
AMMO_TO_ADD = {"SilverLining": 1}
LAUNCHER = 5            # EWeaponType.WT_RocketLauncher; "does not work with Rocket Launchers"
# TPS itself gives one round whatever the shot took (its graph's number, and its script adds what it is given), so
# which of the two it is here is the player's to say. The user, 2026-10-07: "Keep it, but add a setting", with these
# names. The description fits the options menu's three lines.
ADD_ONE, ADD_ALL = "Add 1 Bullet", "Add All Consumed"
silver_lining_option = SpinnerOption(
    "Silver Lining Crit", ADD_ALL, [ADD_ONE, ADD_ALL], wrap_enabled=True,
    description=("Add 1 Bullet: a critical kill gives one round back, as in The Pre-Sequel. Add All Consumed: every "
                 "round the killing shot took (an E-tech sniper's two)."))
OPTIONS = (silver_lining_option,)


def _weapon_type(weapon: Any) -> int | None:
    definition = weapon.DefinitionData.WeaponTypeDefinition
    return int(definition.WeaponType) if definition is not None else None


def add_ammo_to_clip(weapon: Any, amount: int, take_from_pool: bool = False) -> int:
    """TPS's WillowWeapon.AddAmmoToClip, in BL2 terms. Returns the rounds added to the magazine."""
    clip = int(weapon.ClipSize)
    loaded = int(weapon.ReloadCnt)
    if take_from_pool:
        amount = min(amount, int(weapon.GetAmmoNotInClip()) if hasattr(weapon, "GetAmmoNotInClip") else amount)
    else:
        weapon.AddAmmo(amount)
    added = min(clip - loaded, amount)
    weapon.ReloadCnt = max(0, min(clip, loaded + amount))
    weapon.ClientSetReloadCounts(weapon.LastReloadCnt, weapon.ReloadCnt)
    return added


def shot_cost(weapon: Any) -> int:
    """The rounds one shot of this gun takes from its magazine (1 for most; 2 for E-tech snipers and the like)."""
    try:
        return max(1, int(weapon.ShotCost))
    except (AttributeError, TypeError, ValueError):
        return 1


def _ammo_to_clip(stub: UObject, args: WrappedStruct, skill_name: str) -> None:
    weapon = args.ContextObject
    if not _is(weapon, "WillowWeapon") or _weapon_type(weapon) == LAUNCHER:
        return
    amount = AMMO_TO_ADD.get(skill_name, 1)
    if silver_lining_option.value == ADD_ALL:
        amount = max(amount, shot_cost(weapon))
    add_ammo_to_clip(weapon, amount)


# --- OzBehavior_ArrayAt in Magic Bullet: the healing nova's walk over all players -------------------------------
# Her graph (read with tools/bpdgraph.py --vars) on a sniper crit: her distance to the enemy over
# Att_MagicBullet_MaxDistance (2000) is DistanceMod, capped at 0.99. 1 - DistanceMod drives her own regeneration
# (BL2 data: MagicBullet_Active). Then OzBehavior_ArrayAt walks AllPlayers, her included: each player within
# Att_MagicBullet_NovaRadius (768) of the enemy gets a Second Wind if injured, otherwise healing (DmgType_Healing_Impact,
# skill source) of Att_MagicBullet_MaxHealing (25%) x DistanceMod x their max health, so "more the further you are".
# BL2 has no ArrayAt: its stub runs once per crit with the skill as context (measured), the graph's own loop stops
# there, and Python walks the players. The enemy comes from the crit itself (`_last_crit`, see `_note_crit`).
NOVA_RADIUS = 768.0
NOVA_MAX_DISTANCE = 2000.0
NOVA_MAX_MOD = 0.99
NOVA_MAX_HEALING = 0.25
HEALING = "GD_Healing.DamageType.DmgType_Healing_Impact"
_last_crit: dict[str, tuple[WeakPointer, float]] = {}   # controller path -> (enemy, game time); weak: enemies get freed


def _distance(a: Any, b: Any) -> float:
    return ((a.X - b.X) ** 2 + (a.Y - b.Y) ** 2 + (a.Z - b.Z) ** 2) ** 0.5


def _heal(pawn: Any, amount: float, pc: Any) -> None:
    definition = unrealsdk.find_object("WillowDamageTypeDefinition", HEALING)
    if actors.parent_of(pawn) is not None:           # never a call of ours into a body that rides on another
        return
    pipe = pawn.GetDamagePipeline(InDamageTypeDef=definition, InImpactDef=None, inCanHitFriendly=True, InHitObject=None)
    zero = unrealsdk.make_struct("Vector", X=0.0, Y=0.0, Z=0.0)
    try:
        # calls.script: the SDK's native mark off for this call, so whatever the hit sets off (a death
        # explosion, a body riding on another) calls TakeDamage again safely (RESEARCH 6.111; Nexus 1157613)
        calls.script(pawn.TakeDamage, Damage=float(amount), InstigatedBy=pc, HitLocation=pawn.Location, Momentum=zero,
                        DamageType=unrealsdk.find_class("WillowDmgSource_Skill"),
                        HitInfo=unrealsdk.make_struct("TraceHitInfo"), DamageCauser=None, Pipeline=pipe)
    finally:
        if pipe is not None:
            pawn.ReleaseDamagePipeline(pipe)


def _players(pc: Any) -> list[Any]:
    gri = pc.WorldInfo.GRI
    pawns = []
    for pri in (gri.PRIArray if gri is not None else []):
        owner = pri.Owner
        pawn = owner.Pawn if owner is not None else None
        if pawn is not None and not pawn.bDeleteMe:
            pawns.append(pawn)
    return pawns


def _healing_nova(_stub: UObject, args: WrappedStruct, _skill_name: str) -> None:
    skill = args.ContextObject
    pc = skill.SkillInstigator if skill is not None and hasattr(skill, "SkillInstigator") else None
    if pc is None or pc.Pawn is None:
        return
    ref, when = _last_crit.get(pc._path_name(), (None, 0.0))
    enemy = ref() if ref is not None and 0.0 <= actors.now() - when <= 0.5 else None
    if enemy is None or enemy.bDeleteMe:
        return
    mod = min(_distance(pc.Pawn.Location, enemy.Location), NOVA_MAX_DISTANCE) / NOVA_MAX_DISTANCE
    mod = min(mod, NOVA_MAX_MOD)
    for pawn in _players(pc):
        if _distance(pawn.Location, enemy.Location) > NOVA_RADIUS:
            continue
        if pawn.IsInjured():
            pawn.Behavior_GiveInjuredPlayerSecondWind(False)
        else:
            _heal(pawn, NOVA_MAX_HEALING * mod * float(pawn.GetMaxHealth()), pc)


def note_crit(hit: cryo.Hit) -> None:
    """Every hit, from cryo's damage hook (cryo.AFTER_DAMAGE): the enemy of each player's latest critical hit (Magic
    Bullet's nova target). Up to 0.6.1 this was a hook of its own on the same function, with its own reads."""
    pc = hit.instigator
    if pc is not None and hit.crit:
        target = hit.target
        if target is not None:
            _last_crit[pc._path_name()] = (WeakPointer(target), actors.now())


if note_crit not in cryo.AFTER_DAMAGE:
    cryo.AFTER_DAMAGE.append(note_crit)


# --- dispatch ------------------------------------------------------------------------------------------------------
# (TPS class name prefix of the stub, owning skill's object name or None for any of hers) -> handler(stub, args, skill).
# OzBehavior_ArrayAt elsewhere (Cold as Ice's teammate voice reactions) has no handler: it only picks who speaks.
HANDLERS: dict[tuple[str, str | None], Callable[[UObject, WrappedStruct, str], None]] = {
    ("OzBehavior_AddAmmoToClip", None): _ammo_to_clip,
    ("OzBehavior_ArrayAt", "MagicBullet"): _healing_nova,
}


def handle(prefix: str, skill: str | None, handler: Callable[[UObject, WrappedStruct, str], None]) -> None:
    """One more stub for Python to run: another module's (nevermiss.py puts a stub of its own into a graph of hers)."""
    global STUB_PREFIXES  # noqa: PLW0603 - the hook's quick test of a behaviour's name
    HANDLERS[(prefix, skill)] = handler
    STUB_PREFIXES = tuple({name for name, _ in HANDLERS})


def _owner_skill(stub: UObject) -> str | None:
    """The object name of the skill whose graph holds this stub (stub -> its BPD -> the skill), if it is hers."""
    bpd = stub.Outer
    owner = bpd.Outer if bpd is not None else None
    if owner is None or not owner._path_name().startswith(HER_PACKAGES):
        return None
    return owner.Name


@hook("WillowGame.Behavior_DebugMessage:ApplyBehaviorToContext", Type.PRE)
def _stub_called(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    name = obj.Name
    if not name.startswith(STUB_PREFIXES):
        return
    skill_name = _owner_skill(obj)
    if skill_name is None:
        return
    handler = next((h for (prefix, skill), h in HANDLERS.items()
                    if name.startswith(prefix) and skill in (None, skill_name)), None)
    if handler is None:
        return
    try:
        handler(obj, args, skill_name)
    except Exception as ex:  # noqa: BLE001 - a skill effect must never take the game down
        _log(f"{skill_name}.{name} failed: {type(ex).__name__}: {ex}")


STUB_PREFIXES = tuple({prefix for prefix, _ in HANDLERS})
HOOKS = (_stub_called,)
