"""Jack's skills that work through his Digi-Jacks: what TPS's native code did that BL2's doesn't.

A Digi-Jack's own graphs (his AI, his death) do the work of Jack's Greater Good skills, and two things in them pointed
at Jack in TPS but point at the Digi-Jack in BL2 (read from his package, 2026-11-20, after a play-tester's report:
"optimism isn't working", "potential is bugged", "his clones are also bugged"):

- **checks**: a branch runs only while one of Jack's skills is active (`SkillExpressionEvaluator`: Potential's Shock
  Nova as he comes, Optimism's explosion as he dies, and Collaborate, Diversify, On My Mark, Resolute, You Have My
  Shield's). BL2 asks the Digi-Jack, who has no skills, so the branches never ran. Each skill of Jack's that a
  Digi-Jack's graphs ask about is kept running on the Digi-Jack too while it runs on his Jack, at his Jack's grade
  (its effects are the cards' placeholder lines on TPS's accuracy pool: nothing a Digi-Jack uses).
- **events**: his death and kills tell Jack's skills (`Behavior_SkillCustomEvent`: CloneDied to Optimism, Teamwork,
  Leadership, Commitment, Collaborate; CloneGibbed to Accountability; his kills to Take Their Freedom). BL2 delivers
  them to the Digi-Jack's own skills: the event is sent again with his Jack as its context.
- **healing**: Take Their Freedom's heal hurt the Digi-Jacks (see _healed).
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from ...core import calls, timers

DIGI_JACK = "Pawn_DigiJack"
HIS_GRAPHS = "GD_Quince_JackClone."         # his AI, death and body: whose skill checks and events are Jack's
JACKS = "Quince_Doppel_"                    # Jack's own skill packages
SYNC_EVERY = 0.5
_checked: list[UObject] = []
_busy = [False]


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Digi-Jack skills: {msg}")


def _is_digi_jack(pawn: UObject | None) -> bool:
    archetype = getattr(pawn, "ObjectArchetype", None) if pawn is not None else None
    return archetype is not None and archetype.Name.startswith(DIGI_JACK)     # his badass too


def checked() -> list[UObject]:
    """Jack's skills a Digi-Jack's graphs ask about (read once, from the loaded graphs)."""
    if not _checked:
        seen = set()
        for evaluator in unrealsdk.find_all("SkillExpressionEvaluator"):
            skill = evaluator.Skill
            if (skill is not None and evaluator._path_name().startswith(HIS_GRAPHS)
                    and skill._path_name().startswith(JACKS) and skill._path_name() not in seen):
                seen.add(skill._path_name())
                _checked.append(skill)
    return _checked


def _sync(ref: WeakPointer) -> None:
    digi = ref()
    if digi is None or digi.bDeleteMe:
        return
    mind, master = digi.Controller, digi.PlayerMaster
    if mind is not None and master is not None and not _busy[0]:
        manager = master.GetSkillManager()
        _busy[0] = True
        try:
            for skill in checked():
                on = bool(manager.IsSkillActive(master, skill))
                has = bool(manager.IsSkillActive(mind, skill))
                if on and not has:
                    grade = max(int(master.GetSkillGradeByDef(skill)), 1)
                    calls.script(mind.Behavior_ActivateSkill, skill, None, grade)
                elif has and not on:
                    calls.script(mind.Behavior_DeactivateSkill, skill, False)
        finally:
            _busy[0] = False
    timers.after(SYNC_EVERY, _sync, ref)


@hook("WillowGame.WillowPawn:PossessedBy", Type.POST)
def _came(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _is_digi_jack(obj) and int(obj.Role) >= 3:
        try:
            _sync(WeakPointer(obj))         # at once: Potential's nova is asked for as he comes
        except Exception as ex:  # noqa: BLE001 - never stop him coming
            _log(f"not synced: {type(ex).__name__}: {ex}")


@hook("WillowGame.Behavior_SkillCustomEvent:ApplyBehaviorToContext")
def _to_jack(obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    if _busy[0] or not obj._path_name().startswith(HIS_GRAPHS):
        return None
    digi = next((o for o in (args.ContextObject, args.SelfObject) if _is_digi_jack(o)), None)
    master = getattr(digi, "PlayerMaster", None) if digi is not None else None
    jack = master.Pawn if master is not None else None
    if jack is None:
        return None
    _busy[0] = True
    try:
        func(jack, args.KernelInfo, jack, args.MyInstigatorObject, args.OtherEventParticipantObject, args.EventData)
    finally:
        _busy[0] = False
    return Block


# Take Their Freedom heals Jack and his Digi-Jacks on a kill with TPS's healing damage type (GD_Healing): BL2 has no
# healing type, and on an AI it was plain damage: every kill took 969 off each Digi-Jack at level 20 until one died
# (measured 2026-11-20). A hit of a healing type on a Digi-Jack heals him by its amount instead.
HEALING_TYPES = "DmgType_Healing"


# Nor are they hurt by each other or by their Jack: their shots' splash and Optimism's blast ("damaging all nearby
# enemies") hit the other Digi-Jack (2604 of 7749, measured), as BL2 spares only players among its allies.


def _his_side(controller: UObject | None, digi: UObject) -> bool:
    if controller is None:
        return False
    if controller == digi.PlayerMaster:
        return True
    return _is_digi_jack(getattr(controller, "Pawn", None))


@hook("WillowGame.WillowAIPawn:TakeDamage")
def _healed(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    if not _is_digi_jack(obj):
        return None
    causer = args.DamageCauser
    kind = getattr(causer, "DamageTypeDefinition", None) if causer is not None else None
    if kind is not None and kind.Name.startswith(HEALING_TYPES):
        health, top = float(obj.GetHealth()), float(obj.GetMaxHealth())
        if health > 0.0:
            obj.SetHealth(min(top, health + max(float(args.DamageAmount), 0.0)))
        return Block
    if _his_side(args.InstigatedBy, obj) or (causer is not None and causer._path_name().startswith(HIS_GRAPHS)):
        return Block
    return None


HOOKS = (_came, _to_jack, _healed)
