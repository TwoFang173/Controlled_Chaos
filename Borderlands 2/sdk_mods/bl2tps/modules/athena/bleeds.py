"""Athena's bleed as TPS ran it: the count of enemies she has bleeding, and the bleed's own skill on each of them.

TPS's bleed status (GD_Bleed.StatusEffect.Status_Bleed) starts `GD_Bleed.Skills.Skill_BleedEffects` on the enemy it
is on - BL2's status definition has no field for that, so in BL2 the skill never ran (measured 2026-10-30). Its graph
is what TPS hung on the bleed:

- **Killed**: an enemy dying while it bleeds bursts in the name of the player who made it bleed (You've Got Red on
  You, "or dies while Bleeding": its OzBehavior_IsStatusEffectInstigator and Gib stand-ins, core/behaviours.py);
- **OnActivated/OnDeactivated**: the bleed's look on the enemy (coordinated effects);
- **Bleed/OnDeactivated**: `UpdateActiveBleedTargetCount`, a function of TPS's player that BL2's lacks.

So here: the count (twice a second) starts the skill on each enemy that bleeds and stops it when the bleed ends,
and an enemy that dies while it bleeds has the graph's Killed raised first (BL2 raises nothing for a skill on a dying
enemy).

**The count** (TPS's `ActiveBleedTargetCount`): Bloodlust's health regeneration (`Init_Bloodlust_Heal_Calc`) and Fury of
the Arena's fire rate and reload speed are that count times their own amounts. `Att_Rend_ActiveBleeds` reads it from
the body (an ObjectPropertyAttributeValueResolver), and BL2's body has no such property: all three gave nothing. The
resolver reads only BL2's attribute properties (a plain float or int read 0, measured), so it is pointed at
`PeripheralVision`: an attribute property of every pawn that is an AI's field of view, of no use on a player's body (0
on hers). The count is kept there (value and base value: the attribute system rebuilds a value from its base),
counted from the bleeds on live enemies, each for the player who started it. Measured: with the count at 2 her
health rose 747 -> 1116 in 3 s, at 0 not at all.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from ...core import actors, kernel, timers

ATTRIBUTE = "GD_Gladiator_Skills.Misc.Att_Rend_ActiveBleeds"
SKILL = "GD_Bleed.Skills.Skill_BleedEffects"
CARRIER = "PeripheralVision"
PAWN = "GD_Gladiator_Streaming.Pawn_Gladiator"
EVERY = 0.5

_next: list[float] = [0.0]               # the map clock's time of the next count
_bleeding: dict[int, Any] = {}          # enemy address -> WeakPointer: those with the bleed skill on (started here)
_said: set[str] = set()
deaths = {"bleeding": 0, "raised": 0}   # enemies that died while they bled, and the Killed raised for them (dev status)


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Athena's bleeds: {msg}")


def _once(key: str, msg: str) -> None:
    if key not in _said:
        _said.add(key)
        _log(msg)


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def carry() -> bool:
    """The attribute reads the count where it is kept (idempotent; nothing to do before her package is loaded).
    Starts the count. Returns True: nothing to wait for."""
    attribute = _find("AttributeDefinition", ATTRIBUTE)
    if attribute is None:
        return True
    chain = list(attribute.ValueResolverChain)
    resolver = chain[0] if chain else None
    if resolver is None or resolver.Class.Name != "ObjectPropertyAttributeValueResolver":
        return True
    if str(resolver.PropertyName) != CARRIER:
        resolver.PropertyName = CARRIER
        resolver.CachedProperty = None
        _log(f"{ATTRIBUTE.rpartition('.')[2]} reads {CARRIER}")
    return True


def _is_athena(pawn: UObject) -> bool:
    arch = pawn.ObjectArchetype
    return arch is not None and arch._path_name() == PAWN


def _bleed_of(enemy: UObject) -> Any | None:
    """The bleed on an enemy (its active status entry), or None."""
    component = enemy.GetStatusEffectsComponent()
    if component is None:
        return None
    for effect in component.ActiveStatusEffects:
        definition = effect.StatusEffectDefinition
        if definition is not None and "bleed" in definition.Name.lower():
            return effect
    return None


def _manager() -> Any:
    from mods_base import get_pc  # noqa: PLC0415
    pc = get_pc(possibly_loading=True)
    return pc.GetSkillManager() if pc is not None else None


def _count() -> None:
    """Each Athena's count of enemies bleeding by her hand, onto her body; the bleed skill on each bleeding enemy;
    run twice a second by `_tick`."""
    try:
        players = [p for p in actors.pawns() if p.Class.Name == "WillowPlayerPawn" and not p.bDeleteMe]
        athenas = [p for p in players if _is_athena(p)]
        if athenas or _bleeding:
            skill = _find("SkillDefinition", SKILL)
            manager = _manager()
            counts: Counter[Any] = Counter()
            seen: set[int] = set()
            for enemy in actors.live_ai_pawns():
                if enemy.GetHealth() <= 0:
                    continue
                bleed = _bleed_of(enemy)
                if bleed is None:
                    continue
                if bleed.EventInstigator is not None:
                    counts[bleed.EventInstigator] += 1
                address = enemy._get_address()
                seen.add(address)
                if skill is not None and manager is not None and enemy.Controller is not None \
                        and address not in _bleeding:
                    if not manager.IsSkillActive(enemy.Controller, skill):
                        manager.ActivateSkill(enemy.Controller, skill, None, 1)
                    _bleeding[address] = WeakPointer(enemy)
            for address in [a for a in _bleeding if a not in seen]:     # the bleed ran out (or the enemy is gone)
                enemy = _bleeding.pop(address)()
                if skill is not None and manager is not None and enemy is not None and not enemy.bDeleteMe \
                        and enemy.Controller is not None and manager.IsSkillActive(enemy.Controller, skill):
                    manager.DeactivateSkill(enemy.Controller, skill)
            for pawn in athenas:
                value = float(counts.get(pawn.Controller, 0))
                if float(getattr(pawn, CARRIER)) != value:
                    setattr(pawn, CARRIER, value)
                    setattr(pawn, f"{CARRIER}BaseValue", value)
    except Exception as ex:  # noqa: BLE001 - a skill's number is never worth the game
        _once(f"count:{type(ex).__name__}", f"count failed: {type(ex).__name__}: {ex}")


@hook("WillowGame.WillowPlayerController:PlayerTick", Type.POST)
def _tick(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """The count, twice a second on the map's clock (its own tick: the timers' queue is emptied at each new world, in
    a hook that may run after any of ours). Between counts it costs one clock read."""
    clock = timers.now()
    if clock < _next[0] and _next[0] - clock <= EVERY:
        return
    _next[0] = clock + EVERY
    _count()


@hook("WillowGame.WillowAIPawn:Died", Type.PRE)
def _died(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """An enemy dying while it bleeds: its bleed skill's Killed, before the status goes (the graph asks who made it
    bleed). Started now if the count hasn't yet (a bleed younger than half a second)."""
    try:
        if _bleed_of(obj) is None or obj.Controller is None:
            return
        deaths["bleeding"] += 1
        skill = _find("SkillDefinition", SKILL)
        manager = _manager()
        if skill is None or manager is None or skill.BehaviorProviderDefinition is None:
            return
        if not manager.IsSkillActive(obj.Controller, skill):
            manager.ActivateSkill(obj.Controller, skill, None, 1)
        running = next((s for s in manager.ActiveSkills if s is not None and s.Definition == skill
                        and s.SkillInstigator == obj.Controller), None)
        if running is not None:
            kernel.raise_event(running.ConsumerHandle, skill.BehaviorProviderDefinition, "Killed", obj)
            deaths["raised"] += 1
        _bleeding.pop(obj._get_address(), None)
    except Exception as ex:  # noqa: BLE001 - a burst is never worth the game
        _once(f"died:{type(ex).__name__}", f"a bleeding death failed: {type(ex).__name__}: {ex}")


@hook(timers.NEW_WORLD, Type.POST)
def _new_world(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A new world: the old one's enemies are forgotten, and the count starts at once."""
    _bleeding.clear()
    _next[0] = 0.0


HOOKS = (_died, _new_world, _tick)
