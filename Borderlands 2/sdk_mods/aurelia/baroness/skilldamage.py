"""BL2's player skill-damage curves, built at runtime for her skills (M4/M5; RESEARCH.md §6.8, §6.14 item 3).

Her skills size their damage with `GD_Balance_HealthAndDamage.HealthAndDamage.Init_PlayerSkillDamage` (and
`Init_PlayerSkillStatusEffectDamage` for damage over time). BL2 has both, with the same path, but only inside
each character's own streaming package (e.g. GD_Assassin_Streaming_SF), never in Startup. With only her class
loaded they don't exist, and her skill damage would fall to BL2's floor of 1 (Athena hit exactly that).

Built here from BL2's own values (dumped from GD_Assassin_Streaming_SF, 2026-10-01):
    value = Multiplier x Att_UniversalBalanceScaler ^ PlayerExperienceLevel
with Multiplier 8 (skill damage) or 1 (status damage). Both inputs are in Startup. When a BL2 character
loads its copy in co-op, the engine resolves to one object of the same values either way.
"""

from __future__ import annotations

import unrealsdk
from unrealsdk.unreal import UObject, WrappedStruct

from .. import cryo

OUTER = "GD_Balance_HealthAndDamage.HealthAndDamage"
NON_LETHAL_SLAG_HEADROOM = 3.0
CURVES = {"Init_PlayerSkillDamage": 8.0, "Init_PlayerSkillStatusEffectDamage": 1.0}
_SCALER = f"{OUTER}.Att_UniversalBalanceScaler"
_LEVEL = "D_Attributes.ExperienceResourcePool.PlayerExperienceLevel"
_RF_ROOTSET = 0x4000


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _init(constant: float = 0.0, attribute: UObject | None = None) -> WrappedStruct:
    return unrealsdk.make_struct("AttributeInitializationData", BaseValueConstant=constant, BaseValueAttribute=attribute,
                                 InitializationDefinition=None, BaseValueScaleConstant=1.0)


def ensure_curves() -> dict[str, UObject]:
    """The two curve objects, found (a BL2 class package already brought them) or built."""
    out = {}
    outer = unrealsdk.find_object("Package", OUTER)
    scaler = unrealsdk.find_object("AttributeDefinition", _SCALER)
    level = unrealsdk.find_object("AttributeDefinition", _LEVEL)
    for name, multiplier in CURVES.items():
        curve = _find("AttributeInitializationDefinition", f"{OUTER}.{name}")
        if curve is None:
            curve = unrealsdk.construct_object("AttributeInitializationDefinition", outer, name)
            formula = curve.ValueFormula
            formula.bEnabled = True
            formula.Multiplier = _init(multiplier)
            formula.Level = _init(0.0, scaler)
            formula.Power = _init(0.0, level)
            curve.ValueFormula = formula
        flags = int(curve.ObjectFlags)
        if not flags & _RF_ROOTSET:
            curve.ObjectFlags = flags | _RF_ROOTSET
        out[name] = curve
    return out


def player_skill_damage(context: UObject, status: bool = False) -> float:
    """The curve's value for this player (her graphs scale skill damage by it): the same formula, evaluated here
    for damage that Python deals in place of a graph."""
    scaler = unrealsdk.find_object("AttributeDefinition", _SCALER).GetValue(context)[0]
    level = unrealsdk.find_object("AttributeDefinition", _LEVEL).GetValue(context)[0]
    return CURVES["Init_PlayerSkillStatusEffectDamage" if status else "Init_PlayerSkillDamage"] * scaler ** level


def non_lethal_cap(pawn: UObject, context: UObject, slag_headroom: float = NON_LETHAL_SLAG_HEADROOM) -> float:
    """The most pre-scale cryo damage one of her skills may deal `pawn` by a Python `TakeDamage` without landing the
    killing blow. A mod `TakeDamage` that KILLS an enemy which then explodes on death - a grenade-dropping Bloodshot
    bandit, an EXP loader - sends the game's nested radius damage into a loop that never returns, and the game stands
    still (RESEARCH.md §6.100; the 0.7.1 Fragment Rain crash, read out of the hung game). Holding every such hit below
    a kill leaves the kill to the game (a gun, the shard, a death the game itself lands), where the death handling
    unwinds cleanly. The ceiling allows for every way the cryo hook later raises the hit so the cap holds however the
    damage lands: a frozen target (`BONUS_CAP`), slag (`slag_headroom`) and her cryo-damage skills (InstigatedIceDamage,
    read on the hit's instigator). Re-read from current health each hit, so a volley never kills by attrition. Returns
    0.0 when the enemy is already at a sliver (deal nothing). Shared by Fragment Rain, Custom Loads' nova and the
    Contract's cryo hits; `slam._hurt` deals a primary blow and is left to kill (its own note)."""
    headroom = float(pawn.GetHealth()) + float(pawn.GetShieldStrength()) - 1.0
    if headroom <= 0.0:
        return 0.0
    ceiling = max(1.0, cryo.attributes.recent_value(cryo.attributes.INSTIGATED_DAMAGE, context)) * slag_headroom
    if cryo.is_frozen(pawn):
        ceiling *= cryo.BONUS_CAP
    return headroom / ceiling
