"""Melee held: TPS's two skill events for it, which BL2 never raises (HIGH FIVES GUYS).

TPS: the Melee key held past the game's hold time raises `OnPlayerMeleeHoldBegin` on the player's skills, and letting
go raises `OnPlayerMeleeHoldEnd`. HIGH FIVES GUYS waits for them: held, he asks his friends for a high five; let go
(or nobody answers), "screw you guys". BL2 has neither event (dev/skill_audit.py: "waits for 'OnPlayerMeleeHoldBegin',
which nothing raises", 2026-10-22). Lifted from our Fragtrap port (bl2-claptrap `moves.py`, measured there):

- the key is read where BL2 keeps it (`PlayerInput.Buttons`, a state for each key; `GetKeyForAction("Melee")` names
  his, whatever he has bound), "held" is the key down for the game's own hold time (`ButtonHoldEventTime`) and his
  swing over (a press swings as always: TPS swings first too);
- one hook, once a frame for the player at this machine's keys (`PlayerTick`): whether he has the skill is looked up
  once a second, the key's state twenty times a second (a quarter of a millisecond a frame otherwise).

Like the slam's key, it is this machine's player's own.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ...core import skillevents

HIGH_FIVES = "GD_Prototype_Skills.ILoveYouGuys.HighFivesGuys"
HOLD_BEGIN, HOLD_END = "OnPlayerMeleeHoldBegin", "OnPlayerMeleeHoldEnd"
ACTION = "Melee"
HOLD_TIME = 0.35                    # the game's own (PlayerInput.ButtonHoldEventTime), where it can't be read
_DOWN = (0, 1)                      # EButtonState: pressed, held (released is 2, cleared 3)
KEY_EVERY = 1.0                     # seconds between two looks at which key Melee is on
STATE_EVERY = 0.05                  # ... and at whether it is down
LOOK_EVERY = 1.0                    # ... and at whether he has HIGH FIVES GUYS


@dataclass
class Hold:
    down_since: float | None = None
    begun: bool = False             # his skills have been told that it is held
    slots: tuple[int, ...] = ()     # where his Melee key's states are in the input's list
    keys: tuple[str, ...] = ()
    keys_read: float = 0.0


_hold = Hold()
_state: dict[str, Any] = {"look_at": 0.0, "asks": False, "key_at": 0.0}
counts = {"begun": 0, "ended": 0}
_said: set[str] = set()


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _held(pc: UObject, now: float) -> bool:
    inp = pc.PlayerInput
    if inp is None:
        return False
    buttons = inp.Buttons
    hold = _hold
    if now - hold.keys_read >= KEY_EVERY or any(i >= len(buttons) for i in hold.slots):
        hold.keys_read = now
        keys = {str(inp.GetKeyForAction(ACTION, only_keys, False)) for only_keys in (True, False)} - {"None"}
        hold.keys = tuple(sorted(keys))
        hold.slots = tuple(i for i, button in enumerate(buttons) if str(button.ButtonName) in keys)
    return any(int(buttons[i].State) in _DOWN for i in hold.slots)


def _hold_time(pc: UObject) -> float:
    inp = pc.PlayerInput
    held = float(inp.ButtonHoldEventTime) if inp is not None else 0.0
    return held if held > 0.0 else HOLD_TIME


def begin(pc: UObject) -> int:
    counts["begun"] += 1
    return skillevents.tell(pc, HOLD_BEGIN, pc)


def end(pc: UObject) -> int:
    counts["ended"] += 1
    return skillevents.tell(pc, HOLD_END, pc)


def _melee_tick(pc: UObject, now: float) -> None:
    hold = _hold
    if not _held(pc, now):
        if hold.begun:
            hold.begun = False
            end(pc)
        hold.down_since = None
        return
    if hold.down_since is None:
        hold.down_since = now
    if not hold.begun and now - hold.down_since >= _hold_time(pc) and not pc.bPerformingMeleeAttack:
        hold.begun = True
        begin(pc)


def _look(pc: UObject) -> None:
    skill = _find("SkillDefinition", HIGH_FIVES)
    asks = skill is not None and int(pc.GetSkillGradeByDef(skill)) > 0
    if not asks:
        if _hold.begun:             # the skill went while he held the key
            end(pc)
        _hold.begun, _hold.down_since = False, None
    _state["asks"] = asks


@hook("WillowGame.WillowPlayerController:PlayerTick", Type.POST)
def _tick(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    state = _state
    now = time.monotonic()
    try:
        if now >= state["look_at"]:
            state["look_at"] = now + LOOK_EVERY
            _look(obj)
        if state["asks"] and now >= state["key_at"]:
            state["key_at"] = now + STATE_EVERY
            _melee_tick(obj, now)
    except Exception as ex:  # noqa: BLE001 - not worth a frame
        said = f"{type(ex).__name__}: {ex}"
        if said not in _said:
            _said.add(said)
            unrealsdk.logging.info(f"[BL2TPS] melee held: the tick failed: {said}")


@hook("Engine.WorldInfo:NotifyMatchStarted", Type.POST)
def _new_world(*_args: Any) -> None:
    _state.update(look_at=0.0, asks=False, key_at=0.0)
    _hold.begun, _hold.down_since = False, None


HOOKS = (_tick, _new_world)
