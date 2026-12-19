"""BL2's player skill-damage curves, for every hunter (lifted from the Baroness's module, RESEARCH.md §6.8, §6.14).

Skills size their damage with `GD_Balance_HealthAndDamage.HealthAndDamage.Init_PlayerSkillDamage` (and
`Init_PlayerSkillStatusEffectDamage` for damage over time). BL2 has both at that path, but only inside each BL2
character's own streaming package, never in Startup; the first copy loaded is the one every character's skills use.
BL2's values (dumped from GD_Assassin_Streaming_SF, 2026-10-01):

    value = Multiplier x Att_UniversalBalanceScaler ^ PlayerExperienceLevel        (Multiplier 8; status damage 1)

Built when missing, and REPAIRED when present with another formula: on 2026-10-18 a copy with multiplier 0 and no
level or power was in memory before the setup ran (Athena's thrown Aspis got 8 skill damage at level 20, not
8 x 1.13^20), and since the first copy wins, it would have been every character's, BL2's own included. Run before any
hunter's package loads and again after, so whatever loaded first carries BL2's formula.
"""

from __future__ import annotations

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import UObject, WrappedStruct

OUTER = "GD_Balance_HealthAndDamage.HealthAndDamage"
CURVES = {"Init_PlayerSkillDamage": 8.0, "Init_PlayerSkillStatusEffectDamage": 1.0}
SCALER = f"{OUTER}.Att_UniversalBalanceScaler"
LEVEL = "D_Attributes.ExperienceResourcePool.PlayerExperienceLevel"
_RF_ROOTSET = 0x4000


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] skill damage: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _init(constant: float = 0.0, attribute: UObject | None = None) -> WrappedStruct:
    return unrealsdk.make_struct("AttributeInitializationData", BaseValueConstant=constant, BaseValueAttribute=attribute,
                                 InitializationDefinition=None, BaseValueScaleConstant=1.0)


def _right(curve: UObject, multiplier: float, scaler: UObject, level: UObject) -> bool:
    f = curve.ValueFormula
    return (bool(f.bEnabled) and float(f.Multiplier.BaseValueConstant) == multiplier
            and f.Level.BaseValueAttribute == scaler and f.Power.BaseValueAttribute == level)


def ensure_curves() -> bool:
    """The two curves, built or repaired to BL2's formula, and rooted. False while BL2's inputs aren't loaded."""
    scaler = _find("AttributeDefinition", SCALER)
    level = _find("AttributeDefinition", LEVEL)
    if scaler is None or level is None:
        return False
    outer = scaler.Outer                         # the curves' own package (GD_Balance_HealthAndDamage.HealthAndDamage)
    for name, multiplier in CURVES.items():
        curve = _find("AttributeInitializationDefinition", f"{OUTER}.{name}")
        if curve is None:
            curve = unrealsdk.construct_object("AttributeInitializationDefinition", outer, name)
        elif not _right(curve, multiplier, scaler, level):
            _log(f"{name} had another formula; set to BL2's")
        if not _right(curve, multiplier, scaler, level):
            formula = curve.ValueFormula
            formula.bEnabled = True
            formula.Multiplier = _init(multiplier)
            formula.Level = _init(0.0, scaler)
            formula.Power = _init(0.0, level)
            curve.ValueFormula = formula
        flags = int(curve.ObjectFlags)
        if not flags & _RF_ROOTSET:
            curve.ObjectFlags = flags | _RF_ROOTSET
    return True


@hook("Engine.WorldInfo:NotifyMatchStarted", Type.POST)
def _at_map_start(*_args: object) -> None:
    # Measured 2026-10-18: right after the setup the curve was BL2's, and by the time a map had started it held a
    # multiplier of 0 again (nothing of the mod's carries it; the copy comes with something loaded later). A map
    # start puts it back before anyone's skill reads it; `ensure_curves` logs when it does.
    ensure_curves()


HOOKS = (_at_map_start,)


def player_skill_damage(context: UObject, status: bool = False) -> float:
    """The curve's value for this player: the same formula, for damage Python deals in place of a graph."""
    scaler = unrealsdk.find_object("AttributeDefinition", SCALER).GetValue(context)[0]
    level = unrealsdk.find_object("AttributeDefinition", LEVEL).GetValue(context)[0]
    return CURVES["Init_PlayerSkillStatusEffectDamage" if status else "Init_PlayerSkillDamage"] * scaler ** level
