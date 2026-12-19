"""Frigid Touch's healing, for every cryo hit (RESEARCH.md §6.78).

TPS's skill (the one with the fridge on its icon) is a kill skill: for some seconds after a kill a share of the cryo
damage she deals comes back to her as health; its card says "Cryo Damage Life Steal", 2% a rank. Its graph does that
on its damage event, "she damaged an enemy with cryo": it adds up what the hit did (health, shield and what was left
over), takes the share, and heals her by it with BL2's healing damage.

That event comes at most once in a tenth of a second (measured in BL2: an SMG's hits 0.117 s apart each raised it;
two hits 0.09 s apart, one of them; a shotgun's fifteen pellets in two volleys, twice). The limit is the graph's
own, TPS's data: the event's `ReTriggerDelay` is 0.1 (RESEARCH.md §6.89), so TPS heals the same way. Of cryo hits
that land together only one heals there: one pellet of a volley, one of two bullets of a fast gun, and with Cold as
Ice on a frozen enemy the status' tick but not the shard's hit that comes with it (11 a hit while the enemy isn't
frozen, 0.5 once it is). The user, 2026-10-06: "the healing provided from the skill that has a fridge icon doesn't
seem to as mentioned in the card. I only ever heal by 1 of 4 HP clumps."

So the graph's event is switched off (skillpatches.py `DISABLED_EVENTS`) and the same is done from the damage hook,
which sees every hit (cryo.AFTER_DAMAGE): while her Frigid Touch runs, each cryo hit of hers on an enemy adds the
damage it deals (critical hits and all, and the killing hit's in full: as the graph counted it) times the skill's
share to what she is owed, and she is healed by it at the next tick, as the graph healed her: BL2's healing damage, in
her name, as a skill's. Whether it runs and at what rank is the game's own to say (asked of its skill manager at most
four times a second, and again after any enemy's death: a kill is what starts it).

Which of the two it is, is a setting, "Frigid Touch": All Pellets Heal (the above, and what the mod starts with) or
One Pellet Heals (TPS's: a cryo hit of hers within a tenth of a second of the last one that counted doesn't count,
as the graph's event would not have come for it).

The host's game does this for every player, as it deals every player's damage.
"""

from __future__ import annotations

import time
from typing import Any

import unrealsdk
from mods_base import SpinnerOption, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from .. import cryo
from ...core import later, maps
from . import behaviours

# The user, 2026-10-07, on a setting for it like Silver Lining's and I Never Miss's: "add the equivalent options,
# because I don't think anyone will understand 0.1s or Per Shot". So the choices say what a shotgun's blast does. The
# description fits the options menu's three lines.
ONE_HEALS, ALL_HEAL = "One Pellet Heals", "All Pellets Heal"
heal_option = SpinnerOption(
    "Frigid Touch", ALL_HEAL, [ONE_HEALS, ALL_HEAL], wrap_enabled=True,
    description=("One Pellet Heals: of cryo hits that land together one heals, as in The Pre-Sequel. All Pellets "
                 "Heal: every one does, each pellet of a shotgun's blast."))
OPTIONS = (heal_option,)
RETRIGGER = 0.1                         # seconds: the `ReTriggerDelay` of the graph's event in TPS

SKILL = "Crocus_Baroness_ColdMoney.Skills.FrigidTouch"
EVENT = "OnCryoDamagedEnemy"            # the graph's event this stands in for
SHARE = "Crocus_Baroness_ColdMoney.Misc.Att_FrigidTouch_LifeStealAmount"   # a rank's share: TPS's 0.02
SHARE_DEFAULT = 0.02
CHECK_EVERY = 0.25                      # seconds between two looks at whether it runs for a player
_ACTIVE = 1                             # ESkillState.SKILL_Active
PLAYER = "WillowPlayerPawn"

_skill: list[UObject | None] = [None]
_share: list[float | None] = [None]
_rank: dict[str, tuple[float, int]] = {}                # controller -> (when looked, the rank it runs at; 0: it doesn't)
_owed: dict[str, list[Any]] = {}                        # controller -> [the controller (weak), health owed]
_counted: dict[str, float] = {}                         # controller -> when a hit of hers last counted (One Pellet Heals)
_queued = [-1.0]                                        # when the payment was queued (time.monotonic); -1: it isn't


def _definition() -> UObject | None:
    if _skill[0] is None:
        try:
            _skill[0] = unrealsdk.find_object("SkillDefinition", SKILL)
        except ValueError:
            return None
    return _skill[0]


def share() -> float:
    """A rank's share of cryo damage, as her package has it."""
    if _share[0] is None:
        try:
            _share[0] = float(unrealsdk.find_object("AttributeDefinition", SHARE).ValueResolverChain[0].ConstantValue)
        except (ValueError, AttributeError, IndexError, TypeError):
            return SHARE_DEFAULT
    return _share[0]


def running_rank(pc: UObject, now: float) -> int:
    """The rank her Frigid Touch runs at for this player right now (a class mod's ranks included), 0 when it
    doesn't run. The game's own state, looked at again when the last look is CHECK_EVERY old (`now`: any clock that
    runs on; the damage hook's is `time.monotonic`).

    The game is asked for her copy of the skill (`GetActiveSkillForInstigatorByDefinition`: the first in its list
    that is hers, 7 us). Up to 0.6.1 the list was walked here, two reads for each skill running: half a millisecond
    with all her skills on, at every hit of Cold as Ice's shard (its hits are a third of a second apart, so each
    was a fresh look) and after every kill."""
    key = pc._path_name()
    known = _rank.get(key)
    if known is not None and 0.0 <= now - known[0] < CHECK_EVERY:
        return known[1]
    rank = 0
    skill = _definition()
    if skill is not None and int(pc.GetSkillGradeByDef(skill)) > 0:
        entry = pc.GetSkillManager().GetActiveSkillForInstigatorByDefinition(pc, skill)
        if entry is not None and int(entry.SkillState) == _ACTIVE:
            rank = int(entry.Grade)
    _rank[key] = (now, rank)
    return rank


def _on_hit(hit: cryo.Hit) -> None:
    """A hit as the game has worked it out and cryo has changed it (cryo.AFTER_DAMAGE): her cryo hits on enemies
    while Frigid Touch runs add to what she is owed."""
    if not hit.cryo:
        return
    pc = hit.instigator
    if pc is None:
        return
    target = hit.target
    if target is None or target.Class.Name == PLAYER:
        return
    dealt = hit.final
    if dealt <= 0.0:
        return
    now = time.monotonic()
    rank = running_rank(pc, now)
    if rank <= 0:
        return
    key = pc._path_name()
    if heal_option.value != ALL_HEAL:
        last = _counted.get(key)
        if last is not None and 0.0 <= now - last < RETRIGGER:
            return                                  # TPS's event would not have come for this one
        _counted[key] = now
    row = _owed.get(key)
    if row is None:
        _owed[key] = [WeakPointer(pc), dealt * share() * rank]
    else:
        row[1] += dealt * share() * rank
    if not 0.0 <= now - _queued[0] < 1.0:           # not queued, or queued and dropped (a new map, the mod off and on)
        _queued[0] = now
        later.do(_pay)


def _pay() -> None:
    """The next tick after her hits: each player owed is healed, once, by the sum."""
    _queued[0] = -1.0
    owed = list(_owed.values())
    _owed.clear()
    for ref, amount in owed:
        pc = ref()
        pawn = pc.Pawn if pc is not None else None
        if pawn is None or pawn.bDeleteMe or amount <= 0.0:
            continue
        behaviours._heal(pawn, amount, pc)


@hook("WillowGame.WillowAIPawn:Died", Type.POST)
def _on_death(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _rank:
        _rank.clear()                               # a kill starts it: looked at afresh at her next cryo hit


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _rank.clear()
    _owed.clear()
    _counted.clear()
    _queued[0] = -1.0


if _on_hit not in cryo.AFTER_DAMAGE:
    cryo.AFTER_DAMAGE.append(_on_hit)

HOOKS = (_on_death, _on_new_map)
