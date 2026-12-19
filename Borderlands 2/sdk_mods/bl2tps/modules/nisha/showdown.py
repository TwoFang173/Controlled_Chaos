"""Showdown's lock-on: what TPS's native `LawbringerActionSkill` did that BL2's base ActionSkill doesn't.

Showdown's bonuses are plain skill effects (fire rate, reload, damage, zoom, spread, accuracy), and since her objects
from TPS's Startup.upk load first (`Att_Showdown_Duration`, 6 s), BL2 runs it whole: measured 2026-10-18, running and
its skill active for 6 s, zoom time halved, the cooldown held. What the native class added is the lock-on, with TPS's
own settings on her archetype (read from her TPS package): a new target every `NewTargetAquireTime` 0.2 s, from
anywhere around her (`AcquireTargetsWithinConeAngleDegrees` 360), turned to at up to `AutoAimMaxTurnSpeed` 2000.

Here, while her Showdown runs, the view is turned onto the best enemy: one the renderer drew a moment ago (on screen,
not behind cover) and nearest the crosshair, else the nearest anywhere around her (TPS's 360); kept while it lives,
the next one taken 0.2 s after it is lost. Aimed at the middle of its upper body. Only the local player's view is turned (each game aims its
own player, as TPS's aim did).
"""

from __future__ import annotations

import math
from typing import Any

import unrealsdk
from mods_base import get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import IGNORE_STRUCT, BoundFunction, UObject, WrappedStruct

from ...core import actors

ARCHETYPE = "GD_Lawbringer_Skills.ActionSkill.ActionSkill_Showdown"
REACQUIRE = 0.2                     # TPS: NewTargetAquireTime
TURN = 2000.0                       # TPS: AutoAimMaxTurnSpeed, degrees a second
RANGE = 6000.0                      # how far she looks for a target (TPS's archetype doesn't say)
SEEN_WITHIN = 0.25                  # seconds: an enemy whose mesh was drawn this recently is in sight
UNITS = 65536.0 / 360.0             # rotator units a degree
_state: dict[str, Any] = {"target": None, "next": 0.0}


def _running(pawn: UObject | None) -> bool:
    skill = getattr(pawn, "MyActionSkill", None) if pawn is not None else None
    arch = skill.ObjectArchetype if skill is not None else None
    return arch is not None and arch._path_name() == ARCHETYPE and bool(pawn.IsActionSkillRunning())


def _alive_enemy(me: UObject, other: UObject | None) -> bool:
    """An enemy in play: asked in this order because a pawn the level placed but hasn't woken (no controller) must
    not be called into at all - GetHealth on one crashed the game (core/actors.live_ai_pawns). In a co-op guest's game
    no enemy has a controller (the host keeps them): there one the host sends counts (actors.in_play); until build 3 a
    guest's Showdown found nobody to turn to (the co-op check, 2026-11-20; a regression of 0.3.1's check)."""
    return (other is not None and not other.bDeleteMe
            and other.Class._inherits(unrealsdk.find_class("WillowAIPawn")) and actors.in_play(other, replicated=True)
            and other.GetHealth() > 0
            and str(getattr(other.GetOpinion(me), "name", "")) != "OPINION_Friendly")


def _aim_point(other: UObject) -> tuple[float, float, float]:
    cylinder = other.CylinderComponent
    lift = cylinder.CollisionHeight * 0.5 if cylinder is not None else 40.0
    loc = other.Location
    return loc.X, loc.Y, loc.Z + lift


def _view(pc: UObject) -> tuple[Any, Any] | tuple[None, None]:
    out = pc.GetPlayerViewPoint(IGNORE_STRUCT, IGNORE_STRUCT)
    values = list(out) if isinstance(out, tuple) else [out]
    where = next((v for v in values if hasattr(v, "X")), None)
    turn = next((v for v in values if hasattr(v, "Yaw")), None)
    return where, turn


def _wanted(where: Any, point: tuple[float, float, float]) -> tuple[float, float]:
    dx, dy, dz = point[0] - where.X, point[1] - where.Y, point[2] - where.Z
    return math.degrees(math.atan2(dy, dx)), math.degrees(math.atan2(dz, math.hypot(dx, dy)))


def _off_crosshair(turn: Any, yaw: float, pitch: float) -> float:
    dyaw = (yaw - int(turn.Yaw) / UNITS + 180.0) % 360.0 - 180.0
    pitch_now = int(turn.Pitch) / UNITS
    pitch_now = pitch_now - 360.0 if pitch_now > 180.0 else pitch_now
    return math.hypot(dyaw, pitch - pitch_now)


def _pick(pc: UObject, me: UObject, where: Any, turn: Any) -> UObject | None:
    now = pc.WorldInfo.TimeSeconds
    seen, unseen = [], []
    for other in actors.live_ai_pawns_within(me, where.X, where.Y, where.Z, RANGE, replicated=True):     # in play, near: one walk
        if _alive_enemy(me, other):
            point = _aim_point(other)
            d = math.dist((where.X, where.Y, where.Z), point)
            if d <= RANGE:
                mesh = other.Mesh
                drawn = mesh is not None and now - mesh.LastRenderTime < SEEN_WITHIN
                if drawn:
                    seen.append((_off_crosshair(turn, *_wanted(where, point)), other))
                else:
                    unseen.append((d, other))
    if seen:
        return min(seen, key=lambda t: t[0])[1]
    return min(unseen, key=lambda t: t[0])[1] if unseen else None


@hook("WillowGame.WillowGameViewportClient:Tick", Type.POST)
def _lock_on(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    pc = get_pc(possibly_loading=True)
    me = pc.Pawn if pc is not None else None
    if not _running(me):
        _state["target"] = None
        return
    where, turn = _view(pc)
    if where is None or turn is None:
        return
    now = pc.WorldInfo.TimeSeconds
    target = _state["target"]
    if not _alive_enemy(me, target):
        if target is not None:                  # lost (dead, gone): a new one after TPS's acquire time
            _state["target"], _state["next"] = None, now + REACQUIRE
            return
        if now < _state["next"]:
            return
        target = _pick(pc, me, where, turn)
        _state["target"], _state["next"] = target, now + REACQUIRE
    if target is None:
        return
    yaw, pitch = _wanted(where, _aim_point(target))
    step = TURN * max(float(args.DeltaTime), 0.0)
    dyaw = (yaw - int(turn.Yaw) / UNITS + 180.0) % 360.0 - 180.0
    pitch_now = int(turn.Pitch) / UNITS
    pitch_now = pitch_now - 360.0 if pitch_now > 180.0 else pitch_now
    dpitch = pitch - pitch_now
    rot = pc.Rotation
    rot.Yaw = int((int(turn.Yaw) / UNITS + max(-step, min(step, dyaw))) * UNITS)
    rot.Pitch = int((pitch_now + max(-step, min(step, dpitch))) * UNITS) & 0xFFFF
    pc.Rotation = rot           # SetRotation is a native the game only reaches from script: from Python it does nothing


HOOKS = (_lock_on,)
