"""What TPS's behaviour kernel answers by itself and BL2's doesn't (lifted from bl2-claptrap, our Fragtrap port; its
RESEARCH.md §6.2), for every from-scratch hunter.

**The instance datum "Self".** A graph variable of the instance-data kind asks the object a graph runs on for a named
thing: "Controller", "Weapon", "BodyMesh". One name TPS's kernel answers itself, "Self": the object. BL2's kernel asks
the object, whose script (`GetInstanceData`) knows no such name, and the variable holds nothing. BL2's own graphs never
ask for it; TPS's hunters' graphs do (Claptrap's in 95 places). With nothing there a behaviour that is to act on Self
acts on nothing, and an attribute read "of Self" reads 0 ("his health is under 1" ended VaultHunter.EXE the moment a
package started, in the Fragtrap port).

A hook can't answer for the game (it is handed a copy of the call's arguments), but the game's own store can: every
pawn falls back on named data anything may write (`SetInstanceData`), so each hunter's pawn, and each helper of his
(Wolf, a Digi-Jack, Claptrap's minions), is given a datum "Self" naming itself when a controller takes it
(`PossessedBy`: every spawn and respawn). It is a reference the datum doesn't own (`DeleteByOwner` off). A player
pawn's data are kept by its controller, which a later pawn inherits: the old datum is taken away first.

**Events BL2 never raises.** `raise_event` raises a graph event the way BL2's own script does
(`ActivateBehaviorEventFromScript`, with the event's outputs in TPS's order).
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from . import roster

SELF = "Self"
IDT_ACTOR = 6                           # EInstanceDataType: the datum is an actor
_helpers: set[str] = set()              # AI class path prefixes of the hunters' helpers (hunter.define(helpers=...))
given = [0]
last_fault: list[str] = []


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] kernel: {msg}")


def add_helpers(prefixes: tuple[str, ...]) -> None:
    _helpers.update(prefixes)


def is_his(pawn: UObject | None) -> bool:
    """A pawn a TPS hunter's graphs run on: a player of one of their classes, or one of their helpers."""
    if pawn is None:
        return False
    controller = pawn.Controller
    try:
        if controller is not None and roster.is_ours(controller.PlayerClass):
            return True
    except AttributeError:              # not a player's controller
        pass
    try:
        ai_class = pawn.AIClass
    except AttributeError:              # not an AI pawn
        return False
    return ai_class is not None and _helpers and ai_class._path_name().startswith(tuple(_helpers))


def knows_itself(pawn: UObject) -> bool:
    found, answer = pawn.GetInstanceData(SELF, [])
    return bool(found) and any(datum.Object == pawn for datum in answer)


def give_self(pawn: UObject) -> bool:
    """The datum "Self" on this pawn, naming it. True when it is there afterwards."""
    if knows_itself(pawn):
        return True
    pawn.RemoveInstanceData(SELF)       # an earlier pawn's, kept by the controller
    datum = unrealsdk.make_struct("InstanceDataUnion", Name=SELF, Type=IDT_ACTOR, Object=pawn)
    pawn.SetInstanceData(datum, False)
    ok = knows_itself(pawn)
    if ok:
        given[0] += 1
    else:
        last_fault[:] = [f"{pawn.Name} doesn't answer \"Self\" after it was set"]
        _log(last_fault[0])
    return ok


def ensure(pawn: UObject | None) -> None:
    """For a pawn that was there before the hooks were (a class change, the mod switched on in a running game)."""
    if is_his(pawn):
        give_self(pawn)


@hook("WillowGame.WillowPawn:PossessedBy", Type.POST)
def _possessed(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    try:
        if is_his(obj):
            give_self(obj)
            give_weapons(obj.Controller)
    except Exception as ex:  # noqa: BLE001 - a pawn without the datum plays on; the fault is in the status
        last_fault[:] = [f"{type(ex).__name__}: {ex}"]
        _log(f"\"Self\" not given: {last_fault[0]}")


# --- the weapons, asked of the controller ----------------------------------------------------------------------------
# TPS's controller answered "Weapon" and "OffHandWeapon" (the gun in hand, the copy in the other); BL2's answers them
# only on the pawn (measured 2026-10-18). Nisha's One For Each Of Ya asks her controller, read nothing, took its
# "no gun" branch and never made her second gun. Kept on each TPS hunter's controller as data, renewed whenever her
# guns change.
WEAPON_DATA = ("Weapon", "OffHandWeapon")


def give_weapons(pc: UObject | None) -> None:
    pawn = getattr(pc, "Pawn", None) if pc is not None else None
    if pawn is None or not is_his(pawn) or not hasattr(pc, "SetInstanceData"):
        return
    for name in WEAPON_DATA:
        pc.RemoveInstanceData(name)
        weapon = getattr(pawn, name, None)
        if weapon is not None:
            pc.SetInstanceData(unrealsdk.make_struct("InstanceDataUnion", Name=name, Type=IDT_ACTOR, Object=weapon), False)


@hook("WillowGame.WillowPlayerController:NotifyChangedWeapon", Type.POST)
def _weapon_changed(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    try:
        give_weapons(obj)
    except Exception as ex:  # noqa: BLE001
        last_fault[:] = [f"weapons: {type(ex).__name__}: {ex}"]


# --- events BL2 never raises -----------------------------------------------------------------------------------------
_provider: list[UObject | None] = [None]
_variable: list[Any] = [None]
raised: dict[str, int] = {}


def _last(result: Any) -> Any:
    """What a setter gave back for its out argument (alone, or in a tuple with the call's own answer)."""
    if not isinstance(result, tuple):
        return result
    for item in result:
        if getattr(item, "_type", None) == _variable[0]:
            return item
    return result[-1]


def raise_event(handle: Any, provider: UObject, name: str, *outputs: Any) -> None:
    """Raise the engine event `name` on a graph, for the thing whose consumer handle this is, with the event's outputs
    in order (an object, a whole number, a number, a switch, or a place as three numbers each)."""
    if _provider[0] is None:
        _provider[0] = unrealsdk.find_class("BehaviorProviderDefinition").ClassDefaultObject
        for prop in _provider[0].SetObjectBehaviorVariable.func._properties():
            if prop.Name == "BehaviorVariable":
                _variable[0] = prop.Struct
    definition = _provider[0]
    parameters = []
    for value in outputs:
        variable = WrappedStruct(_variable[0])
        if isinstance(value, bool):
            variable = _last(definition.SetBoolBehaviorVariable(variable, value))
        elif isinstance(value, int):
            variable = _last(definition.SetIntBehaviorVariable(variable, value))
        elif isinstance(value, float):
            variable = _last(definition.SetFloatBehaviorVariable(variable, value))
        elif isinstance(value, tuple):
            place = unrealsdk.make_struct("Vector", X=float(value[0]), Y=float(value[1]), Z=float(value[2]))
            variable = _last(definition.SetVectorBehaviorVariable(variable, place))
        else:
            variable = _last(definition.SetObjectBehaviorVariable(variable, value))
        parameters.append(variable)
    unrealsdk.find_class("BehaviorKernel").ClassDefaultObject.ActivateBehaviorEventFromScript(
        handle, provider, name, -1, parameters)
    raised[name] = raised.get(name, 0) + 1


HOOKS = (_possessed, _weapon_changed)
