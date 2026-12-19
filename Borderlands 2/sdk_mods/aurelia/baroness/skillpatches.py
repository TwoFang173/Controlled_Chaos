"""The runtime patch layer: edits to her loaded TPS skill objects that the converter can't make (M5; RESEARCH.md
§6.14 item 2). Applied once, right after her package loads (roster's setup).

Laser-only damage events. A skill event lists alternative constraints (an SMG, or ..., or a laser). BL2 has no lasers,
and TPS's laser damage-source class (`OzWillowDmgSource_Laser`) doesn't exist in it, so the entry that named it
loads empty, and an empty entry matches any damage: Long Range Killer, Wintertide and the Servant helper would count
every weapon. Those three entries are dropped; each must still be the empty one, or it is left alone.
"""

from __future__ import annotations

import copy
from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject

# (skill, DamageEvents index, EventConstraints index): where TPS names its laser source (read from her TPS package).
LASER_ENTRIES = (
    ("Crocus_Baroness_ColdMoney.Skills.Wintertide", 0, 5),
    ("Crocus_Baroness_Huntress.Skills.LongRangeKiller", 0, 0),
    ("Crocus_Baroness_Servant.Skills.ContractualObligations_Servant", 2, 0),
)

_done: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] skill patches: {msg}")


def _find(path: str) -> UObject | None:
    try:
        return unrealsdk.find_object("SkillDefinition", path)
    except ValueError:
        return None


def _empty(entry: Any) -> bool:
    # BL2's SkillDamagedEventConstraintData has four of TPS's five fields (no NotOfDamageTypeConstraints)
    return (entry.DamageSourceConstraint is None and entry.DamageTypeConstraint is None
            and not entry.bMustBeCriticalDamage and not entry.bMustBeOneShotKill)


def _drop_laser_entries() -> list[str]:
    lines = []
    for path, event_index, entry_index in LASER_ENTRIES:
        key = f"laser:{path}"
        skill = _find(path)
        if key in _done or skill is None:
            continue
        _done.add(key)
        events = [copy.copy(e) for e in skill.DamageEvents]
        if event_index >= len(events) or entry_index >= len(events[event_index].EventConstraints):
            lines.append(f"{path}: no event {event_index} / entry {entry_index}; left alone")
            continue
        entries = list(events[event_index].EventConstraints)
        if not _empty(entries[entry_index]):
            lines.append(f"{path}: entry {entry_index} isn't the empty laser one; left alone")
            continue
        events[event_index].EventConstraints = [copy.copy(e) for i, e in enumerate(entries) if i != entry_index]
        skill.DamageEvents = events
        lines.append(f"{skill.Name}: dropped the laser-only entry ({len(entries)} -> {len(entries) - 1})")
    return lines


# Enemy-side skills that TPS keeps alive with a HealthStateExpressionEvaluator (healthy or injured). BL2's evaluator
# only knows players: on an AI mind it answers False (measured 2026-10-01), so Skill_ColdMoney_Enemy (Frostbite's
# and Whiteout's debuff, Avalanche's marker) was deactivated the moment it started and never reached an enemy.
# The constraint goes; the skill still ends with its instigator.
ENEMY_SKILLS = ("Crocus_Baroness_ColdMoney.Skills.Skill_ColdMoney_Enemy",)


def _drop_player_health_constraints() -> list[str]:
    lines = []
    for path in ENEMY_SKILLS:
        key = f"health:{path}"
        skill = _find(path)
        if key in _done or skill is None:
            continue
        _done.add(key)
        constraints = [copy.copy(c) for c in skill.SkillConstraints]
        kept = [c for c in constraints
                if c.Evaluator is None or c.Evaluator.Class.Name != "HealthStateExpressionEvaluator"]
        if len(kept) == len(constraints):
            lines.append(f"{skill.Name}: no health-state constraint; left alone")
            continue
        skill.SkillConstraints = kept
        lines.append(f"{skill.Name}: dropped its player-only health-state constraint ({len(constraints)} -> {len(kept)})")
    return lines


# Graph events that misbehave in BL2 and whose job Python does instead: (skill, event name).
# - Custom Loads' OnShotEnemy (its bonus hit and crit nova) hung BL2 in a native loop the moment it ran (2026-10-01,
#   twice); customloads.py applies the same effect from the damage pipeline.
# - EndTheContract's OnActivated (its retry loops switch the Contract's helpers off) spun forever the moment a contract
#   ended (2026-10-01, the same spin as the self-contract hang); contract.end() does its job.
# - Frigid Touch's OnCryoDamagedEnemy (its heal): BL2 raises a skill's damage event at most once in a tenth of a
#   second, so of cryo hits that land together only one healed (the user, 2026-10-06); frigidtouch.py heals for each.
DISABLED_EVENTS = (("Crocus_Baroness_Huntress.Skills.CustomLoads", "OnShotEnemy"),
                   ("Crocus_Baroness_Servant.Skills.ContractualObligations_EndTheContract", "OnActivated"),
                   ("Crocus_Baroness_ColdMoney.Skills.FrigidTouch", "OnCryoDamagedEnemy"))


def _disable_events() -> list[str]:
    lines = []
    for path, event in DISABLED_EVENTS:
        key = f"event:{path}:{event}"
        skill = _find(path)
        bpd = skill.BehaviorProviderDefinition if skill is not None else None
        if key in _done or bpd is None:
            continue
        _done.add(key)
        found = 0
        for seq in bpd.BehaviorSequences:
            for data in seq.EventData2:
                if str(data.UserData.EventName) == event and data.UserData.bEnabled:
                    data.UserData.bEnabled = False          # the array element is the BPD's own memory
                    found += 1
        lines.append(f"{skill.Name}: {event} turned off ({found})" if found else f"{skill.Name}: no {event}; left alone")
    return lines


# Contractual Obligations listens for the melee override, so that holding Melee presents a Contract and a tap plays
# the contract slap. The Contract binds automatically here (contract.py; melee signing is a later option, which needs
# a dueling block), so her melee stays her melee: the listening effect goes. Measured 2026-10-01: with it, the
# override attribute was 1 on her whenever the skill ran unpaused, i.e. whenever she had no Contract.
MELEE_OVERRIDE = "D_Attributes.SkillAttributes.IsSkillListeningForMeleeOverrideEvent"
NO_MELEE_OVERRIDE = ("Crocus_Baroness_Servant.Skills.ContractualObligations",)


def _drop_melee_override() -> list[str]:
    lines = []
    for path in NO_MELEE_OVERRIDE:
        key = f"melee:{path}"
        skill = _find(path)
        if key in _done or skill is None:
            continue
        _done.add(key)
        effects = [copy.copy(e) for e in skill.SkillEffectDefinitions]
        kept = [e for e in effects
                if e.AttributeToModify is None or e.AttributeToModify._path_name() != MELEE_OVERRIDE]
        if len(kept) == len(effects):
            lines.append(f"{skill.Name}: no melee-override effect; left alone")
            continue
        skill.SkillEffectDefinitions = kept
        lines.append(f"{skill.Name}: no longer takes over Melee ({len(effects)} -> {len(kept)} effects)")
    return lines


# Whiteout's card reads "Nearby Enemy Damage: -100%" at 5/5, which is TPS's own number and the engine applies as a
# division: it HALVES a nearby enemy's damage, it does not stop it (RESEARCH.md §6.87, §6.101, measured 4.0 -> 2.0
# inside 1024 units). Players read -100% as immunity and report it as a bug. Her description is clarified to say what
# it does - only while it is still the English one (the marker below), so a translated card keeps its own words; the
# number on the stat line is TPS's and untouched. The highlight markup is kept.
WHITEOUT = "Crocus_Baroness_ColdMoney.Skills.Whiteout"
WHITEOUT_ENGLISH_MARK = "decreased damage"          # a distinctive phrase of TPS's own English description
WHITEOUT_DESCRIPTION = ("While [skill]Cold as Ice[-skill] is active, enemies near you deal [skill]greatly reduced "
                        "damage[-skill], about half at 5/5. It weakens their attacks but never fully stops them.")


def _clarify_whiteout() -> list[str]:
    """Re-applied each time (no `_done` guard): if her package reloads with TPS's English text, it is clarified again."""
    skill = _find(WHITEOUT)
    if skill is None:
        return []
    current = str(skill.SkillDescription)
    if current == WHITEOUT_DESCRIPTION:
        return []                                   # already clarified; say nothing
    if WHITEOUT_ENGLISH_MARK not in current:
        return ["Whiteout: description isn't the English one; left alone (keeps its translation)"]
    skill.SkillDescription = WHITEOUT_DESCRIPTION
    return ["Whiteout: description clarified (-100% halves nearby damage, it doesn't stop it)"]


def apply() -> list[str]:
    """Patch her loaded skills (idempotent); the lines say what changed."""
    lines = (_drop_laser_entries() + _drop_player_health_constraints() + _disable_events() + _drop_melee_override()
             + _clarify_whiteout())
    for line in lines:
        _log(line)
    return lines
