"""Calling the game's script from Python where that script may call the same function again.

(Lifted from bl2-claptrap, our Fragtrap port; its RESEARCH.md §6.1. Every TPS hunter needs it: Athena's Kinetic
Aspis hung the game on 2026-10-18 raising a custom event whose graph raised another, the same re-entry.)

**What goes wrong otherwise.** For as long as Python is inside a call to an Unreal function, the SDK marks that
function *native* (unrealsdk `bound_function_call_with_params`: `FunctionFlags |= FUNC_NATIVE` around ProcessEvent,
the old flags put back after). A call from script to script (`UObject::CallFunction`) believes the mark. A native
function reads its own arguments out of the caller's frame, so the engine hands it that frame; a function written in
script has the interpreter (`ProcessInternal`) for its body, which then runs *the caller's argument list* as if it
were code, reaches the list's end marker, which steps back onto itself, and never returns. The game stands still at
a full core, with no box and nothing in any log.

So a script function called from Python must not be called again by script before that call returns, and skill
activation is where it is: `pc.Behavior_ActivateSkill(package)` runs the package's graphs to their end, and one of
them runs `Behavior_ActivateSkill` again (2026-10-07, the first press of VaultHunter.EXE: his action skill's refund).
The Aurelia port's three "re-entry" hangs stood in the same three places of the game's code.

**What `script` does.** A function that has a script body doesn't need the mark: the engine runs anything "defined"
from ProcessEvent, as it does for its own events. A hook of ours on the very function runs after the SDK has set the
mark and before the engine reads it, and takes the mark off again for this one call. Calls nested in it then go the
game's own way, and the SDK puts its remembered flags back at the end as it always does.

Use it for every call that can run graphs or events before it returns (skills switched on and off, above all).

**What can't be called at all.** A function with a place in the engine's table of natives (`iNative`: `Destroy`,
`SetTimer`, `SetCollision`, `SetOwner`, `SetBase`, `SetPhysics`, `Trace`, the
iterators, a controller's `MoveTo` and `LineOfSightTo`, ...) is only ever reached from bytecode: ProcessEvent leaves
at once for one, so from Python it does nothing and answers zero, with no error (measured 2026-10-07: `Destroy()`
"returned False" and the actor stayed; the Aurelia port had put the same down to the moment of the call); but
`SetLocation` on a pawn did move it, 600 units, measured 2026-10-23: try a call before ruling it out). Go through a
script function that makes the call (`Behavior_Destroy()` for `Destroy`), or write the property
(`actor.Location = ...`).
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from unrealsdk.hooks import Type, add_hook, remove_hook
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

FUNC_DEFINED = 0x2              # UFunction::FunctionFlags: the function has a script body
FUNC_NATIVE = 0x400             # ... its body is native code (what the SDK sets for the length of a call)
_ID = "bl2tps_calls_script"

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
            unrealsdk.logging.warning(f"[BL2TPS] calls: {path} ran with the SDK's native mark on (hooks were "
                                      "skipped for the call?): script calling it again would hang the game")


def status() -> list[str]:
    return [f"calls: {unmarked[0]} protected call(s) into script" + (f", {missed[0]} UNPROTECTED" if missed[0] else "")]
