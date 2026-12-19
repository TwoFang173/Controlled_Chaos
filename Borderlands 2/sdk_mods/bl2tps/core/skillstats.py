"""A player's total of a TPS skill stat BL2 never reads, as the game worked it out.

Some TPS skills raise an attribute whose value lands on a property BL2 doesn't have (TPS's native code read it): the
skill is switched on, its effect is applied and its modifier carries the right value, and nothing reads it (Nisha's
Tombstone, Athena's Omega-Senshu and Tear, measured 2026-10-22). The mod reads it here instead and acts on it itself
(core/dicecrits.py, core/tpsdamage.py, athena/aspis.py).

`total(pc, path)`: every active skill's applied effects on that attribute, added up (each effect's
`AttributeModifier.Value`: the game's own value for the skill's grade). Kept a quarter second a player and attribute:
a damage hook asks at every hit.
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject

from . import actors

SKILL_ACTIVE = 1
REFRESH = 0.25

_attributes: dict[str, Any] = {}                    # path -> the attribute (False: not loaded)
_raises: dict[tuple[str, str], bool] = {}           # (skill definition path, attribute path) -> does it raise it
_kept: dict[tuple[int, str], tuple[float, float]] = {}


def attribute(path: str) -> UObject | None:
    found = _attributes.get(path)
    if found is None:
        try:
            found = unrealsdk.find_object("AttributeDefinition", path)
        except ValueError:
            found = False
        _attributes[path] = found
    return found or None


def _skill_raises(definition: UObject, path: str, wanted: UObject) -> bool:
    key = (definition._path_name(), path)
    known = _raises.get(key)
    if known is None:
        known = _raises[key] = any(e.AttributeToModify == wanted for e in definition.SkillEffectDefinitions)
    return known


def total(pc: UObject | None, path: str) -> float:
    """The sum of the player's active skills' modifiers on the attribute at `path` (0.0 when none)."""
    if pc is None:
        return 0.0
    key = (pc._get_address(), path)
    when = actors.now()
    kept = _kept.get(key)
    if kept is not None and 0.0 <= when - kept[0] < REFRESH:
        return kept[1]
    value = 0.0
    wanted = attribute(path)
    manager = pc.GetSkillManager() if wanted is not None and hasattr(pc, "GetSkillManager") else None
    if manager is not None:
        for skill in manager.ActiveSkills:
            definition = skill.Definition if skill is not None else None
            if (definition is None or skill.SkillInstigator != pc or int(skill.SkillState) != SKILL_ACTIVE
                    or not _skill_raises(definition, path, wanted)):
                continue
            for applied in skill.SkillEffects:
                if applied.EffectData.AttributeToModify == wanted and applied.Modifier is not None:
                    value += float(applied.Modifier.Value)
    _kept[key] = (when, value)
    return value


def forget() -> None:
    _kept.clear()
