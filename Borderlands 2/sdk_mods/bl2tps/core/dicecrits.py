"""TPS's "dice roll" critical hits: a chance for any gun hit to count as a critical hit (Nisha's Tombstone).

TPS skills raise `D_Attributes.DiceRollCriticals.CurrentDiceRollCriticalChance`, and TPS's own damage code rolls it
on every gun hit. BL2 has the attribute, but it reads a player-controller property BL2 doesn't have, and nothing in
BL2 rolls it, so Tombstone ("After killing an enemy, all shots have a chance to count as critical hits") did nothing.
Measured in bl2tps-test (2026-10-22):

- BL2 itself switches Tombstone on after a kill (a kill skill) and works out its value: the applied effect's
  `AttributeModifier.Value` read 0.30 at 5/5 (6% a rank, MT_PostAdd). Only the roll was missing.
- BL2's "always crit" switch (`WillowDamagePipeline.SetAlwaysCrit`) is compiled out of the retail game: it stays off.
- A hit is critical when its bone is in one of the target body's critical hit regions (`BodyHitRegionDefinition`,
  `bCriticalHit`, `RegionBoneNames`): a test hit on "Head" dealt x2 and read `bWasCrit` - the game's own crit, with
  its crit bonuses, crit text and crit skill events.
- Changing a hook's arguments doesn't reach the game (the hook is handed a copy). So a hit that wins the roll is
  blocked and made again, the same hit on a critical bone, through `calls.script` (a kill in it re-enters
  `TakeDamage`: core/calls.py). A killing crit made this way was fine.

Gun hits only (the bullet damage sources), by a player, on the host (BL2's damage is the host's), on a target that has
a critical region its health doesn't keep apart (a weak point with its own health is left alone). A hit already on a
critical bone isn't rolled.
"""

from __future__ import annotations

import random
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from . import actors, calls, skillstats

ATTRIBUTE = "D_Attributes.DiceRollCriticals.CurrentDiceRollCriticalChance"
BULLET = "WillowDmgSource_Bullet"       # and its subclasses: pistol, SMG, shotgun, sniper, machine gun
ROLE_AUTHORITY = 3

_bullet: list[UObject | None] = [None]
_crit_bone: dict[str, Any] = {}         # body class path -> (a critical region's first bone or None, critical bones)
_inside = [False]
rolled = [0, 0]                         # dev status: hits rolled, hits made critical


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] dice crits: {msg}")


def chance(pc: UObject) -> float:
    """The player's dice-roll crit chance (0..1): every active skill's effect on the attribute (skillstats)."""
    return max(0.0, min(1.0, skillstats.total(pc, ATTRIBUTE)))


def _critical_bone(pawn: UObject, bone: str) -> Any:
    """A bone of the pawn's critical region to aim the hit at; None if it has none, or the hit is critical already."""
    body = getattr(pawn, "BodyClass", None)
    if body is None:
        return None
    path = body._path_name()
    if path not in _crit_bone:
        found = None
        critical: set[str] = set()
        for region in body.HitRegionList:
            if region is None or not region.bCriticalHit:
                continue
            names = [str(n) for n in region.RegionBoneNames]
            critical.update(names)
            if found is None and names and not region.bUseIndependentHealth:
                found = names[0]
        _crit_bone[path] = (found, frozenset(critical))
    found, critical = _crit_bone[path]
    if found is None or bone in critical:
        return None
    return found


def _is_gun_hit(source: UObject | None) -> bool:
    if source is None:
        return False
    if _bullet[0] is None:
        _bullet[0] = unrealsdk.find_class(BULLET)
    return source == _bullet[0] or source._inherits(_bullet[0])


@hook("WillowGame.WillowAIPawn:TakeDamage", Type.PRE)
def _roll(obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    if _inside[0]:
        return None
    pc = args.InstigatedBy
    if pc is None or not hasattr(pc, "PlayerSkillTree") or int(obj.Role) != ROLE_AUTHORITY:
        return None
    if not _is_gun_hit(args.DamageType):
        return None
    odds = chance(pc)
    if odds <= 0.0:
        return None
    if actors.parent_of(obj) is not None:       # rides on another (Saturn's turrets): never re-issue a hit into one
        return None                             # from Python (core/actors.hit_for, Aurelia's RESEARCH 6.74)
    hit = args.HitInfo
    bone = _critical_bone(obj, str(hit.BoneName))
    if bone is None:
        return None
    rolled[0] += 1
    if random.random() >= odds:
        return None
    rolled[1] += 1
    hit.BoneName = bone
    args.HitInfo = hit
    _inside[0] = True
    try:
        calls.script(func, args)                # the same hit, on the critical bone
    except Exception as ex:  # noqa: BLE001 - the hit was blocked: never lose it to a fault of ours
        _log(f"crit hit failed ({type(ex).__name__}: {ex})")
        return None
    finally:
        _inside[0] = False
    return Block


HOOKS = (_roll,)


def status() -> list[str]:
    return [f"dice crits: {rolled[0]} hits rolled, {rolled[1]} made critical"]
