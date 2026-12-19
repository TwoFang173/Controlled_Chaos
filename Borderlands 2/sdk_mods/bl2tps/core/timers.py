"""Something to do a little later, on the map's own clock (lifted from bl2-claptrap, our Fragtrap port).

TPS's script sets a timer on an actor (`SetTimer(3.0, false, 'ActivateSelectedSkill')`); from Python there is no
function of ours on the actor to name. So what is due is kept here and looked at each frame, on the map's clock
(`WorldInfo.TimeSeconds`): it stands still while the game is paused, as an actor's timer does, and starts again with
each new world, so everything due belongs to one world and is dropped when another comes up.

The tick is on only while something waits (it is not one of the mod's listed hooks: `after` turns it on).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import unrealsdk
from mods_base import ENGINE, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

NEW_WORLD = "Engine.WorldInfo:NotifyMatchStarted"

_due: list[tuple[float, int, Callable[..., Any], tuple[Any, ...]]] = []
_count = [0]
_said: set[str] = set()


def now() -> float:
    world = ENGINE.GetCurrentWorldInfo()
    return float(world.TimeSeconds) if world is not None else 0.0


def after(seconds: float, job: Callable[..., Any], *args: Any) -> int:
    """Call `job(*args)` once `seconds` of the map's clock have passed. Returns a ticket for `cancel`."""
    _count[0] += 1
    _due.append((now() + max(seconds, 0.0), _count[0], job, args))
    _tick.enable()
    return _count[0]


def cancel(ticket: int) -> bool:
    for entry in _due:
        if entry[1] == ticket:
            _due.remove(entry)
            return True
    return False


def waiting() -> int:
    return len(_due)


def stop() -> int:
    """Drop what waits and turn the tick off (a new world; the mod switched off)."""
    dropped = len(_due)
    _due.clear()
    _tick.disable()
    return dropped


@hook("WillowGame.WillowPlayerController:PlayerTick", Type.POST)
def _tick(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    clock = now()
    ready = [entry for entry in _due if entry[0] <= clock]
    for entry in ready:
        if entry not in _due:                   # a job run just now cancelled it
            continue
        _due.remove(entry)
        _when, _ticket, job, args = entry
        try:
            job(*args)
        except Exception as ex:  # noqa: BLE001 - one job's fault never stops the frame
            name = getattr(job, "__name__", str(job))
            if name not in _said:
                _said.add(name)
                unrealsdk.logging.info(f"[BL2TPS] timers: {name} failed: {type(ex).__name__}: {ex}")
    if not _due:
        _tick.disable()


@hook(NEW_WORLD, Type.POST)
def _on_new_world(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    stop()                                      # what was due belongs to the old world


HOOKS = (_on_new_world,)
