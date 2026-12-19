"""Wolf & Saint: what TPS's native `PersonalAssistActionSkill` did that BL2's base ActionSkill doesn't.

The converter renames his action skill to BL2's base `ActionSkill`, and its behaviour graph is TPS's own (read with
dev/bpdgraph.py, 2026-10-18). BL2 raises `OnActionSkillActivated`, whose branch throws Saint's spawner; the
native class also raised `OnWolfActivate` (the throw animation, then Wolf's spawner projectile), and nothing in BL2
does. Wolf himself is all BL2 classes: his spawner's `Behavior_SpawnFromPopulationSystem` builds
`Pawn_Balance_PersonalAssistant` (a flying `WillowAIPawn`, `WillowMind` brain), whose behaviour tree has an Idle
action with `FollowType = Follow_Master` (512-1024): measured, he follows Wilhelm, holds at ~490 units, and the game
removes him ~38 s after he comes, two seconds after the skill ends. So:

- `OnWolfActivate` is raised on his skill when it starts (`ActionSkill.RunCustomEvent`, Wilhelm as instigator);
- the drones' spawn point is set where TPS puts them. The graph writes Wilhelm's world position into the spawn
  behaviour's offset, which BL2 adds to its context's position: Wolf came at twice Wilhelm's coordinates, 53,000
  units away. The offset is put back to a short hop from Wilhelm (beside him, at shoulder height) as the spawn runs.

Saint is a TPS interactive object (`IO_SupportDrone`, class `OzSupportDroneDefinition`, TPS-only); see `saint.py`.
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from ...core import calls

ARCHETYPE = "ActionSkill_AirPower"
ARCHETYPE_PATH = "GD_Enforcer_Skills.ActionSkill.ActionSkill_AirPower"
SPAWNERS = "GD_Enforcer_Skills.Projectiles."
# Where each drone comes, from its context (Wilhelm): Wolf to his right, Saint to his left, both above his head.
HOPS = {"Behavior_SpawnFromPopulationSystem_3": (80.0, -90.0, 140.0),      # Projectile_WolfSpawner
        "Behavior_SpawnFromPopulationSystem_25": (80.0, 90.0, 140.0)}      # Projectile_SaintSpawner


# Wolf's and Saint's materials: TPS's master for them (Master_CreatureEthereal) isn't in BL2 (core/looks.fit_orphans)
MATERIALS = ("Weap_Co_WilhelmDrone.Materials.Mati_Wilhelm_CombatDrone",
             "Weap_Co_WilhelmDrone.Materials.Mati_Wilhelm_SupportDrone")


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Wolf & Saint: {msg}")


def is_his(skill: UObject | None) -> bool:
    archetype = skill.ObjectArchetype if skill is not None else None
    return archetype is not None and archetype.Name == ARCHETYPE and archetype._path_name() == ARCHETYPE_PATH


@hook("WillowGame.WillowPawn:ActionSkillStarted", Type.POST)
def _wolf(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if is_his(getattr(obj, "MyActionSkill", None)):
        from ...core import looks  # noqa: PLC0415
        looks.fit_orphans(MATERIALS)            # before they are made (also a setup step: wilhelm/__init__.py)
    skill = getattr(obj, "MyActionSkill", None)
    if not is_his(skill) or int(skill.Role) != 3:          # ROLE_Authority: the game that runs the skill's graph
        return
    calls.script(skill.RunCustomEvent, "OnWolfActivate", obj, obj)   # its graph may raise another (core/calls.py)


@hook("WillowGame.Behavior_SpawnFromPopulationSystem:ApplyBehaviorToContext")
def _place(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    hop = HOPS.get(obj.Name)
    if hop is None or not obj._path_name().startswith(SPAWNERS):
        return
    offset = obj.SpawnLocOffset
    offset.X, offset.Y, offset.Z = hop


# Afterburner: "Increases Wolf's Air Speed". Its effect targets Wilhelm's pets, and BL2 never counts Wolf as one (his
# `PlayerMaster` is Wilhelm, `GetPetActors` answers nothing: measured 2026-10-22), so the effect reaches no one. Wolf's
# air speed (UE3's flying speed, an attribute-backed property) is raised by Wilhelm's Afterburner value (+30% at 5/5,
# read off the skill: core/skillstats.py; the attribute itself is core/tpsattributes.py's) when he comes.
WOLF = "Pawn_Cork_PersonalAssistant"
AIR_SPEED = "D_Attributes.Movement.AirSpeed"


@hook("WillowGame.WillowPawn:PossessedBy", Type.POST)
def _wolf_came(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    archetype = obj.ObjectArchetype
    if archetype is not None and archetype.Name == WOLF and int(obj.Role) == 3:
        from ...core import later  # noqa: PLC0415

        later.do(_afterburner, WeakPointer(obj), 10)


def _afterburner(ref: WeakPointer, tries: int) -> None:
    from ...core import later, skillstats  # noqa: PLC0415

    wolf = ref()
    if wolf is None or wolf.bDeleteMe:
        return
    pc = wolf.PlayerMaster
    if pc is None:                          # his master is set a moment after he is possessed
        if tries > 0:
            later.do(_afterburner, ref, tries - 1)
        return
    bonus = skillstats.total(pc, AIR_SPEED)
    if bonus > 0.0:
        wolf.AirSpeedBaseValue = float(wolf.AirSpeedBaseValue) * (1.0 + bonus)
        wolf.AirSpeed = float(wolf.AirSpeed) * (1.0 + bonus)


# The recall: TPS ends Wolf & Saint early when the action skill key is held (its native class read the key; the drones
# go as the skill ends). BL2 tells the server of the key pressed again while a skill runs (the second press,
# `ServerStartActionSkillActiveAbility`: Athena's throw uses it), so that press recalls them (a Discord report,
# 2026-11-20: "they don't recall holding the key").
_recalling = [False]


@hook("WillowGame.WillowPlayerController:ServerStartActionSkillActiveAbility")
def _recall(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    pawn = obj.Pawn
    skill = getattr(pawn, "MyActionSkill", None) if pawn is not None else None
    if _recalling[0] or not is_his(skill) or not pawn.IsActionSkillRunning():
        return None
    _recalling[0] = True
    try:
        # ended as its time running out ends it: its definition deactivated (pawn.EndActionSkill left the
        # definition running, and the skill never started again: measured 2026-11-20). Saint goes with it
        # (saint._skill_ended).
        calls.script(obj.Behavior_DeactivateSkill, obj.PlayerSkillTree.GetActionSkill(), False)
        world = pawn.WorldInfo.PawnList
        while world is not None:                # and Wolf, whom only his own lifetime ends otherwise
            following = world.NextPawn
            archetype = world.ObjectArchetype
            if archetype is not None and archetype.Name == WOLF and getattr(world, "PlayerMaster", None) == obj:
                calls.script(world.Behavior_Killed, None)
            world = following
        _log("recalled")
    finally:
        _recalling[0] = False
    return Block


HOOKS = (_wolf, _place, _wolf_came, _recall)
