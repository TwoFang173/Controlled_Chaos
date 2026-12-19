"""VaultHunter.EXE's slot machine, on BL2's HUD.

TPS's HUD movie had a slot machine for it: while the skill "analyzed" (its 3 s `ActivationDelay`) the mode pictures
spun, and stopped on the drawn package's. BL2's HUD movie has none, so nothing showed what he was doing until the
package started (a Nexus report, 2026-11-18). BL2's HUD does show a picture for the action skill (the class's
`GFxActionSkillPortrait`, his TPS `AA-Claptrap`), so the spin is done there with TPS's own mode pictures
(`SharedFragtrapModes`, each package's `SkillIcon2`: vaulthunter.ICONS): they turn over, slowing, through the delay,
the drawn package's stays while it runs, and its name is shown in a message box (BL2's, not pausing). The portrait goes
back when the skill ends.

Only the player's own game draws it (a HUD is his own). A co-op guest's draw is made by the host, so the guest's spin
stops on whichever package then turns up active on him.
"""

from __future__ import annotations

import random
from typing import Any

import unrealsdk
from mods_base import get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from ...core import roster, timers
from . import vaulthunter

KEY = "fragtrap"
FIELD = "GFxActionSkillPortrait"
TITLE = "VaultHunter.EXE"
SHOW_FOR = 3.0                      # the name's message, seconds
FIRST_STEP, LAST_STEP = 0.07, 0.35  # the spin's first and last turn, seconds (slowing between)
LOOK_EVERY, LOOK_FOR = 0.1, 1.5     # after the delay: how often, and how long, to look for the package started
WHITE = (255, 255, 255, 255)

_run = [0]                          # the current spin (a new start makes older timers stop)
_home: list[UObject | None] = [None]   # the portrait to put back


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] VaultHunter.EXE screen: {msg}")


def _movie(path: str) -> UObject | None:
    try:
        return unrealsdk.find_object("SwfMovie", path)
    except ValueError:
        return None


def _hud(pc: UObject) -> UObject | None:
    try:
        return pc.GetHUDMovie()
    except Exception:  # noqa: BLE001 - no HUD (a menu, a map change)
        return None


def _show(pc: UObject, movie: UObject | None) -> None:
    holder, hud = roster.name_id(KEY), _hud(pc)
    if holder is None or movie is None:
        return
    if _home[0] is None:
        _home[0] = getattr(holder, FIELD)
    setattr(holder, FIELD, movie)
    if hud is not None:
        hud.UpdateActionSkillPortrait()


def _put_back(pc: UObject | None) -> None:
    holder, home = roster.name_id(KEY), _home[0]
    _home[0] = None
    if holder is None or home is None:
        return
    setattr(holder, FIELD, home)
    hud = _hud(pc) if pc is not None else None
    if hud is not None:
        hud.UpdateActionSkillPortrait()


def _steps() -> list[float]:
    """When each turn of the spin comes, from its start: slowing over the delay."""
    out, at = [], 0.0
    while True:
        share = min(at / vaulthunter.ACTIVATION_DELAY, 1.0)
        at += FIRST_STEP + (LAST_STEP - FIRST_STEP) * share * share
        if at >= vaulthunter.ACTIVATION_DELAY - 0.05:
            return out
        out.append(at)


def _turn(run: int, pc_ref: WeakPointer, path: str) -> None:
    pc = pc_ref()
    if run == _run[0] and pc is not None:
        _show(pc, _movie(path))


def _started_package(pc: UObject) -> vaulthunter.Package | None:
    manager = pc.GetSkillManager()
    for package in vaulthunter.PACKAGES:
        definition = vaulthunter._find("SkillDefinition", package.skill)
        if definition is not None and manager.IsSkillActive(pc, definition):
            return package
    return None


def _land(run: int, pc_ref: WeakPointer, waited: float) -> None:
    pc = pc_ref()
    if run != _run[0] or pc is None:
        return
    package = _started_package(pc)
    if package is None:
        if waited < LOOK_FOR:
            timers.after(LOOK_EVERY, _land, run, pc_ref, waited + LOOK_EVERY)
        else:
            _put_back(pc)
        return
    _show(pc, _movie(vaulthunter.ICONS.get(package.name, "")))
    definition = vaulthunter._find("SkillDefinition", package.skill)
    name = str(definition.SkillName) if definition is not None and definition.SkillName else package.name
    hud = _hud(pc)
    if hud is not None:
        hud.AddTrainingText(name, TITLE, SHOW_FOR, unrealsdk.make_struct("Color", R=WHITE[0], G=WHITE[1],
                            B=WHITE[2], A=WHITE[3]), "", False, 0.0, None, True)


def spin(pc: UObject) -> None:
    """The slot machine for this player, from the skill's start (see above)."""
    _run[0] += 1
    run, ref = _run[0], WeakPointer(pc)
    pictures = list(vaulthunter.ICONS.values())
    random.shuffle(pictures)
    _show(pc, _movie(pictures[0]))
    for i, at in enumerate(_steps()):
        timers.after(at, _turn, run, ref, pictures[(i + 1) % len(pictures)])
    timers.after(vaulthunter.ACTIVATION_DELAY + LOOK_EVERY, _land, run, ref, 0.0)


def _local_fragtrap(pc: UObject | None) -> bool:
    return (pc is not None and getattr(pc, "PlayerClass", None) is not None and vaulthunter.is_fragtrap(pc)
            and bool(pc.IsLocalPlayerController()))


@hook("WillowGame.ActionSkill:OnActionSkillStarted", Type.POST)
def _started(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    pc = args.TheController
    if vaulthunter.is_his(obj) and _local_fragtrap(pc):
        try:
            spin(pc)
        except Exception as ex:  # noqa: BLE001 - a picture: never worth his skill
            _log(f"no spin: {type(ex).__name__}: {ex}")


@hook("WillowGame.ActionSkill:OnActionSkillEnded", Type.PRE)
def _ended(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if not vaulthunter.is_his(obj) or _home[0] is None:
        return
    pc = obj.MyWillowPC or get_pc(possibly_loading=True)
    if _local_fragtrap(pc):
        _run[0] += 1
        _put_back(pc)


HOOKS = (_started, _ended)
