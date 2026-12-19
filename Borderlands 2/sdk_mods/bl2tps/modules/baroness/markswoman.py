"""Markswoman's aim speed (Nexus 1147250, "Supposed to give 20% aim speed per rank, not actually granting bonus").

The skill has two effects: critical hit damage through BL2's `PlayerCriticalHitBonus` (works), and aim speed through
the TPS attribute `D_Crocus_Attributes.GameplayAttributes.PlayerZoomTimeModifierNet`. That attribute reads a
`WillowPlayerPawn` property BL2 does not have (`ZoomTimeModifierNet`), so it resolves to 0 and the aim-speed half does
nothing (RESEARCH §6.87's note; measured again here, the attribute reads 0.0 and the pawn has no zoom-time property).

BL2 has no aim-speed attribute at all, so the effect is reproduced where the game actually zooms: a hook on the
weapon's `GetZoomTime` scales the zoom-in time down by the rank, the same -20% a rank TPS applies. The dead attribute
effect is left on the skill so the card still advertises Aim Speed.
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Block
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

MARKSWOMAN = "Crocus_Baroness_Huntress.Skills.Markswoman"
PER_RANK = 0.20          # TPS: PlayerZoomTimeModifierNet is -0.2 a rank (a -20% scale on the zoom-in time)
FLOOR = 0.02             # at 5/5 TPS's scale reaches zero; keep a sliver so the zoom still resolves

_skill: UObject | None = None
_scaling = [False]       # calling the original from inside the hook re-enters it; this scales the time once only


def _markswoman() -> UObject | None:
    global _skill  # noqa: PLW0603
    if _skill is None:
        try:
            _skill = unrealsdk.find_object("SkillDefinition", MARKSWOMAN)
        except ValueError:
            _skill = None
    return _skill


@hook("WillowGame.WillowWeapon:GetZoomTime")
def _zoom_time(obj: UObject, _args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    """Faster aim for whoever holds the weapon and has Markswoman: her own rank, so each player in co-op gets theirs.
    A holder with no grades (an enemy's gun) is left alone."""
    if _scaling[0]:
        return None
    pawn = obj.Instigator or obj.Owner
    controller = pawn.Controller if pawn is not None else None
    skill = _markswoman()
    if controller is None or skill is None:
        return None
    try:
        rank = int(controller.GetSkillGrade(skill))
    except Exception:  # noqa: BLE001 - an AI holder has no GetSkillGrade/skills
        return None
    if rank <= 0:
        return None
    _scaling[0] = True
    try:
        base = float(func())
    finally:
        _scaling[0] = False
    return Block, base * max(FLOOR, 1.0 - PER_RANK * rank)


HOOKS = (_zoom_time,)
