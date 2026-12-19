"""Saint, Wilhelm's support drone: TPS's follow, done in Python.

In TPS Saint is an interactive object of the TPS-only class `OzSupportDroneDefinition` (`GD_SupportDrone.
InteractiveObject.IO_SupportDrone`). The converter renames it to BL2's base `InteractiveObjectDefinition`, so BL2
builds him: his mesh, hover jets, anim tree and behaviour graph come along. What TPS's class added was his movement
(read from the TPS package, 2026-10-18): he keeps to a socket beside Wilhelm's shoulder, 100-800 units out, gliding
at up to `MovementMaxSpeed` 800 units/s. BL2 skips those settings, so here each live Saint is moved every frame toward
a point beside his Wilhelm (left of his head, a little behind), at most 800 units/s, facing the way Wilhelm faces.

Saint is spawned by the host (the action skill's graph); a client is sent his moves like any actor's.
"""

from __future__ import annotations

import math
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ...core import calls, maps
from . import drones

DEFINITION = "GD_SupportDrone.InteractiveObject.IO_SupportDrone"
SIDE = (-60.0, -110.0, 120.0)        # from Wilhelm, in his frame: behind, to his left, above his eyes
MAX_SPEED = 800.0                    # TPS: IO_SupportDrone.MovementMaxSpeed
SNAP = 2500.0                        # further than this (a teleport, a respawn): he jumps to his place
_saints: list[tuple[UObject, UObject]] = []        # (Saint, his Wilhelm)


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Saint: {msg}")


def _his_wilhelm(saint: UObject) -> UObject | None:
    """The Wilhelm whose Wolf & Saint is running, nearest to where Saint came."""
    best, best_d = None, None
    pawn = saint.WorldInfo.PawnList
    while pawn is not None:
        if drones.is_his(getattr(pawn, "MyActionSkill", None)):
            dx, dy, dz = (pawn.Location.X - saint.Location.X, pawn.Location.Y - saint.Location.Y,
                          pawn.Location.Z - saint.Location.Z)
            d = dx * dx + dy * dy + dz * dz
            if best_d is None or d < best_d:
                best, best_d = pawn, d
        pawn = pawn.NextPawn
    return best


# Not PostBeginPlay: an interactive object is given its definition just after it is spawned (measured: at
# PostBeginPlay Saint has none yet, and was never taken up).
@hook("WillowGame.WillowInteractiveObject:InitializeFromDefinition", Type.POST)
def _came(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    definition = args.Definition
    if definition is None or definition._path_name() != DEFINITION or int(obj.Role) < 3:
        return
    if any(saint is obj for saint, _ in _saints):
        return
    wilhelm = _his_wilhelm(obj)
    if wilhelm is None:
        _log("came with no Wilhelm running Wolf & Saint near him; left where he is")
        return
    _saints.append((obj, wilhelm))


# What TPS's native class made unneeded, set as his spawn runs (a package's objects can be made afresh after a map
# change, so a value written once wouldn't last; RESEARCH.md §6.34). Measured 2026-10-18 by tracing BL2's
# PopulationFactoryInteractiveObject: without these, `CreateInteractiveObject` got no definition and made nothing.
# - his definition names no actor class (TPS's class supplied its own): BL2's plain WillowInteractiveObject;
# - his one grade wants game stage 1-1000, and this spawn passes game stage 0 (no instigator level on this path).
SAINT_SPAWN = "GD_Enforcer_Skills.Projectiles.Projectile_SaintSpawner:BehaviorProviderDefinition_1.Behavior_SpawnFromPopulationSystem_25"


@hook("WillowGame.Behavior_SpawnFromPopulationSystem:ApplyBehaviorToContext")
def _ready(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if obj.Name != "Behavior_SpawnFromPopulationSystem_25" or obj._path_name() != SAINT_SPAWN:
        return
    factory = obj.SpawnFactory
    balance = getattr(factory, "ObjectBalanceDefinition", None) if factory is not None else None
    definition = getattr(balance, "DefaultInteractiveObject", None) if balance is not None else None
    if definition is None:
        _log("his balance or definition isn't loaded: he can't come")
        return
    if definition.InteractiveObjectClass is None:
        definition.InteractiveObjectClass = unrealsdk.find_class("WillowInteractiveObject")
    for i, grade in enumerate(balance.Grades):
        if grade.GameStageRequirement.MinGameStage > 0:
            need = grade.GameStageRequirement
            need.MinGameStage = 0
            grade.GameStageRequirement = need
            balance.Grades[i] = grade


def _place_for(wilhelm: UObject) -> tuple[float, float, float]:
    yaw = int(wilhelm.Rotation.Yaw) / 65536.0 * 2.0 * math.pi
    c, s = math.cos(yaw), math.sin(yaw)
    fx, fy, up = SIDE
    loc = wilhelm.Location
    return loc.X + fx * c - fy * s, loc.Y + fx * s + fy * c, loc.Z + up


@hook("WillowGame.WillowGameViewportClient:Tick", Type.POST)
def _follow(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if not _saints:
        return
    step = MAX_SPEED * max(float(args.DeltaTime), 0.0)
    for saint, wilhelm in list(_saints):
        if saint.bDeleteMe or wilhelm.bDeleteMe or wilhelm.Controller is None:
            _saints.remove((saint, wilhelm))
            continue
        tx, ty, tz = _place_for(wilhelm)
        loc = saint.Location
        dx, dy, dz = tx - loc.X, ty - loc.Y, tz - loc.Z
        d = math.sqrt(dx * dx + dy * dy + dz * dz)
        if d < 1.0:
            continue
        k = 1.0 if d <= step or d > SNAP else step / d
        loc.X, loc.Y, loc.Z = loc.X + dx * k, loc.Y + dy * k, loc.Z + dz * k
        saint.SetLocation(loc)
        turn = saint.Rotation
        turn.Yaw = wilhelm.Rotation.Yaw
        saint.SetRotation(turn)


def forget() -> None:
    _saints.clear()


@hook(maps.NEW_WORLD, Type.POST)
def _new_world(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    forget()                    # the old map's Saints and Wilhelms are gone: never read them again


# His end: TPS's native skill class sent Saint away when Wolf & Saint ended; BL2's never does, so every use left one
# more Saint hovering by Wilhelm for good (two after two uses, measured 2026-11-20). He goes when the skill ends (its
# end, or the recall: drones._recall), killed as the game kills him (his own death behaviours run).
@hook("WillowGame.WillowPawn:ActionSkillEnded", Type.PRE)
def _skill_ended(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if int(obj.Role) < 3 or not drones.is_his(getattr(obj, "MyActionSkill", None)):
        return
    for saint, wilhelm in list(_saints):
        if wilhelm is obj:
            _saints.remove((saint, wilhelm))
            if not saint.bDeleteMe:
                calls.script(saint.Behavior_Killed, None)


HOOKS = (_ready, _came, _follow, _new_world, _skill_ended)
