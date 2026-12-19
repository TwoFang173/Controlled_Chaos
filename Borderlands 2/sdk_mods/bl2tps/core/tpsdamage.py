"""TPS skill damage bonuses BL2's damage code has no place for, applied to each hit from Python.

Each is a TPS attribute the skill raises (its value worked out by the game: core/skillstats.py) that TPS's native
damage code read and BL2's doesn't (dev/skill_audit.py: "reads property ..., which no class in BL2 has"):

- Athena's Omega-Senshu: damage to an enemy under a share of its health (`PlayerTargetUnderSetHealthLevel...`:
  +35% under 50% at 5/5, read 2026-10-22);
- Athena's Tear: gun damage to a bleeding enemy (`AttackBleedingTargetGunDamageModifier`: +35% at 5/5) - Rend's bleed;
- Claptrap's Meat Unicycle: melee life steal (`MeleeHealthStealPercent`, made by core/tpsattributes.py);
- Nisha's The Unforgiven: during Showdown a shot that hits an enemy ricochets to the nearest other one
  (`BulletReflection...`, made by core/tpsattributes.py: chance +1.0 and damage scale -9, a tenth of the hit).

Applied after the game has worked the hit out (`WillowDamagePipeline.AdjustDamage`, post), by writing the hit's
final damage, as the cryo module does: a hit is only ever made bigger here (a smaller one breaks hit regions with a
share of health: RESEARCH §6.80 of Aurelia). The game's damage is the host's: so is this.
"""

from __future__ import annotations

import random
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from . import skillstats

UNDER_BONUS = "D_Attributes.GameplayAttributes.PlayerTargetUnderSetHealthLevelDamageMultiplier"
UNDER_SHARE = "D_Attributes.GameplayAttributes.PlayerTargetUnderSetHealthLevelDamageBoostPercent"
BLEEDING_GUN_BONUS = "D_Attributes.DamageEnhancementModifiers.AttackBleedingTargetGunDamageModifier"
MELEE_STEAL = "D_Attributes.SkillAttributes.MeleeHealthStealPercent"
RICOCHET_CHANCE = "D_Attributes.BulletReflection.BulletReflectionOffEnemyChance"
RICOCHET_SCALE = "D_Attributes.BulletReflection.BulletReflectedOffEnemyDamageScale"
RICOCHET_RANGE = 1500.0                 # how far a ricochet looks for its next enemy (TPS's wasn't carried)

_classes: dict[str, Any] = {}
_final_field: list[Any] = [None]
_said: set[str] = set()
changed = [0, 0]
ricochets = [0]                         # dev status: The Unforgiven's ricochets dealt                        # dev status: hits made bigger, health stolen (times)


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] skill damage bonuses: {msg}")


def _is(source: UObject | None, name: str) -> bool:
    if source is None:
        return False
    cls = _classes.get(name)
    if cls is None:
        cls = _classes[name] = unrealsdk.find_class(name)
    return source == cls or source._inherits(cls)


def _set_final(summary: WrappedStruct, value: float) -> None:
    field = _final_field[0]
    if field is None:
        try:
            field = summary._type._find("FinalDamage")
        except Exception:  # noqa: BLE001
            field = False
        _final_field[0] = field
    if field:
        summary._set_field(field, value)
    else:
        summary.FinalDamage = value


def bleeding(pawn: UObject) -> bool:
    """Is any bleed status on the pawn (Athena's Rend: TPS's GD_Bleed, carried with her)?"""
    component = pawn.GetStatusEffectsComponent() if hasattr(pawn, "GetStatusEffectsComponent") else None
    if component is None:
        return False
    for effect in component.ActiveStatusEffects:
        definition = effect.StatusEffectDefinition
        if definition is not None and "bleed" in definition.Name.lower():
            return True
    return False


def bonus(pc: UObject, target: UObject, source: UObject | None) -> float:
    """The hit's multiplier from the player's skills (1.0: none)."""
    scale = 1.0
    extra = skillstats.total(pc, UNDER_BONUS)
    if extra > 0.0:
        share = skillstats.total(pc, UNDER_SHARE) or 0.5
        top = float(target.GetMaxHealth())
        if top > 0.0 and float(target.GetHealth()) / top < share:
            scale *= 1.0 + extra
    extra = skillstats.total(pc, BLEEDING_GUN_BONUS)
    if extra > 0.0 and _is(source, "WillowDmgSource_Bullet") and bleeding(target):
        scale *= 1.0 + extra
    return scale


@hook("WillowGame.WillowDamagePipeline:AdjustDamage", Type.POST)
def _after(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    pc = obj.DamageInstigatorWPC
    if pc is None:
        return
    try:
        target = obj.DamagedPawn
        if target is None or target == pc.Pawn:
            return
        source = obj.DamageSource
        summary = obj.DamageSummary
        final = float(summary.FinalDamage)
        if final <= 0.0:
            return
        scale = bonus(pc, target, source)
        if scale > 1.0:
            _set_final(summary, final * scale)
            changed[0] += 1
            if float(obj.DamageSummary.FinalDamage) < final * scale - 1e-3:     # read as a copy: write it back
                obj.DamageSummary = summary
            final *= scale
        chance = skillstats.total(pc, RICOCHET_CHANCE)
        if chance > 0.0 and _is(source, "WillowDmgSource_Bullet") and random.random() < chance:
            from . import later  # noqa: PLC0415

            later.first(_ricochet, WeakPointer(pc), WeakPointer(target), final * scaled(skillstats.total(pc, RICOCHET_SCALE)))
        steal = skillstats.total(pc, MELEE_STEAL)
        if steal > 0.0 and _is(source, "WillowDmgSource_Melee") and pc.Pawn is not None:
            me = pc.Pawn
            me.SetHealth(min(float(me.GetMaxHealth()), float(me.GetHealth()) + final * steal))
            changed[1] += 1
    except Exception as ex:  # noqa: BLE001 - every hit in the game passes here: never break one, say it once
        said = f"{type(ex).__name__}: {ex}"
        if said not in _said:
            _said.add(said)
            _log(f"failed: {said}")


def scaled(total: float) -> float:
    """A base of 1 under scale modifiers adding up to `total`, by the game's rule: a gain multiplies by (1 + x), a
    loss divides by (1 - x) (The Unforgiven's -9: a ricochet carries a tenth of the hit)."""
    return 1.0 + total if total >= 0.0 else 1.0 / (1.0 - total)


def _ricochet(pc_ref: WeakPointer, from_ref: WeakPointer, amount: float) -> None:
    """The Unforgiven: a share of the hit at the nearest other enemy of hers (a skill hit, so it never ricochets on)."""
    from . import actors, behaviours, calls  # noqa: PLC0415

    pc, hit = pc_ref(), from_ref()
    me = pc.Pawn if pc is not None else None
    if me is None or hit is None or amount <= 0.0:
        return
    here = hit.Location
    best, best_d = None, RICOCHET_RANGE
    for pawn in actors.live_ai_pawns_within(hit, here.X, here.Y, here.Z, RICOCHET_RANGE):
        if pawn == hit or float(pawn.GetHealth()) <= 0.0 or not behaviours.hostile(pawn, me):
            continue
        there = pawn.Location
        d = ((there.X - here.X) ** 2 + (there.Y - here.Y) ** 2 + (there.Z - here.Z) ** 2) ** 0.5
        if d < best_d:
            best, best_d = pawn, d
    if best is None:
        return
    target, amount = actors.hit_for(best, amount)
    if target is None or amount <= 0.0:
        return
    zero = unrealsdk.make_struct("Vector")
    calls.script(target.TakeDamage, Damage=float(amount), InstigatedBy=pc, HitLocation=target.Location, Momentum=zero,
                 DamageType=unrealsdk.find_class("WillowDmgSource_Skill"), HitInfo=unrealsdk.make_struct("TraceHitInfo"),
                 DamageCauser=me)
    ricochets[0] += 1


HOOKS = (_after,)
