"""Calling the game's script from Python where that script may call the same function again.

(From BL2TPS, which lifted it from the Fragtrap port, bl2-claptrap's RESEARCH.md 6.1.)

**What goes wrong otherwise.** For as long as Python is inside a call to an Unreal function, the SDK marks that
function *native* (unrealsdk `bound_function_call_with_params`: `FunctionFlags |= FUNC_NATIVE` around ProcessEvent,
the old flags put back after). A call from script to script believes the mark: a native function reads its own
arguments out of the caller's frame, so the engine hands it that frame, and a function written in script then runs
*the caller's argument list* as if it were code. The game stands still, or the nested call is lost.

The slam is where Aurelia meets it (RESEARCH.md 6.100): a slam that kills an enemy which explodes on death (a
grenade bandit, an EXP loader) sets off the game's radius damage, which calls TakeDamage again from script while
the slam's own TakeDamage, called from Python, is still running. Measured in BL2TPS's dev copy (2026-10-23, Bloodshot
Ramparts, packed EXP loaders): called plainly, the loader died and its blast hurt nobody; through `script`, the blast
hurt the three beside it and killed two suicide psychos, and the game went on. RESEARCH.md 6.100's Fragment Rain
hang was the same call standing still.

**What `script` does.** A function that has a script body doesn't need the mark: a hook of ours on the very function
runs after the SDK has set the mark and before the engine reads it, and takes it off for this one call. Calls nested
in it then go the game's own way, and the SDK puts its remembered flags back at the end as it always does.
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from unrealsdk.hooks import Type, add_hook, remove_hook
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

FUNC_DEFINED = 0x2              # UFunction::FunctionFlags: the function has a script body
FUNC_NATIVE = 0x400             # ... its body is native code (what the SDK sets for the length of a call)
_ID = "aurelia_calls_script"

_running: dict[str, int] = {}   # function path -> how many of our calls to it are under way
unmarked = [0]                  # how often the mark was taken off (dev status)
missed = [0]                    # calls our hook never saw (someone asked the SDK to skip hooks)


def _unmark(_obj: UObject, _args: WrappedStruct, _ret: Any, func: BoundFunction) -> None:
    function = func.func
    flags = int(function.FunctionFlags)
    if flags & FUNC_DEFINED and flags & FUNC_NATIVE:
        function.FunctionFlags = flags & ~FUNC_NATIVE
        unmarked[0] += 1


def script(function: BoundFunction, *args: Any, **kwargs: Any) -> Any:
    """`function(*args, **kwargs)`, safe against the game's script calling that function again while it runs."""
    target = function.func
    if not int(target.FunctionFlags) & FUNC_DEFINED:       # native through and through: nothing to protect
        return function(*args, **kwargs)
    path = target._path_name()
    if not _running.get(path):
        add_hook(path, Type.PRE, _ID, _unmark)
    _running[path] = _running.get(path, 0) + 1
    before = unmarked[0]
    try:
        return function(*args, **kwargs)
    finally:
        _running[path] -= 1
        if not _running[path]:
            del _running[path]
            remove_hook(path, Type.PRE, _ID)
        if unmarked[0] == before:
            missed[0] += 1
            unrealsdk.logging.warning(f"[Aurelia] calls: {path} ran with the SDK's native mark on (hooks were "
                                      "skipped for the call?): script calling it again would hang the game")


def status() -> list[str]:
    return [f"calls: {unmarked[0]} protected call(s) into script" + (f", {missed[0]} UNPROTECTED" if missed[0] else "")]
