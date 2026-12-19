"""VaultHunter.EXE: what TPS's native `FragtrapActionSkill` did (folded from bl2-claptrap, our Fragtrap port's
vaulthunter.py; its RESEARCH.md §4.4).

The converter turns his action skill's class into BL2's base `ActionSkill`; BL2 runs its graph (sounds and his line).
The native class did the rest, done here:

- **The draw.** His archetype lists fifteen action packages, each with a weight formula - TPS-native properties BL2's
  class has no place for, so the list is here, as TPS's own data reads (`SkillCandidates`, measured from his package
  2026-10-18). When the skill starts each formula is worked out for the player by the game's own
  `EvaluateInitializationData` (the weight attributes from TPS's Startup.upk, the situation skills that raise and
  lower them and the unlock conditions are his data, and run as such), and one package is drawn by weight.
- **The start.** After `ActivationDelay` (3 s: the "analyzing" screen) the drawn package's skill is activated on the
  player, as TPS's `ActivateSelectedSkill` did - through `calls.script`, since the package's graphs switch skills on
  and off through that very function before it returns (a re-entry that hangs the game otherwise).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from ...core import calls, kernel, roster, timers

ARCHETYPE = "GD_Prototype_Skills_GBX.ActionSkill.ActionSkill_VaultHunterEXE"
ACTIVATION_DELAY = 3.0                  # TPS: ActivationDelay
ROLE_AUTHORITY = 3
_W = "GD_Prototype_Skills_GBX.Misc.Weights."
_A = "GD_Prototype_ActionSkill.ActionPackages."
_G = "GD_Prototype_Skills_GBX.ActionPackages."


@dataclass(frozen=True)
class Package:
    name: str                   # TPS's DisplayName
    skill: str                  # the package's SkillDefinition
    weight: str                 # its weight formula (an AttributeInitializationDefinition)
    constant: float = 0.0       # the formula's base constant


# TPS's SkillCandidates, in its order (his archetype, GD_Prototype_Streaming_SF).
PACKAGES = (
    Package("Torgue Fiesta", _A + "ActionPackage_TorgueFiesta", _W + "Init_Weight_TorgueFiesta"),
    Package("Miniontrap", _G + "ActionPackage_MinionTrap", _W + "Init_Weight_MinionTrap"),
    Package("Funzerker", _A + "ActionPackage_Funzerker", _W + "Init_Weight_Funzerker"),
    Package("Laser Show", _G + "ActionPackage_LaserShow", _W + "Init_Weight_LaserMode"),
    Package("Mechromagician", _A + "ActionPackage_Mechromagician", _W + "Init_Weight_Mechromagician"),
    Package("One Shot Wonder", _G + "ActionPackage_OneShotWonder", _W + "Init_Weight_OneShotWonder"),
    Package("Pirate Ship Mode", _G + "ActionPackage_PirateShipMode", _W + "Init_Weight_PirateShipMode"),
    Package("Rubber Mode", _A + "ActionPackage_RubberMode", _W + "Init_Weight_RubberMode", 1.0),
    Package("Sacrifice", _G + "ActionPackage_Sacrifice", _W + "Init_Weight_Sacrifice"),
    Package("Blightbot", _A + "ActionPackage_Blightbot", _W + "Init_Weight_Blightbot"),
    Package("Med Bot", _G + "ActionPackage_MedBot", _W + "Init_Weight_MedBot"),
    Package("Clap-in-the-Box", _G + "ActionPackage_ClapInTheBox", _W + "Init_Weight_ClapInTheBox"),
    Package("Meat Unicycle", _G + "ActionPackage_MeatUnicyle", _W + "Init_Weight_MeatUnicyle"),
    Package("Gun Wizard", _G + "ActionPackage_GunWizard", _W + "Init_Weight_GunWizard"),
    Package("Ssssssshhhhhhhhh...trap", _A + "ActionPackage_Shhhhhhhhtrap", _W + "Init_Weight_ShhhhhhhhTrap"),
)
# Each package's mode picture: TPS's `SkillIcon2` (a field BL2's SkillDefinition lacks; read from his package
# 2026-11-19), shown by TPS's HUD slot machine and here by exescreen.py. In his package, kept resident (KEEP: nothing BL2 loads names them).
_M = "SharedFragtrapModes.FragtrapMode-"
ICONS = {
    "Torgue Fiesta": _M + "ButterFingers", "Miniontrap": _M + "Commando", "Funzerker": _M + "Gunzerker",
    "Laser Show": _M + "LaserShow", "Mechromagician": _M + "Mechcromancer", "One Shot Wonder": _M + "OneShotWonder",
    "Pirate Ship Mode": _M + "PirateShip", "Rubber Mode": _M + "Rubber", "Sacrifice": _M + "Sacrifice",
    "Blightbot": _M + "Siren", "Med Bot": _M + "MedBot", "Clap-in-the-Box": _M + "HotPotato",
    "Meat Unicycle": _M + "Psycho", "Gun Wizard": _M + "GunWizard", "Ssssssshhhhhhhhh...trap": _M + "Assassin",
}
# Ssssssshhhhhhhhh...trap's assassin mode starts TPS's "vision mode" sound, which muffles the rest of the game's sound,
# and his player events (PlayerEvents_Prototype, which BL2 can't load) stopped it when the mode ended: in BL2 gun
# sounds stayed muted for good (a Nexus report, 2026-11-17). Its end (the package's CE_AssassinMode_End) posts TPS's
# stop here.
ASSASSIN_END = "CE_AssassinMode_End"
ASSASSIN_STOP = ("Ake_Cork_FX_Player_Fragtrap.Skills.Action_Package.Assassin_Mode."
                 "Ak_Play_Cork_FX_Fragtrap_AssasinMode_ASkill_Stop")
# Only his archetype's TPS-native list referenced these, so they are kept resident (core/hunter.keep_resident).
KEEP = tuple(p.skill for p in PACKAGES) + tuple(p.weight for p in PACKAGES) + (ASSASSIN_STOP,) + tuple(f"SwfMovie'{icon}'" for icon in ICONS.values())

forced: list[str] = []                  # dev: the next draw gives this package (a name), whatever the weights say
last: dict[str, Any] = {}               # what the last draw saw
_evaluator: list[UObject | None] = [None]
_pending: dict[int, int] = {}           # the actor's address -> its start's timer


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] VaultHunter.EXE: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def is_his(skill: UObject | None) -> bool:
    archetype = skill.ObjectArchetype if skill is not None else None
    return archetype is not None and archetype._path_name() == ARCHETYPE


def weights(pc: UObject) -> list[tuple[Package, float]]:
    """Every package with its weight for this player, right now."""
    if _evaluator[0] is None:
        _evaluator[0] = unrealsdk.find_class("AttributeInitializationDefinition").ClassDefaultObject
    out = []
    for package in PACKAGES:
        formula = _find("AttributeInitializationDefinition", package.weight)
        value = unrealsdk.make_struct("AttributeInitializationData", BaseValueConstant=package.constant,
                                      BaseValueAttribute=None, InitializationDefinition=formula,
                                      BaseValueScaleConstant=1.0)
        try:
            weight = float(_evaluator[0].EvaluateInitializationData(value, pc))
        except Exception as ex:  # noqa: BLE001 - a formula that can't be read counts for nothing
            _log(f"{package.name}: weight not read ({type(ex).__name__}: {ex})")
            weight = 0.0
        out.append((package, max(weight, 0.0)))
    return out


def draw(pc: UObject) -> Package | None:
    """One package, by weight (TPS's native SelectSkill)."""
    table = [(p, w) for p, w in weights(pc) if _find("SkillDefinition", p.skill) is not None]
    last.clear()
    last["weights"] = {p.name: round(w, 3) for p, w in table}
    if forced:
        wanted = forced[0].lower().replace(" ", "")
        choice = next((p for p, _w in table if wanted in (p.name.lower().replace(" ", "") + p.skill.lower())), None)
        if choice is not None:
            last["drawn"] = f"{choice.name} (forced)"
            return choice
    total = sum(w for _p, w in table)
    if total <= 0.0:
        return None
    at = random.uniform(0.0, total)
    for package, weight in table:
        at -= weight
        if at <= 0.0 and weight > 0.0:
            last["drawn"] = package.name
            return package
    choice = next(p for p, w in reversed(table) if w > 0.0)
    last["drawn"] = choice.name
    return choice


def _start(skill_ref: WeakPointer, pc_ref: WeakPointer, package: Package) -> None:
    """TPS's ActivateSelectedSkill, once the delay has passed."""
    skill, pc = skill_ref(), pc_ref()
    if skill is not None:
        _pending.pop(skill._get_address(), None)
    if pc is None:
        return
    definition = _find("SkillDefinition", package.skill)
    if definition is None:
        _log(f"{package.name}: its skill {package.skill} is gone")
        return
    calls.script(pc.Behavior_ActivateSkill, definition, None, 0)
    last["started"] = package.name
    _log(f"{package.name} started")


@hook("WillowGame.ActionSkill:OnActionSkillStarted", Type.POST)
def _started(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if not is_his(obj) or int(obj.Role) != ROLE_AUTHORITY:
        return
    pc = args.TheController
    if pc is None:
        return
    kernel.ensure(args.TheWillowPawn)       # his player graph asks for "Self" from the package's first step on
    package = draw(pc)
    if package is None:
        _log("no package could be drawn (no weight above zero)")
        return
    _log(f"drew {package.name} of {last.get('weights')}")
    _pending[obj._get_address()] = timers.after(ACTIVATION_DELAY, _start, WeakPointer(obj), WeakPointer(pc), package)


ANALYZER = "GD_Prototype_Skills_GBX.ActionSkill.QCS_Analyzer"


def start_analyzer(pc: UObject | None) -> bool:
    """VaultHunter.EXE's analyzer on (its graph watches enemies, health, shields, ammo and co-op, and switches the
    situation skills that raise and lower the package weights). His action skill's graph starts it again each time
    the skill ends; before the first use nothing did (TPS's native class, presumably at spawn): the first draw was
    blind (measured 2026-10-18). True when it is on."""
    analyzer = _find("SkillDefinition", ANALYZER)
    if pc is None or analyzer is None or not hasattr(pc, "Behavior_ActivateSkill"):
        return False
    if not pc.GetSkillManager().IsSkillActive(pc, analyzer):
        calls.script(pc.Behavior_ActivateSkill, analyzer, None, 1)
    return bool(pc.GetSkillManager().IsSkillActive(pc, analyzer))


def _analyze(pc_ref: WeakPointer) -> None:
    pc = pc_ref()
    if pc is not None and pc.Pawn is not None and roster.is_ours(pc.PlayerClass) and is_fragtrap(pc):
        if start_analyzer(pc):
            _log("analyzer on")


def is_fragtrap(pc: UObject) -> bool:
    klass = pc.PlayerClass
    return klass is not None and klass.Name == "CharClass_Prototype"


@hook("WillowGame.WillowPawn:PossessedBy", Type.POST)
def _spawned(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    pc = args.C
    if pc is not None and getattr(pc, "PlayerClass", None) is not None and is_fragtrap(pc):
        timers.after(1.0, _analyze, WeakPointer(pc))       # once his skill tree is in place


@hook("WillowGame.ActionSkill:OnActionSkillEnded", Type.PRE)
def _ended(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # ended inside the analysis (his death, a map change): nothing starts afterwards (TPS's ClearTimer)
    ticket = _pending.pop(obj._get_address(), None) if is_his(obj) else None
    if ticket is not None and timers.cancel(ticket):
        _log("ended before its package started")


@hook("WillowGame.Behavior_RemoteCustomEvent:ApplyBehaviorToContext")
def _assassin_end(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if str(obj.CustomEventName) != ASSASSIN_END:
        return
    event = _find("AkEvent", ASSASSIN_STOP)
    for target in (args.SelfObject, args.ContextObject):
        pawn = getattr(target, "Pawn", None) if hasattr(target, "Pawn") else target
        if event is not None and pawn is not None and hasattr(pawn, "PlayAkEvent"):
            pawn.PlayAkEvent(event)
            _log("assassin mode's sound stopped")
            return


HOOKS = (_started, _ended, _spawned, _assassin_end)
