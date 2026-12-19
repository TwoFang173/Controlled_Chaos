"""TPS's native behaviours, run from Python (the hunters' skill effects BL2 has no class for).

The converter makes every behaviour class BL2 lacks a `Behavior_DebugMessage` (the "stand-in"): BL2 loads it, the
graph runs through it, and it does nothing. It keeps its TPS name (`OzBehavior_GetRandomEnemyInRange_0`), its place in
the graph and its variable links (by TPS property name); its TPS settings are in the hunter's natives file, written
with his build (converter/natives_data.py). Measured 2026-10-18 in bl2tps-test:

- `Behavior_DebugMessage:ApplyBehaviorToContext` is a script function, so one hook sees every stand-in run;
- a variable link names its property and caches nothing (`CachedProperty` None), and the kernel copies a linked input
  into the behaviour's property of that name before the call. A TPS name the stand-in hasn't is skipped - so `wire`
  points each link of a handled stand-in at one of the stand-in's own slots (`DebugObject`, `DebugFloat`, `DebugInt`,
  `DebugBool`, `DebugVector`; `Duration` a second float), and the handler reads its inputs there;
- an output is handed on by `BehaviorKernel.Publish<Kind>OutputVariable(KernelInfo, value)`, as BL2's behaviours do:
  a value only left in the slot never reached a named variable (2026-10-30, Inspire);
- `BehaviorKernel.ActivateBehaviorOutputLink(KernelInfo, id)` sends the graph down a numbered output (a branch).

A handler (`register`) is the TPS class's behaviour: it gets a `Call` (the stand-in, its settings, its context, its
inputs) and returns the output link to follow, or None for the default one. A stand-in whose class has no handler runs
as before (nothing); `unhandled` counts them by class.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

STAND_IN = "WillowGame.Behavior_DebugMessage:ApplyBehaviorToContext"
# a kind of value -> the stand-in's properties that can hold one, in order of use
SLOTS = {"object": ("DebugObject",), "float": ("DebugFloat", "Duration"), "int": ("DebugInt",),
         "bool": ("DebugBool",), "vector": ("DebugVector",)}
# a slot -> the kernel function that hands its value on as the behaviour's output of that kind, and its cast
_PUBLISH = {"DebugInt": ("PublishIntOutputVariable", int), "DebugFloat": ("PublishFloatOutputVariable", float),
            "Duration": ("PublishFloatOutputVariable", float), "DebugBool": ("PublishBoolOutputVariable", bool),
            "DebugObject": ("PublishObjectOutputVariable", None), "DebugVector": ("PublishVectorOutputVariable", None)}
LINK_INPUT, LINK_OUTPUT = 2, 3
DEFAULT_OUTPUT = None


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] natives: {msg}")


@dataclass(frozen=True)
class Native:
    """A TPS behaviour class run from Python. `inputs`/`outputs`: its linkable TPS properties and their kind (a key
    of SLOTS); a property of kind "raw" isn't moved to a slot (the handler reads its variable itself: an array)."""
    name: str
    run: Callable[[Call], int | None]
    inputs: dict[str, str] = field(default_factory=dict)
    outputs: dict[str, str] = field(default_factory=dict)


@dataclass
class Wiring:
    """One stand-in's links as `wire` left them: TPS property -> the slot it now uses, and its variables' types."""
    slots: dict[str, str] = field(default_factory=dict)
    variables: dict[str, list[tuple[str, int]]] = field(default_factory=dict)   # prop -> [(variable name, type)]


_natives: dict[str, Native] = {}
_settings: dict[str, dict[str, Any]] = {}       # in-game path -> {"class": ..., "settings": {...}}
_wiring: dict[str, Wiring] = {}                 # in-game path -> its links
_wired: set[int] = set()                        # the stand-ins (by address) whose links point at slots
unhandled: Counter[str] = Counter()
ran: Counter[str] = Counter()
last: dict[str, Any] = {}                       # each class's last run: the output it took (dev status)
faults: dict[str, str] = {}
_kernel: list[UObject | None] = [None]


def register(native: Native) -> Native:
    _natives[native.name] = native
    return native


def handles(name: str, inputs: dict[str, str] | None = None, outputs: dict[str, str] | None = None
            ) -> Callable[[Callable[[Call], int | None]], Native]:
    """Decorator: `@natives.handles("OzBehavior_ArrayAt", inputs={...}, outputs={...})` over the run function."""
    def make(run: Callable[[Call], int | None]) -> Native:
        return register(Native(name, run, dict(inputs or {}), dict(outputs or {})))
    return make


def class_of(behaviour: UObject) -> str:
    entry = _settings.get(behaviour._path_name())
    return entry["class"] if entry else re.sub(r"_\d+$", "", behaviour.Name)


# --- the settings files ------------------------------------------------------------------------------------------------
CARRIED = "__carried__"                         # converter/natives_data.CARRIED
OBJECTS = "__objects__"                         # converter/natives_data.OBJECTS
DIALOG = "__dialog__"                           # converter/natives_data.DIALOG
ICONS = "__icons__"                             # converter/natives_data.ICONS
icons: dict[str, list[str]] = {}                # skill path -> [its icon package, its picture's texture]
_objects: dict[str, dict[str, Any]] = {}        # TPS-only objects' settings, by path (Blood Rush's definition)


def object_settings(path: str | None) -> dict[str, Any]:
    """The settings of a TPS-only object a behaviour names (BL2 can't load it): from the build's natives file."""
    return (_objects.get(path or "") or {}).get("settings", {})
_carried: list[str] = []
_RF_ROOTSET = 0x4000


def load(files: list[Path]) -> int:
    """Read the hunters' natives files (converter.character.natives_file), replacing what was read before."""
    _settings.clear()
    _carried.clear()
    icons.clear()
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            _log(f"{path.name} not read ({type(ex).__name__}: {ex})")
            continue
        _carried.extend(data.pop(CARRIED, []))
        _objects.update(data.pop(OBJECTS, {}))
        data.pop(DIALOG, None)                  # core/hunter.py reads it, before his package loads
        icons.update(data.pop(ICONS, {}))       # core/skillicons.py's table
        _settings.update(data)
    return len(_settings)


def keep_carried() -> tuple[int, int]:
    """Root every object the hunters' Startup packages carried (found / listed). Most are referenced only by what BL2
    can't see - TPS-native properties, a behaviour graph's variable values - and were collected: 8 of Wilhelm's 11
    class mod bonuses were gone in a game (2026-10-18), and a graph's formula would be next."""
    found = 0
    for path in _carried:
        try:
            obj = unrealsdk.find_object("Object", path)
        except ValueError:
            continue
        flags = int(obj.ObjectFlags)
        if not flags & _RF_ROOTSET:
            obj.ObjectFlags = flags | _RF_ROOTSET
        found += 1
    return found, len(_carried)


# --- the links ----------------------------------------------------------------------------------------------------------
def _assign(native: Native) -> dict[str, str]:
    """Each linkable property of a native -> a slot: inputs and outputs of one kind share a slot (the kernel writes the
    inputs before the call; an output is published, Call.put); two inputs (or two outputs) of a kind take the next
    one."""
    out: dict[str, str] = {}
    for props in (native.inputs, native.outputs):
        used: Counter[str] = Counter()
        for prop, kind in props.items():
            slots = SLOTS.get(kind)
            if not slots:
                continue
            if used[kind] >= len(slots):
                _log(f"{native.name}: no slot left for {prop} ({kind})")
                continue
            out[prop] = slots[used[kind]]
            used[kind] += 1
    return out


def wire() -> int:
    """Point the links of every handled stand-in at its slots. Run once his packages are loaded (and again after a
    later load: a stand-in already wired is left alone). Returns how many stand-ins were wired now."""
    by_outer: dict[Any, list[UObject]] = {}
    for behaviour in unrealsdk.find_all("Behavior_DebugMessage", exact=True):
        if behaviour.Name.startswith(("Behavior_DebugMessage", "Default__")) or class_of(behaviour) not in _natives:
            continue
        by_outer.setdefault(behaviour.Outer, []).append(behaviour)
    count = 0
    for bpd, behaviours in by_outer.items():
        try:
            sequences = bpd.BehaviorSequences
        except AttributeError:                  # a nested behaviour (an ActorList's list): no links of its own
            continue
        mine = {b._path_name(): b for b in behaviours}
        for seq in sequences:
            for data in seq.BehaviorData2:
                behaviour = data.Behavior
                if behaviour is None:
                    continue
                path = behaviour._path_name()
                if path not in mine:
                    continue
                if behaviour._get_address() in _wired:      # its links point at slots already
                    continue
                native = _natives[class_of(behaviour)]
                slots = _assign(native)
                wiring = _wiring[path] = Wiring()
                a = data.LinkedVariables.ArrayIndexAndLength
                for k in range(a >> 16, (a >> 16) + (a & 0xFFFF)):
                    link = seq.ConsolidatedVariableLinkData[k]
                    prop = str(link.PropertyName)
                    s0 = link.LinkedVariables.ArrayIndexAndLength
                    wiring.variables[prop] = [
                        (str(seq.VariableData[seq.ConsolidatedLinkedVariables[j]].Name),
                         int(seq.VariableData[seq.ConsolidatedLinkedVariables[j]].Type))
                        for j in range(s0 >> 16, (s0 >> 16) + (s0 & 0xFFFF))]
                    if prop in slots:
                        link.PropertyName = slots[prop]
                        wiring.slots[prop] = slots[prop]
                _wired.add(behaviour._get_address())
                count += 1
    return count


_files: list[Callable[[], list[Path]]] = [lambda: []]


def use_files(provider: Callable[[], list[Path]]) -> None:
    """Where the enabled hunters' natives files are (the bootstrap knows the game folder and who is enabled)."""
    _files[0] = provider


def prepare() -> bool:
    """The setup step: read the natives files and wire the stand-ins (after the hunters' packages are loaded)."""
    files = _files[0]()
    count = load(files)
    kept, listed = keep_carried()
    if kept < listed:
        _log(f"{listed - kept} of {listed} carried objects already gone (a package loaded before the setup)")
    wired = wire()
    _log(f"{count} TPS behaviours' settings from {len(files)} file(s); {wired} stand-ins wired to "
         f"{len(_natives)} handlers")
    return True


@hook("Engine.WorldInfo:NotifyMatchStarted", Type.POST)
def _at_map_start(*_args: object) -> None:
    if _settings:
        wired = wire()                          # anything loaded since (a stand-in already wired is left alone)
        if wired:
            _log(f"{wired} more stand-ins wired")


# --- a run --------------------------------------------------------------------------------------------------------------
class Call:
    """One run of a stand-in: what the game handed it, its TPS settings, its linked inputs (and where to put outputs)."""

    def __init__(self, behaviour: UObject, args: WrappedStruct, path: str) -> None:
        self.behaviour = behaviour
        self.args = args
        self.path = path
        self.settings: dict[str, Any] = (_settings.get(path) or {}).get("settings", {})
        self.wiring = _wiring.get(path) or Wiring()
        self.context: UObject | None = args.ContextObject
        self.self_object: UObject | None = args.SelfObject
        self.instigator: UObject | None = args.MyInstigatorObject
        self.other: UObject | None = args.OtherEventParticipantObject

    def linked(self, prop: str) -> bool:
        return prop in self.wiring.slots

    def variables(self, prop: str) -> list[tuple[str, int]]:
        """The variables linked to `prop` (name, type) - for a "raw" property the handler reads itself."""
        return self.wiring.variables.get(prop, [])

    def get(self, prop: str, default: Any = None) -> Any:
        """A linked input's value (from its slot), else the TPS setting, else `default`."""
        slot = self.wiring.slots.get(prop)
        if slot is not None:
            return getattr(self.behaviour, slot)
        return self.settings.get(prop, default)

    def put(self, prop: str, value: Any) -> None:
        """An output for the graph: into its slot, and published to the kernel, as BL2's own behaviours hand theirs
        on (the slot alone never reached a named variable: Inspire's player count stayed 0, 2026-10-30). Each native
        has at most one output of a kind, which is what the kernel's Publish<Kind>OutputVariable addresses. Not
        linked: dropped."""
        slot = self.wiring.slots.get(prop)
        if slot is None:
            return
        if slot == "DebugVector" and isinstance(value, (tuple, list)):
            value = unrealsdk.make_struct("Vector", X=float(value[0]), Y=float(value[1]), Z=float(value[2]))
        setattr(self.behaviour, slot, value)
        publish, cast = _PUBLISH.get(slot, (None, None))
        if publish is None:
            return
        if _kernel[0] is None:
            _kernel[0] = unrealsdk.find_class("BehaviorKernel").ClassDefaultObject
        stored = getattr(self.behaviour, slot)
        try:
            getattr(_kernel[0], publish)(self.args.KernelInfo, cast(stored) if cast is not None else stored)
        except Exception as ex:  # noqa: BLE001 - the slot keeps the value; a graph never stops over a publish
            faults[f"publish {prop}"] = f"{type(ex).__name__}: {ex}"

    def find(self, cls: str, path: str | None) -> UObject | None:
        if not path:
            return None
        try:
            return unrealsdk.find_object(cls, path)
        except ValueError:
            return None


def _follow(args: WrappedStruct, link: int) -> None:
    if _kernel[0] is None:
        _kernel[0] = unrealsdk.find_class("BehaviorKernel").ClassDefaultObject
    _kernel[0].ActivateBehaviorOutputLink(args.KernelInfo, link)


@hook(STAND_IN, Type.PRE)
def _apply(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    name = class_of(obj)
    native = _natives.get(name)
    if native is None:
        if not obj.Name.startswith("Behavior_DebugMessage"):
            unhandled[name] += 1
        return None
    path = obj._path_name()
    try:
        link = native.run(Call(obj, args, path))
    except Exception as ex:  # noqa: BLE001 - a skill effect that fails never stops the graph or the game
        if name not in faults:
            _log(f"{name} failed: {type(ex).__name__}: {ex}")
        faults[name] = f"{type(ex).__name__}: {ex}"
        return Block
    ran[name] += 1
    last[name] = link
    if link is not None:
        _follow(args, link)
    return Block


HOOKS = (_apply, _at_map_start)


def status() -> list[str]:
    lines = [f"natives: {len(_natives)} handled TPS behaviours, {len(_settings)} settings read, {len(_wiring)} wired; "
             f"ran {sum(ran.values())}"]
    if unhandled:
        lines.append("  unhandled: " + ", ".join(f"{k} x{v}" for k, v in unhandled.most_common(8)))
    if faults:
        lines.append("  faults: " + "; ".join(f"{k}: {v}" for k, v in faults.items()))
    return lines
