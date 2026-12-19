"""The skill events TPS's native code raised and BL2's never does, raised on the hunters' skills from Python.

A TPS skill's graph can wait for an event its native skill system raised: `OzOnActionSkillBegin`/`End` (The Unforgiven,
Leadership), `OzOnGetSkillTarget` (The Unforgiven's targets), `OzOnFriendlyEnterInjuredState` (Commitment, Teamwork)...
(listed in the game 2026-10-18 from the loaded hunters' graphs). BL2's graph kernel runs such an event once it is
raised on the skill (`kernel.raise_event`, with the event's outputs in its order), which is what `tell` does: on each
active skill of the player whose graph has the event. Lifted in shape from our Fragtrap port's `tell_skills`.

Also the skill targets TPS kept per skill (`OZBehavior_AddSkillTarget`/`Get`/`Remove`): The Unforgiven marks each
enemy Nisha hits during Showdown and, when it ends, takes them one at a time - `GetSkillTarget` raises
`OzOnGetSkillTarget` with the next one, its graph bursts it and `RemoveSkillTarget` drops it, and it asks again.
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from . import kernel, natives

SKILL_ACTIVE = 1                                 # ESkillState
_listening: dict[str, frozenset[str]] = {}      # skill definition path -> the events its graph has
told: dict[str, int] = {}


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] skill events: {msg}")


def _events_of(definition: UObject) -> frozenset[str]:
    path = definition._path_name()
    if path not in _listening:
        names: set[str] = set()
        provider = definition.BehaviorProviderDefinition
        if provider is not None:
            for seq in provider.BehaviorSequences:
                for event in seq.EventData2:
                    names.add(str(event.UserData.EventName))
        _listening[path] = frozenset(names)
    return _listening[path]


LISTENERS_KEPT = 0.25                            # seconds a player's listeners to one event are kept
_listeners: dict[tuple[int, str], tuple[float, list[WeakPointer]]] = {}


def _skills_listening(pc: UObject, event: str) -> list[UObject]:
    """`pc`'s active skills whose graph has `event`. Walking every active skill is 1.6 ms with 42 of them (Jack ranked,
    2026-10-23), and some events come at every hit (a Digi-Jack or Wolf shot at, another player in co-op): so who
    listens is kept for a quarter second, and only those few are asked again whether they are still on."""
    key = (pc._get_address(), event)
    clock = float(pc.WorldInfo.TimeSeconds) if pc.WorldInfo is not None else 0.0
    kept = _listeners.get(key)
    if kept is None or not 0.0 <= clock - kept[0] < LISTENERS_KEPT:
        manager = pc.GetSkillManager()
        if manager is None:                     # another player's controller in a guest's game: no skills here
            return []
        found = [WeakPointer(skill) for skill in manager.ActiveSkills
                 if skill is not None and skill.Definition is not None and event in _events_of(skill.Definition)]
        kept = (clock, found)
        _listeners[key] = kept
        if len(_listeners) > 256:               # players come and go: never let it grow
            _listeners.clear()
            _listeners[key] = kept
    return [skill for skill in (ref() for ref in kept[1]) if skill is not None]


def tell(pc: UObject | None, event: str, *outputs: Any, only: UObject | None = None) -> int:
    """Raise `event` (with `outputs`, in the event's order) on each active skill of `pc` whose graph has it; `only`:
    on that skill definition alone. Returns how many were told."""
    if pc is None or not hasattr(pc, "GetSkillManager"):
        return 0
    count = 0
    for skill in _skills_listening(pc, event):
        if skill.Definition is None or (only is not None and skill.Definition != only):
            continue
        if skill.SkillInstigator != pc or int(skill.SkillState) != SKILL_ACTIVE:
            continue
        kernel.raise_event(skill.ConsumerHandle, skill.Definition.BehaviorProviderDefinition, event, *outputs)
        count += 1
    if count:
        told[event] = told.get(event, 0) + count
    return count


@hook("WillowGame.ActionSkill:OnActionSkillStarted", Type.POST)
def _action_began(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    pc = args.TheController
    if pc is not None:
        tell(pc, "OzOnActionSkillBegin", pc)


@hook("WillowGame.WillowPawn:ActionSkillEnded", Type.POST)
def _action_ended(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # the pawn's: by the end of ActionSkill.OnActionSkillEnded the skill has let go of its controller (measured)
    pc = obj.Controller
    if pc is not None:
        tell(pc, "OzOnActionSkillEnd", pc)


# --- skill targets (per player) ---------------------------------------------------------------------------------------
# Kept per player: The Unforgiven is the one skill that marks targets. Its marking (AddSkillTarget, in its secondary
# skill) links two objects - the skill and the hit pawn (the instance datum "Pawn" of the event's DamagedTarget, which
# the kernel resolves) - and the stand-in has one object slot: the pawn takes it. Taking and dropping them (Get/Remove)
# name the skill in their settings.
_targets: dict[int, list[WeakPointer]] = {}


def _alive(ref: WeakPointer) -> UObject | None:
    pawn = ref()
    if pawn is None or pawn.bDeleteMe:
        return None
    return pawn


def _owner(call: natives.Call) -> UObject | None:
    from .behaviours import controller_of  # noqa: PLC0415

    for thing in (call.context, getattr(call.self_object, "SkillInstigator", None), call.instigator):
        pc = controller_of(thing)
        if pc is not None and hasattr(pc, "PlayerSkillTree"):
            return pc
    return None


_last_hit: dict[int, WeakPointer] = {}          # a player's controller (address) -> the pawn they hit last


@hook("WillowGame.WillowAIPawn:TakeDamage", Type.PRE)
def _hit(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # The pawn a player is hitting: a skill's DamagedEnemy event runs inside this hit, and TPS handed it the hit pawn
    # as an event output (DamagedTarget) BL2's damage events don't fill (measured 2026-10-18: The Unforgiven's mark
    # read None). Asked by AddSkillTarget when its link comes back empty.
    pc = _instigator(args)
    if pc is not None and hasattr(pc, "PlayerSkillTree"):
        _last_hit[pc._get_address()] = WeakPointer(obj)
    elif pc is not None:
        _friendly_hit(obj, pc)


def _instigator(args: WrappedStruct) -> UObject | None:
    for name in ("InstigatedBy", "EventInstigator"):     # the declared name, and the engine's own
        try:
            return getattr(args, name)
        except AttributeError:
            continue
    return None


def players() -> list[UObject]:
    from . import behaviours  # noqa: PLC0415

    return [p.Controller for p in behaviours.players() if p.Controller is not None]


def _friendly_hit(pawn: UObject, attacker: UObject) -> None:
    """A friendly of a player (another player, a Digi-Jack, Wolf) hit by an enemy: `OzOnFriendlyDamaged` on that
    player's skills, with the enemy (Accountability: Jack's Digi-Jacks' attackers)."""
    enemy = getattr(attacker, "Pawn", None)
    if enemy is None:
        return
    for pc in players():
        me = pc.Pawn
        if me is None or me == pawn:
            continue
        try:
            friendly = str(getattr(pawn.GetOpinion(me), "name", "")) == "OPINION_Friendly"
        except Exception:  # noqa: BLE001
            friendly = False
        if friendly:
            tell(pc, "OzOnFriendlyDamaged", pc, None, None, enemy)


@hook("WillowGame.WillowPlayerPawn:TakeDamage", Type.PRE)
def _player_hit(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    attacker = _instigator(args)
    if attacker is not None and not hasattr(attacker, "PlayerSkillTree"):
        _friendly_hit(obj, attacker)


@hook("WillowGame.WillowPlayerPawn:SetupPlayerInjuredState", Type.POST)
def _player_down(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A player down: `OzOnFriendlyEnterInjuredState` on the other players' skills (Commitment, Teamwork)."""
    for pc in players():
        if pc.Pawn is not None and pc.Pawn != obj:
            tell(pc, "OzOnFriendlyEnterInjuredState", pc, obj)


@hook("Engine.Vehicle:DriverLeave", Type.PRE)
def _left_vehicle(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    driver = getattr(obj, "Driver", None)
    pc = getattr(driver, "Controller", None) if driver is not None else None
    if pc is not None and hasattr(pc, "PlayerSkillTree"):
        tell(pc, "OzOnExitedVehicle")


@hook("WillowGame.WillowPlayerController:NotifyChangedWeapon", Type.POST)
def _swapped(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if args.PreviousWeapon is not None and not args.bOffHandWeapon:
        tell(obj, "OzOnOldWeaponSwapped", obj, args.PreviousWeapon)


@hook("WillowGame.WillowPlayerPawn:ConditionalEndDuelOnHealthDepleted", Type.POST)
def _duel_over(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A duel over (its loser's health gone): `OzOnDuelEnded` on both duelists' skills."""
    if obj.HasActiveDuel():
        return
    for pc in players():
        tell(pc, "OzOnDuelEnded", pc)


@hook("WillowGame.StatusMenuExGFxMovie:OnClose", Type.POST)
def _menu_closed(*_args: Any) -> None:
    from mods_base import get_pc  # noqa: PLC0415

    pc = get_pc()
    if pc is not None:
        tell(pc, "OzOnMenuClosed", pc)


@hook("WillowGame.ActionSkill:OnActionSkillActiveAbilityActivated", Type.POST)
def _active_ability(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # BL2 raises it on the action skill; TPS also on the passives that wait for it (Leadership)
    pc = args.SkillInstigator
    if pc is not None and hasattr(pc, "PlayerSkillTree"):
        tell(pc, "OnActionSkillActiveAbilityActivated", pc, None, args.SkillTargetIfAvailable)


# TPS's "instinct" skill actions, as the skill event BL2's graphs wait for (Jack's kill skills wait for "Kill")
INSTINCT_EVENTS = {"ISA_KilledEnemy": "Kill"}


@natives.handles("OzBehavior_NotifyInstinctSkillAction")
def _instinct(call: natives.Call) -> int | None:
    """The player's skills told an action happened as if they did it (Leadership: a fallen Digi-Jack counts as
    Jack's kill, for his kill skills)."""
    event = INSTINCT_EVENTS.get(str(call.settings.get("SkillAction", "")))
    pc = _owner(call)
    if event is not None and pc is not None:
        tell(pc, event, pc, call.other)
    return natives.DEFAULT_OUTPUT


def slam_hit(_pawn: UObject, pc: UObject, enemy: UObject, where: tuple[float, float, float]) -> None:
    """An enemy hit by a player's slam (modules/baroness/slam.py's listener): TPS's slam events on their skills -
    "Slam Damage" (instigator, enemy: Hades Shackles), "SlamDamage" (the enemy at 1, where at 7: Rough Rider) and
    "Implode" (Epicenter, laid out as a damage event too)."""
    tell(pc, "Slam Damage", pc, enemy)
    tell(pc, "SlamDamage", pc, enemy, None, None, None, None, None, where)
    tell(pc, "Implode", pc, enemy, None, None, None, None, None, where)


# Skill damage events TPS kept for a damage source of its own (OzWillowDmgSource_Slam, _Laser): BL2 has no such class,
# so the converted filter is empty and the event fired on every hit the hunter dealt - every bullet of Athena's spawned
# Hades Shackles' shackles, and its tether's every shock spawned another (2026-10-18). The slam's are raised by
# slam_hit instead; BL2 has no lasers.
UNFILTERED = ("Slam Damage", "SlamDamage", "Implode", "Laser")
_HUNTER_SKILLS = ("GD_Gladiator_Skills", "GD_Enforcer_Skills", "GD_Lawbringer_Skills", "GD_Prototype_Skills",
                  "Quince_Doppel")


def strip_unfiltered() -> bool:
    """The setup step: those events taken off the hunters' skills (only where their filter is empty). The list is
    written anew from copies (the SDK's delete frees a live entry's strings, the Baroness's RESEARCH 6.57)."""
    import copy  # noqa: PLC0415

    removed = []
    for skill in unrealsdk.find_all("SkillDefinition", exact=False):
        if skill.Name.startswith("Default__") or not skill._path_name().startswith(_HUNTER_SKILLS):
            continue
        events = list(skill.DamageEvents)
        kept = [e for e in events if not (str(e.EventName) in UNFILTERED and all(
            c.DamageTypeConstraint is None and c.DamageSourceConstraint is None for c in e.EventConstraints))]
        if len(kept) < len(events):
            skill.DamageEvents = [copy.copy(e) for e in kept]
            removed.append(f"{skill.Name}: {len(events) - len(kept)}")
    if removed:
        unrealsdk.logging.info(f"[BL2TPS] skill events: unfiltered TPS damage events taken off ({', '.join(removed)})")
    return True


def last_hit(pc: UObject) -> UObject | None:
    ref = _last_hit.get(pc._get_address())
    return _alive(ref) if ref is not None else None


def _skill_of(call: natives.Call) -> UObject | None:
    return call.find("SkillDefinition", call.settings.get("SkillDef"))


@natives.handles("OZBehavior_AddSkillTarget", inputs={"trgtPawn": "object", "SkillDef": "raw"})
def _add_target(call: natives.Call) -> int | None:
    """The pawn just hit, marked (once) for the player's skill."""
    from .behaviours import pawn_of  # noqa: PLC0415

    pc = _owner(call)
    target = pawn_of(call.get("trgtPawn")) or (last_hit(pc) if pc is not None else None)
    if pc is None or target is None or target == getattr(pc, "Pawn", None):
        return natives.DEFAULT_OUTPUT
    marked = _targets.setdefault(pc._get_address(), [])
    if not any(r() == target for r in marked):
        marked.append(WeakPointer(target))
    return natives.DEFAULT_OUTPUT


@natives.handles("OZBehavior_GetSkillTarget", inputs={"SkillDef": "raw"})
def _get_target(call: natives.Call) -> int | None:
    """The next marked pawn handed to the skill's graph (`OzOnGetSkillTarget`); nothing when none is left."""
    pc, skill = _owner(call), _skill_of(call)
    if pc is None or skill is None:
        return natives.DEFAULT_OUTPUT
    marked = _targets.get(pc._get_address(), [])
    while marked and _alive(marked[0]) is None:
        marked.pop(0)
    if marked:
        tell(pc, "OzOnGetSkillTarget", pc, _alive(marked[0]), only=skill)
    return natives.DEFAULT_OUTPUT


@natives.handles("OZBehavior_RemoveSkillTarget", inputs={"SkillDef": "raw"})
def _remove_target(call: natives.Call) -> int | None:
    """The current marked pawn dropped (the one just handed out)."""
    pc = _owner(call)
    marked = _targets.get(pc._get_address(), []) if pc is not None else []
    if marked:
        marked.pop(0)
    return natives.DEFAULT_OUTPUT


def targets(pc: UObject) -> int:
    """Dev status: how many pawns the player has marked."""
    return sum(1 for r in _targets.get(pc._get_address(), []) if _alive(r) is not None)


# --- events TPS's native code raised that the audit found nothing raising (dev/skill_audit.py, 2026-10-22) ------------
# A damage event's outputs, in BL2's order (read from every loaded skill's links: Rough Rider's HitLocation at 7):
# SkillInstigator, Enemy, bWasCrit, HealthDamageDone, ShieldDamageDone, ExcessDamageDone, DamageSource, HitLocation.
_before_hit: dict[int, tuple[float, float]] = {}


def _shield(pawn: UObject) -> float:
    return float(pawn.GetShieldStrength()) if hasattr(pawn, "GetShieldStrength") else 0.0


@hook("WillowGame.WillowPlayerPawn:TakeDamage", Type.PRE)
def _unknown_before(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _instigator(args) is None and obj.Controller is not None and hasattr(obj.Controller, "PlayerSkillTree"):
        _before_hit[obj._get_address()] = (float(obj.GetHealth()), _shield(obj))


@hook("WillowGame.WillowPlayerPawn:TakeDamage", Type.POST)
def _unknown_after(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """Damage from no one (a fall, the world): TPS's "DamagedByUnknown" (Order counts it toward a stack, Divert Power
    and the Vengeance Cannon wake on it). BL2's damage events have no such kind (the converted one never fires)."""
    before = _before_hit.pop(obj._get_address(), None)
    pc = obj.Controller
    if before is None or pc is None:
        return
    health, shield = before[0] - float(obj.GetHealth()), before[1] - _shield(obj)
    if health <= 0.0 and shield <= 0.0:
        return
    where = args.HitLocation
    tell(pc, "DamagedByUnknown", pc, None, False, max(health, 0.0), max(shield, 0.0), 0.0, None,
         (where.X, where.Y, where.Z))


@hook("WillowGame.WillowAIPawn:Died", Type.POST)
def _party_kill(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """An enemy killed by a player: TPS's "OnPartyMemberKilledEnemy" on the other players' skills (Blood of the
    Guilty: "when you or an ally kills an enemy"; the player's own kill is BL2's KilledEnemy)."""
    killer = args.Killer
    if killer is None or not hasattr(killer, "PlayerSkillTree"):
        return
    for pc in players():
        if pc != killer:
            tell(pc, "OnPartyMemberKilledEnemy", pc)


@hook("WillowGame.WillowPickup:PickedUpBy", Type.POST)
def _picked_up(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """Anything picked up: TPS's "OnPickup" (Money is Power: its graph compares the player's money itself)."""
    pc = getattr(args.P, "Controller", None) if args.P is not None else None
    if pc is not None and hasattr(pc, "PlayerSkillTree"):
        tell(pc, "OnPickup")


CREDITS = 0                                     # ECurrencyType: money


@hook("WillowGame.WillowPlayerController:PurchaseWasMade", Type.POST)
def _purchase(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """Money spent at a vending machine: TPS's "OnPaidCashForUse" (Money is Power loses its stacks)."""
    if int(args.CurrencyType) == CREDITS and int(args.Price) > 0:
        tell(obj, "OnPaidCashForUse")


@hook("WillowGame.WillowPlayerController:PayForUsedObject", Type.PRE)
def _paid_for_use(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """Money paid to use something (a respawn, a slot machine...): also "OnPaidCashForUse"."""
    try:
        costs, currency, amount = obj.DoesObjectCostToUse(args.UsedObject, args.UsabilityType)
    except Exception:  # noqa: BLE001 - asked of the game in a hook: never break the use
        return
    if costs and int(currency) == CREDITS and int(amount) > 0:
        tell(obj, "OnPaidCashForUse")


HOOKS = (_action_began, _action_ended, _hit, _player_hit, _player_down, _left_vehicle, _swapped, _menu_closed,
         _active_ability, _duel_over,
         _unknown_before, _unknown_after, _party_kill, _picked_up, _purchase, _paid_for_use)
