"""Her battle voice (M6; RESEARCH.md §6.25): what her converted dialog graph needs at runtime, and her TPS-only lines.

Her dialog group comes with her converted pawn (tools/tps2bl2.py keeps it): her body class names it and her name tag, and
her pawn has its dialog component. The group answers BL2's own player events, at BL2's own paths
(`GD_Dialog_Player.VOBD_PL_Events.*`, `GD_DialogEvents_Generic.VOBD_Generic.*`). BL2 raises most of them itself
(`GD_Globals.Dialog.DialogGlobals`: jumping, kills and kill streaks, pain and death, downstate, loot, the map and skill
screens, vehicles), her animations and skills the rest (melee, Cold as Ice, her skills' own lines).

Event tags her package imports that aren't loaded when she plays are built here, at their paths, before her package loads
(as the setup does for her other TPS imports), so her group's events and her behaviors' triggers resolve:
- eight of BL2's own (melee, critical hits, chests, enemies incoming, throwing, drinking, breathing, a story voice mod),
  which BL2 keeps only in each class's own package (each carries its own copy): with no other class loaded they were None,
  and her melee line could never play;
- TPS's own (`GD_Cork_*`): freezing and shattering an enemy, being frozen, teammates' action skills, oxygen and the like.
A class package that loads later (a co-op partner's) uses the ones already loaded, as cooked copies do.

Lines TPS raised in ways BL2 doesn't are raised here on her pawn: freezing an enemy and shattering one (cryo.ON_FREEZE and
ON_FROZEN_KILL; TPS's player event FrozeEnemy and its shatter), and being frozen herself (cryo.ON_PLAYER_FROZEN). Her
group's chance nodes decide, as with every other line, whether she speaks.

DLC lines every class speaks in its own voice: of BL2's DLCs only Tiny Tina's Assault on Dragon Keep has them (scanned
2026-10-02: the Headhunter packs have none), three groups in `Aster_Startup_SF`, each talk act holding one line per
class's name tag. She gets a line of her own in each, a fixed stand-in from her set (STAND_INS), and her name tag joins
the group's.
"""

from __future__ import annotations

import copy
import time
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from .. import cryo
from ..core import actors, maps
from . import roster

_PRIORITY = "GD_Globals.Dialog.DialogPriority_{}"
_PLAYER_CLASS = actors.Field("WillowPlayerController", "PlayerClass")
_DIALOG = actors.Field("WillowPawn", "DialogComponent")
_classes: dict[str, UObject] = {}
# path -> priority (read from BL2's class packages for BL2's own, from TPS's Startup.upk for TPS's; 2026-10-02)
TAGS = {
    "GD_DialogEvents_Generic.VOBD_Generic.VOBD_GEN_Start_Melee": None,
    "GD_Dialog_Player.VOBD_PL_Events.VOBD_PL_CO_Open_Chest": 40,
    "GD_Dialog_Player.VOBD_PL_Events.VOBD_PL_React_Buff_Drink": 30,
    "GD_Dialog_Player.VOBD_PL_Events.VOBD_PL_React_Enemies_Incoming": 30,
    "GD_Dialog_Player.VOBD_PL_Events.VOBD_PL_React_Score_Critical_Hit": 30,
    "GD_Dialog_Player.VOBD_PL_Events.VOBD_PL_Start_Breathing": 30,
    "GD_Dialog_Player.VOBD_PL_Events.VOBD_PL_Start_Jack_Voice_Mod": 30,
    "GD_Dialog_Player.VOBD_PL_Events.VOBD_PL_Start_Throw": 30,
    **dict.fromkeys((f"GD_Cork_Dialog_Player.VOBD_PL_Events.VOBD_PL_{name}" for name in (
        "Menu_Select", "React_ASkill_Double", "React_ASkill_Enforcer", "React_ASkill_Generic", "React_ASkill_Gladiator",
        "React_ASkill_Lawbringer", "React_ASkill_Prototype", "React_Freeze_Enemy", "React_Shatter_Enemy",
        "Start_Lightsaber")), 40),
    **dict.fromkeys((f"GD_Cork_DialogEvents_Generic.VOBD_Generic.VOBD_GEN_{name}" for name in (
        "React_Buggy", "React_Buggy_Death", "React_GainO2", "React_Inspired", "React_Jetpack_Fail", "React_LeaveO2",
        "React_LostO2", "React_Pain_Vacuum", "React_Stingray", "React_Stingray_Death", "React_Target_Midair",
        "Start_FlyLanding", "Start_FlyTakeoff")), 60),
    **dict.fromkeys((f"GD_Cork_DialogEvents_Generic.VOBD_Generic.VOBD_GEN_{name}" for name in (
        "React_Frozen", "React_Pain_Cold")), 70),
    **dict.fromkeys((f"GD_Cork_DialogEvents_Generic.VOBD_Generic.VOBD_GEN_{name}" for name in (
        "React_Death_Cold", "React_Death_O2", "React_Shatter")), 90),
}
HER_NAME = "GD_Crocus_Dialog_Player.VOBD_Player_Huntress.DialogName_PL_Huntress"
HER_LINE = "Ake_Crocus_VOBD.Dlc_Crocus_VOBD_PL_Huntress.Ak_Play_Dlc_Crocus_VOBD_Huntress_{}"
# Dragon Keep's per-class groups -> her stand-in line (what raises each: read from Aster_Startup_SF, 2026-10-02)
STAND_INS = {
    "GD_Aster_Dialog_Spells.Group.DialogGroup_Spells": "PL_Start_Throw",            # a spell grenade thrown
    "GD_Aster_Dialog_Drunk.Group.DialogGroup_Drunk": "PL_CO_Idle",                  # the Grog Nozzle's drunkenness
    "GD_Aster_Dialog_CritDrop.Group.DialogGroup_CritDrop": "PL_CO_Find_Rare_Item",  # the Crit's loot on a critical hit
}
FREEZE_ENEMY = "GD_Cork_Dialog_Player.VOBD_PL_Events.VOBD_PL_React_Freeze_Enemy"
SHATTER_ENEMY = "GD_Cork_Dialog_Player.VOBD_PL_Events.VOBD_PL_React_Shatter_Enemy"
FROZEN = "GD_Cork_DialogEvents_Generic.VOBD_Generic.VOBD_GEN_React_Frozen"
FROZEN_GAP = 10.0               # seconds between her "frozen" lines: each cryo hit renews the status

_RF_ROOTSET = 0x4000
_tags: dict[str, UObject] = {}
_last_frozen: dict[str, float] = {}
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] dialog: {msg}")


def _once(key: str, msg: str) -> None:
    if key not in _said:
        _said.add(key)
        _log(msg)


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> UObject:
    flags = int(obj.ObjectFlags)
    if not flags & _RF_ROOTSET:
        obj.ObjectFlags = flags | _RF_ROOTSET
    return obj


def _package(path: str) -> UObject:
    pkg = _find("Package", path)
    if pkg is None:
        outer, _, name = path.rpartition(".")
        pkg = unrealsdk.construct_object("Package", _package(outer) if outer else None, name)
    return _root(pkg)


def ensure_tags() -> dict[str, UObject]:
    """The event tags her package imports that BL2 hasn't loaded, found or built. Before her package loads."""
    made = 0
    for path, priority in TAGS.items():
        tag = _tags.get(path) or _find("WillowDialogEventTag", path)
        if tag is None:
            outer, _, name = path.rpartition(".")
            tag = unrealsdk.construct_object("WillowDialogEventTag", _package(outer), name)
            if priority is not None:
                tag.Priority = _find("GearboxDialogPriority", _PRIORITY.format(priority))
            made += 1
        _tags[path] = _root(tag)
    if made:
        _log(f"built {made} of {len(TAGS)} event tags her package imports")
    return dict(_tags)


def _class(name: str) -> UObject:
    cls = _classes.get(name)
    if cls is None:
        cls = _classes[name] = unrealsdk.find_class(name)
    return cls


def _her_pawn(controller: UObject | None) -> UObject | None:
    """An Aurelia's pawn, for her controller; None for anyone else's (an enemy's mind, another class's player).
    Asked at every freeze and every frozen kill: a player's class and pawn are read through their fields, and an
    enemy's mind is told by its class (by name the three reads were 0.1 ms, and the class one fails slowly on a mind)."""
    if controller is None or not controller.Class._inherits(_class("WillowPlayerController")):
        return None
    if not roster.is_ours(_PLAYER_CLASS(controller)):
        return None
    return actors.PAWN_OF(controller)


def say(pawn: UObject | None, path: str, other: UObject | None = None) -> bool:
    """Raise one of her dialog events on her pawn (her group decides whether she speaks). The tags built here, or
    one her own package brought along."""
    tag = _tags.get(path) or _find("WillowDialogEventTag", path)
    if tag is None or pawn is None:
        return False
    component = (_DIALOG(pawn) if pawn.Class._inherits(_class("WillowPawn"))
                 else getattr(pawn, "DialogComponent", None))
    if component is None:
        return False
    try:
        component.TriggerEvent(EventTag=tag, Other=other, ObjectParameter=None, TemplateEventData=None)
    except Exception as ex:  # noqa: BLE001 - a line never breaks the game
        _once(f"say:{type(ex).__name__}", f"couldn't raise {path.rsplit('.', 1)[-1]}: {type(ex).__name__}: {ex}")
        return False
    return True


def _on_freeze(pawn: UObject, instigator: UObject | None) -> None:
    say(_her_pawn(instigator), FREEZE_ENEMY, pawn)


def _on_frozen_kill(pawn: UObject, killer: UObject | None, _source: Any) -> None:
    say(_her_pawn(killer), SHATTER_ENEMY, pawn)


def _on_player_frozen(pawn: UObject, instigator: UObject | None) -> None:
    if _her_pawn(getattr(pawn, "Controller", None)) != pawn:
        return
    key = pawn._path_name()
    now = time.monotonic()
    if now - _last_frozen.get(key, -FROZEN_GAP) < FROZEN_GAP:
        return
    _last_frozen[key] = now
    say(pawn, FROZEN, getattr(instigator, "Pawn", None) if instigator is not None else None)


def stand_in() -> int:
    """Her line in each DLC group that has one per class (STAND_INS). Once her package and the DLC's are loaded;
    idempotent. Returns how many groups changed."""
    name = _find("WillowDialogNameTag", HER_NAME)
    if name is None:
        return 0
    changed = 0
    for group_path, line in STAND_INS.items():
        group = _find("GearboxDialogGroup", group_path)
        event = _find("AkEvent", HER_LINE.format(line))
        if group is None or event is None:
            continue
        acts = [copy.copy(a) for a in group.TalkActs]      # copies: the array is replaced below
        added = False
        for act in acts:
            lines = [copy.copy(d) for d in act.TalkData]
            if not lines or any(d.NameTag == name for d in lines):
                continue
            mine = copy.copy(lines[0])
            mine.NameTag = name
            mine.TalkAkEvent = event
            act.TalkData = [*lines, mine]
            added = True
        if added:
            group.TalkActs = acts
            changed += 1
        if not any(t == name for t in group.NameTags):
            group.NameTags = [*list(group.NameTags), name]
    if changed:
        _log(f"her stand-in lines added to {changed} Dragon Keep groups")
    return changed


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _last_frozen.clear()
    try:
        stand_in()
    except Exception as ex:  # noqa: BLE001 - lines only
        _once(f"stand-in:{type(ex).__name__}", f"stand-in lines not added: {type(ex).__name__}: {ex}")


cryo.ON_FREEZE.append(_on_freeze)
cryo.ON_FROZEN_KILL.append(_on_frozen_kill)
cryo.ON_PLAYER_FROZEN.append(_on_player_frozen)

HOOKS = (_on_new_map,)
