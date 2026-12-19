"""Blade Surge's Blood Rush: what TPS's native `OzPlayerBehavior_BloodRushAttack` did (run by core/natives.py).

Blade Surge makes Athena's melee a lunge: its melee-override skill's graph runs the native behaviour, which dashed her
at the enemy before her and swung when she reached it, telling Blade Surge's graph when the rush began, when the dash
ended and when the rush was over (`OnBloodRushBegin`, `OnBloodRushDashEnd`, `OnBloodRushEnd`: its cooldown, its speed
skill, its particles). Its numbers are TPS's `GD_Gladiator.BloodRushDef` (an OzBloodRushDefinition BL2 can't load; its
settings come with her build's natives file): 0.6 s of dash (+0.1), a swing once within 350, the hit 0.17 s into the
swing, a 120 degree cone. The swing is BL2's own melee (`Behavior_Melee`) with the override off for it.
The dash speed isn't in TPS's data (its native code had it): 3200 here (2500 fell short on the ground).
"""

from __future__ import annotations

import math
from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject, WeakPointer

from ...core import behaviours, calls, natives, skillevents, timers

DASH_SPEED = 3200.0                # ground friction ate into 2500: she stopped at 468 of the 350 (measured)
REACH = 1500.0                    # how far ahead a rush looks for an enemy (the dash's speed x its time)
_rushing: set[int] = set()
rushes = [0]


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Blood Rush: {msg}")


def _number(settings: dict[str, Any], name: str, default: float) -> float:
    value = settings.get(name)
    if isinstance(value, dict):
        value = value.get("BaseValueConstant", default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _target(pawn: UObject, cone: float) -> UObject | None:
    """The nearest enemy before her within the cone and reach."""
    me = behaviours.where(pawn)
    yaw = math.radians(int(pawn.Rotation.Yaw) % 65536 / 65536.0 * 360.0)
    best, best_d = None, REACH
    for enemy in behaviours.enemies_near(me, REACH, pawn):
        there = behaviours.where(enemy)
        dx, dy = there[0] - me[0], there[1] - me[1]
        d = math.hypot(dx, dy)
        off = abs((math.degrees(math.atan2(dy, dx) - yaw) + 180.0) % 360.0 - 180.0)
        if off <= cone / 2.0 and d < best_d:
            best, best_d = enemy, d
    return best


OVERRIDE = "GD_Gladiator_Skills.Xiphos.BladeSurge_MeleeOverride"


def _swing(pc: UObject) -> None:
    """BL2's own melee. Blade Surge's melee override takes every melee over (its graph runs this rush), so it is
    switched off for the swing and on again after: with it on, the swing came back here and nothing was hit
    (measured 2026-10-18)."""
    key = pc._get_address()
    override = unrealsdk.find_object("SkillDefinition", OVERRIDE)
    on = override is not None and pc.GetSkillManager().IsSkillActive(pc, override)
    _rushing.add(key)
    try:
        if on:
            calls.script(pc.Behavior_DeactivateSkill, override, False)
        calls.script(pc.Behavior_Melee)
    finally:
        _rushing.discard(key)
        if on:
            calls.script(pc.Behavior_ActivateSkill, override, None, 1)


def _swing_later(pc_ref: WeakPointer) -> None:
    pc = pc_ref()
    if pc is not None and getattr(pc, "Pawn", None) is not None:
        _swing(pc)


def _step(pc_ref: WeakPointer, target_ref: WeakPointer, ends: float, reach: float, delay: float) -> None:
    pc, target = pc_ref(), target_ref()
    pawn = getattr(pc, "Pawn", None) if pc is not None else None
    if pawn is None:
        return
    me, there = behaviours.where(pawn), behaviours.where(target) if target is not None else None
    arrived = there is None or math.dist(me[:2], there[:2]) <= reach
    if not arrived and timers.now() < ends:
        dx, dy = there[0] - me[0], there[1] - me[1]
        length = math.hypot(dx, dy) or 1.0
        velocity = pawn.Velocity
        velocity.X, velocity.Y = dx / length * DASH_SPEED, dy / length * DASH_SPEED
        pawn.Velocity = velocity
        timers.after(0.0, _step, pc_ref, target_ref, ends, reach, delay)
        return
    skillevents.tell(pc, "OnBloodRushDashEnd", pc)
    timers.after(0.0, _swing_later, pc_ref)          # never inside Blade Surge's graph (see _blood_rush)
    timers.after(delay, _end, pc_ref)


def _end(pc_ref: WeakPointer) -> None:
    pc = pc_ref()
    if pc is not None:
        skillevents.tell(pc, "OnBloodRushEnd", pc)


@natives.handles("OzPlayerBehavior_BloodRushAttack")
def _blood_rush(call: natives.Call) -> int | None:
    pc = behaviours.controller_of(call.context) or behaviours.controller_of(call.instigator)
    pawn = getattr(pc, "Pawn", None) if pc is not None else None
    if pawn is None or pc._get_address() in _rushing:
        return natives.DEFAULT_OUTPUT                   # her own swing at the end of a rush
    rush = natives.object_settings(call.settings.get("BloodRushDef"))
    cone = _number(rush, "AutoSwingAngleInDegrees", 120.0)
    target = _target(pawn, cone)
    if target is None:
        # nobody before her: a plain swing, a tick later. Run from here, inside the override skill's own graph,
        # switching that skill off for the swing stopped the game (an access violation, 2026-11-20)
        timers.after(0.0, _swing_later, WeakPointer(pc))
        return natives.DEFAULT_OUTPUT
    duration = _number(rush, "DurationFormula", 0.6) + _number(rush, "BonusDurationFormula", 0.1)
    skillevents.tell(pc, "OnBloodRushBegin", pc)
    rushes[0] += 1
    _step(WeakPointer(pc), WeakPointer(target), timers.now() + duration,
          _number(rush, "InitiateMeleeDistance", 350.0), _number(rush, "AttackDamageDelay", 0.17))
    return natives.DEFAULT_OUTPUT
