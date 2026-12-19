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

from unrealsdk.unreal import UObject

from .. import cryo

NON_LETHAL_SLAG_HEADROOM = 3.0
# The curves themselves are core's now (every hunter's skills scale by them): core/skilldamage.py.
from ...core.skilldamage import CURVES, OUTER, ensure_curves, player_skill_damage  # noqa: E402,F401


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
