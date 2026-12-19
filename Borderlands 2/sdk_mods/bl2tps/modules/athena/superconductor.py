"""Superconductor (Ceraunic Storm): while her Kinetic Aspis is up, a hit it absorbs sends lightning from the shield to an
enemy nearby, which goes off in a shock explosion.

Her action skill's graph holds it on `OnAegisDamageAbsorbed` (read with dev/bpdgraph.py, 2026-11-27): with the skill
running and not cooling down, an enemy at random within 2048 of her (`OzBehavior_GetRandomEnemyInRange_0`), 0.25 s
later a beam from the shield's socket to it (`Behavior_FireBeam_0`), 0.1 s later BL2's shock explosion on it
(`Behavior_Explode_0`, `GD_Explosions.shock.Explosion_ShockMaster`, radius 250) with a hit of 1.5x her skill damage
(`Behavior_CauseDamage_0`) and Maelstrom's bonus stacks (`SuperconductorBonusStacks`), the zap's sound, then 0.35 s
of cooldown. TPS's native skill class raised that event; BL2's never does, and raised from the mod its branch never
reaches the enemy: its check compares a computed value BL2 can't work out from TPS's data. So it is done here, with
the graph's own objects and numbers. The hit never kills (the game's own damage does that): a kill landed by a
Python call on an enemy that explodes as it dies can hang the game (baroness/skilldamage.py).
"""

from __future__ import annotations

import random

import unrealsdk
from unrealsdk.unreal import UObject, WeakPointer

from ...core import actors, behaviours, kernel, timers

SKILL = "GD_Gladiator_Skills.CeraunicStorm.Superconductor"
STACKS = "GD_Gladiator_Skills.CeraunicStorm.Maelstrom_Stacks"
STACK_EVENT = "SuperconductorBonusStacks"
GRAPH = "GD_Gladiator_Skills.ActionSkill.ActionSkill_Gladiator:BehaviorProviderDefinition_0"
EXPLOSION = "GD_Explosions.shock.Explosion_ShockMaster"
ZAP = "Ake_Cork_FX_Player_Gladiator.Ak_Play_Cork_FX_Gladiator_SuperConductor_Zap"
SHOCK = "GD_Shock.DamageType.DmgType_Shock_Impact"
SKILL_DAMAGE = "GD_Balance_HealthAndDamage.HealthAndDamage.Init_PlayerSkillDamage"
DAMAGE_SCALE = 1.5                          # Behavior_CauseDamage_0
REACH = 2048.0                              # OzBehavior_GetRandomEnemyInRange_0
BEAM_AFTER, BLAST_AFTER, COOLDOWN = 0.25, 0.1, 0.35
SOCKET = "KineticShield"
_cooling: dict[int, float] = {}             # her pawn's address -> when she may zap again
zaps = [0]                                  # dev status


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _manager() -> UObject | None:
    return next((m for m in unrealsdk.find_all("SkillEffectManager", exact=False)
                 if not m.Name.startswith("Default__")), None)


def _running(pc: UObject, path: str) -> bool:
    skill, manager = _find("SkillDefinition", path), _manager()
    return skill is not None and manager is not None and bool(manager.IsSkillActive(pc, skill))


def absorbed(pawn: UObject) -> None:
    """A hit her Aspis absorbed (host only)."""
    pc = pawn.Controller
    key = pawn._get_address()
    if pc is None or timers.now() < _cooling.get(key, 0.0) or not _running(pc, SKILL):
        return
    here = pawn.Location
    found = [e for e in actors.live_ai_pawns_within(pawn, here.X, here.Y, here.Z, REACH)
             if e.GetHealth() > 0 and behaviours.hostile(e, pawn)]
    if not found:
        return
    _cooling[key] = timers.now() + BEAM_AFTER + BLAST_AFTER + COOLDOWN
    timers.after(BEAM_AFTER, _beam, WeakPointer(pawn), WeakPointer(random.choice(found)))


def _shield_point(pawn: UObject) -> tuple[float, float, float]:
    """Where the lightning leaves: her shield's socket (the beam's SourceSocket), else her chest."""
    try:
        answer = pawn.Mesh.GetSocketWorldLocationAndRotation(SOCKET)
        spot = next((v for v in (answer if isinstance(answer, tuple) else (answer,)) if hasattr(v, "X")), None)
        if spot is not None and (spot.X or spot.Y or spot.Z):
            return (spot.X, spot.Y, spot.Z)
    except Exception:  # noqa: BLE001 - no socket to ask
        pass
    loc = pawn.Location
    return (loc.X, loc.Y, loc.Z + 40.0)


def _beam(pawn_ref: WeakPointer, enemy_ref: WeakPointer) -> None:
    from . import tether  # noqa: PLC0415

    pawn, enemy = pawn_ref(), enemy_ref()
    if pawn is None or enemy is None or not actors.is_live_actor(enemy) or enemy.GetHealth() <= 0:
        return
    pc = pawn.Controller
    if pc is None:
        return
    there = enemy.Location
    tether._beam(pc, _shield_point(pawn), (there.X, there.Y, there.Z))
    zap = _find("AkEvent", ZAP)
    if zap is not None:
        pawn.PostAkEvent(zap, False, False)
    timers.after(BLAST_AFTER, _blast, pawn_ref, enemy_ref)


def _blast(pawn_ref: WeakPointer, enemy_ref: WeakPointer) -> None:
    from . import tether  # noqa: PLC0415

    pawn, enemy = pawn_ref(), enemy_ref()
    if pawn is None or enemy is None or not actors.is_live_actor(enemy) or enemy.GetHealth() <= 0:
        return
    pc = pawn.Controller
    if pc is None or enemy.Controller is None:
        return
    _look(pc, enemy)
    amount = min(_skill_damage(pc) * DAMAGE_SCALE,
                 float(enemy.GetHealth()) + float(enemy.GetShieldStrength()) - 1.0)
    if amount > 0.0:
        tether._shock(enemy, pc, amount)
    _stacks(pc)
    zaps[0] += 1


def _skill_damage(pc: UObject) -> float:
    formula = _find("AttributeInitializationDefinition", SKILL_DAMAGE)
    if formula is None:
        return 0.0
    data = unrealsdk.make_struct("AttributeInitializationData", BaseValueConstant=0.0, BaseValueAttribute=None,
                                 InitializationDefinition=formula, BaseValueScaleConstant=1.0)
    evaluator = unrealsdk.find_class("AttributeInitializationDefinition").ClassDefaultObject
    return float(evaluator.EvaluateInitializationData(data, pc))


def _look(pc: UObject, enemy: UObject) -> None:
    """BL2's shock explosion on the enemy: its particle and its sound (the damage is `_blast`'s)."""
    explosion = _find("ExplosionDefinition", EXPLOSION)
    pool = pc.WorldInfo.MyEmitterPool if pc.WorldInfo is not None else None
    if explosion is None or pool is None or not explosion.ExplosionScale:
        return
    scale = explosion.ExplosionScale[0]
    if scale.ExplosionPSTemplate is not None:
        pool.SpawnEmitter(scale.ExplosionPSTemplate, enemy.Location, unrealsdk.make_struct("Rotator"))
    if scale.ExplosionAkEvent is not None:
        enemy.PostAkEvent(scale.ExplosionAkEvent, False, False)


def _stacks(pc: UObject) -> None:
    """Maelstrom's bonus stacks: its running skill's own event."""
    skill, manager = _find("SkillDefinition", STACKS), _manager()
    if skill is None or manager is None or skill.BehaviorProviderDefinition is None:
        return
    running = next((s for s in manager.ActiveSkills if s is not None and s.Definition == skill
                    and s.SkillInstigator == pc), None)
    if running is not None:
        kernel.raise_event(running.ConsumerHandle, skill.BehaviorProviderDefinition, STACK_EVENT)

