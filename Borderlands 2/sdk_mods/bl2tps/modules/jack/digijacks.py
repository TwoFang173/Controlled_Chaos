"""Expendable Assets: what TPS's native `OzDoppelgangingActionSkill` did that BL2's base ActionSkill doesn't.

His action skill's own graph summons the Digi-Jacks (read with dev/bpdgraph.py, 2026-10-18): a Metronome ticks once a
second, and while fewer than two stand (TPS's own cap, `CompareFloat_55` 0 vs 2) it spawns one through
`GD_Pop_DigiJack`, left then right. BL2 runs all of that. What the native class supplied, and what was missing:

- **his master.** A Digi-Jack came with no `PlayerMaster`. His own brain checks, once a second, his distance from his
  master against `Att_DigiJack_DespawnDistance` (1600) and despawns past it; with no master it measured him from the
  world's origin (54,650 units, `CompareFloat_7`) and killed him two seconds after he came. He is given his Jack (his
  owner, Jack's controller) as he comes, and that check is given the real distance to Jack's body.
- **his level.** The spawn takes its game stage from the action skill actor, which has none: every Digi-Jack came at
  level 0 with 100 health. The spawn is made again at Jack's level (5703 health at 20).
"""

from __future__ import annotations

import math
from typing import Any

import unrealsdk
from mods_base import get_pc, hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

ACTION_SKILL = "Quince_Doppel_Skills.ActionSkill.ActionSkill_SummonDigiJack"
DIGI_JACK = "Pawn_DigiJack"
BALANCE = "DigiJack"                       # his balances (PawnBalance_DigiJack and its badass)
DESPAWN_CHECK = ("GD_Quince_JackClone.AI.AIDef_DigiJack_BaseAndBadass:AIBehaviorProviderDefinition_0."
                 "Behavior_CompareFloat_7")
_busy = [False]


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Expendable Assets: {msg}")


def _is_digi_jack(pawn: UObject) -> bool:
    archetype = pawn.ObjectArchetype
    return archetype is not None and archetype.Name.startswith(DIGI_JACK)     # Pawn_DigiJack_Badass too


def _jack_running(world: UObject, near: Any | None = None) -> UObject | None:
    """A Jack whose Expendable Assets is running (the nearest to `near` when there are several)."""
    best, best_d = None, None
    pawn = world.PawnList
    while pawn is not None:
        skill = getattr(pawn, "MyActionSkill", None)
        arch = skill.ObjectArchetype if skill is not None else None
        if arch is not None and arch._path_name() == ACTION_SKILL:
            d = 0.0 if near is None else (pawn.Location.X - near.X) ** 2 + (pawn.Location.Y - near.Y) ** 2
            if best_d is None or d < best_d:
                best, best_d = pawn, d
        pawn = pawn.NextPawn
    return best


@hook("Engine.Pawn:PostBeginPlay", Type.POST)
def _his_master(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if not _is_digi_jack(obj):
        return
    from ...core import explosionfx  # noqa: PLC0415
    explosionfx.fit()                   # his clone package is in now: Potential's and Optimism's blasts (every game)
    if int(obj.Role) < 3:
        return
    owner = obj.Owner
    if owner is None or not owner.Class._inherits(unrealsdk.find_class("PlayerController")):
        jack = _jack_running(obj.WorldInfo, obj.Location)
        owner = jack.Controller if jack is not None else None
    if owner is None:
        _log("a Digi-Jack came with no Jack to serve")
        return
    obj.PlayerMaster = owner
    obj.UpdatePlayerMaster()


@hook("WillowGame.PopulationFactoryBalancedAIPawn:CreatePopulationActor")
def _his_level(obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    balance = getattr(obj, "PawnBalanceDefinition", None)
    if _busy[0] or balance is None or BALANCE not in balance.Name or int(args.GameStage) > 0:
        return None
    pc = get_pc(possibly_loading=True)
    jack = _jack_running(pc.WorldInfo, args.SpawnLocation) if pc is not None else None
    pri = jack.Controller.PlayerReplicationInfo if jack is not None and jack.Controller is not None else None
    if pri is None:
        return None
    _busy[0] = True
    try:
        made = func(args.Master, args.Opportunity, args.SpawnLocationContextObject, args.SpawnLocation,
                    args.SpawnRotation, int(pri.ExpLevel), args.AwesomeLevel)
    finally:
        _busy[0] = False
    return Block, made


@hook("WillowGame.Behavior_CompareFloat:ApplyBehaviorToContext")
def _distance_to_jack(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if obj.Name != "Behavior_CompareFloat_7" or obj._path_name() != DESPAWN_CHECK:
        return
    digi = args.ContextObject
    master = getattr(digi, "PlayerMaster", None)
    jack = master.Pawn if master is not None else None
    if digi is None or jack is None:
        return
    a, b = digi.Location, jack.Location
    obj.ValueA = math.sqrt((a.X - b.X) ** 2 + (a.Y - b.Y) ** 2 + (a.Z - b.Z) ** 2)


# The summon's two "is this one still standing?" checks (its once-a-second Metronome: while fewer than two stand, one more
# comes beside Jack). They read the Digi-Jacks the spawns saved (JackClone, JackClone2). TPS's native class kept those
# current; in BL2 they keep pointing at the first two even once removed (run 1600 from him, or their life run out), so
# the summon counted two forever and none came again for the rest of the skill ("they don't keep respawning", a
# play-tester and the user, 2026-11-21; measured: both checks read WillowAIPawn_2/_3, bDeleteMe, health 0). Clearing a
# dead one wasn't enough: the new ones aren't saved over it, and two more came every second (eight at once). So the
# checks are given what TPS's count was: the first sees one of his Digi-Jacks if one lives, the second if two do.
STANDING_CHECKS = ("Behavior_CompareObject_104", "Behavior_CompareObject_108")


def _his_live_clones(jack: UObject) -> list[UObject]:
    controller = jack.Controller
    out = []
    pawn = jack.WorldInfo.PawnList
    while pawn is not None:
        if (pawn is not jack and not pawn.bDeleteMe and _is_digi_jack(pawn) and pawn.Controller is not None
                and getattr(pawn, "PlayerMaster", None) == controller and pawn.GetHealth() > 0):
            out.append(pawn)
        pawn = pawn.NextPawn
    return out


@hook("WillowGame.Behavior_CompareObject:ApplyBehaviorToContext")
def _still_standing(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    name = obj.Name
    if name not in STANDING_CHECKS or not obj._path_name().startswith(ACTION_SKILL):
        return
    skill = args.ContextObject
    jack = getattr(skill, "Owner", None) if skill is not None else None
    if jack is None or getattr(jack, "Controller", None) is None:
        return
    live = _his_live_clones(jack)
    k = STANDING_CHECKS.index(name)
    obj.ObjectA = live[k] if k < len(live) else None


# Ending it early: TPS ends Expendable Assets when the action skill key is pressed again (its native class read the key)
# and his Digi-Jacks go with it. BL2 tells the server of that second press (`ServerStartActionSkillActiveAbility`, as
# Athena's throw and Wilhelm's recall use) and did nothing with it: "I cant end skill early either" (a Nexus comment,
# 2026-11-20). The skill is ended as its time running out ends it (its definition deactivated: the meter goes and the
# cooldown starts), and his live Digi-Jacks with it.
_ending = [False]
ended_early = [0]                          # dev status


@hook("WillowGame.WillowPlayerController:ServerStartActionSkillActiveAbility")
def _end_early(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    from ...core import calls  # noqa: PLC0415

    jack = obj.Pawn
    skill = getattr(jack, "MyActionSkill", None) if jack is not None else None
    arch = skill.ObjectArchetype if skill is not None else None
    if _ending[0] or arch is None or arch._path_name() != ACTION_SKILL or not jack.IsActionSkillRunning():
        return None
    _ending[0] = True
    try:
        clones = _his_live_clones(jack)
        calls.script(obj.Behavior_DeactivateSkill, obj.PlayerSkillTree.GetActionSkill(), False)
        for clone in clones:
            if not clone.bDeleteMe and clone.GetHealth() > 0:
                calls.script(clone.Behavior_Killed, None)
        ended_early[0] += 1
        _log(f"ended early ({len(clones)} Digi-Jacks gone)")
    finally:
        _ending[0] = False
    return Block


HOOKS = (_his_master, _his_level, _distance_to_jack, _still_standing, _end_early)
