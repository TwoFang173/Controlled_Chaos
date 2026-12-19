"""Her skill cards' numbers where BL2 applies them otherwise than they read (the players: Large Caliber's "-75%"
magazine, Whiteout's "-100%" enemy damage).

A skill's card prints each effect's raw total; for a negative scale on these two attributes BL2 divides instead of
subtracting (RESEARCH.md 6.87, 6.113: Whiteout halves nearby enemies' damage at 5/5, measured 4.0 -> 2.0; Large
Caliber's magazine 18 -> 10 at 5/5), which is exactly what TPS does and shows: -43% and -50%. So the game plays as TPS
and only the card was wrong. BL2 builds the card's lines natively (`SkillTreeGFxObject.GetSkillDescriptionForGrade`);
here its answer has each such "-N%" changed to the share the division really takes: 1 - 1 / (1 + N/100). Numbers
only, so every language's card is put right.
"""

from __future__ import annotations

import re
from typing import Any

from mods_base import hook
from unrealsdk.hooks import Block
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

# skill definition name -> the per-rank size of its divided penalty, in percent (its card shows -size x rank)
DIVIDED = {"LargeCalibur": 15, "Whiteout": 20}
_PERCENT = re.compile(r"-(\d+)%")
_inside = [False]


def real(shown: int) -> int:
    """What a divided "-shown%" really takes off, in whole percent."""
    return round((1.0 - 1.0 / (1.0 + shown / 100.0)) * 100.0)


def corrected(text: str, per_rank: int) -> str:
    """`text` with every "-N%" that is a whole number of ranks of `per_rank` given its real share."""
    def one(match: re.Match) -> str:
        shown = int(match.group(1))
        if shown == 0 or shown % per_rank:
            return match.group(0)
        return f"-{real(shown)}%"
    return _PERCENT.sub(one, text)


@hook("WillowGame.SkillTreeGFxObject:GetSkillDescriptionForGrade")
def _card(_obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    skill = args.SkillDef
    per_rank = DIVIDED.get(skill.Name) if skill is not None else None
    if per_rank is None or _inside[0]:
        return None
    _inside[0] = True
    try:
        text = func(args.SkillDef, args.Grade, args.GradeModifier, args.PlayerOwner, args.bIncludeHTML)
    finally:
        _inside[0] = False
    return Block, corrected(str(text), per_rank)


HOOKS = (_card,)
