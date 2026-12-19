"""Fragment Rain, from the Cold Money tree (RESEARCH.md §6.99).

TPS's skill: whenever her Frost Diadem Shard deals damage it has a chance to release a volley of ice fragments that
rain on nearby enemies for cryo damage, and the first time the shard deals damage after a throw a volley always
comes. Its data: `Att_FragmentRain_ShardChance` 0.35, `Att_FragmentRain_NumberOfShards` 4, `Att_FragmentRain_FirstSpawn`
(the guaranteed first volley), and each fragment deals `FRAGMENT_DAMAGE` times her skill damage.

In BL2 the skill is dead: its graph and both projectiles (parent and child) converted, but nothing triggers the
parent's spawn (the activator the shard's ice field would have fired was lost in conversion), so no fragment ever
comes. Users saw nothing (the user, 2026-10-09: "I and some other users reported nothing").

So the volley is dealt from the damage hook, which sees every hit (cryo.AFTER_DAMAGE), the way Frigid Touch's healing
is. The shard's own hits are told apart from her guns and her other skills' cryo by their damage source: the shard
alone deals `WillowDmgSource_Skill_IgnoreIOs` (her guns are weapon sources; the mod's own skill cryo, Custom Loads'
nova and the Contract, is `WillowDmgSource_Skill`), so the volley's own fragments never set it off again. On each of
the shard's cryo hits on an enemy, while she has a point in Fragment Rain, the chance is rolled (the first hit of a
throw always wins, told by the gap since the shard last hit), and on a win up to `NumberOfShards` enemies near the one
struck take a fragment's cryo at the next tick (the scan and the hits kept out of the damage hook, as Custom Loads'
nova is).

The host's game does this for every player, as it deals every player's damage.
"""

from __future__ import annotations

import random
import time
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from .. import cryo
from ..core import actors, calls, later, maps
from . import skilldamage

SKILL = "Crocus_Baroness_ColdMoney.Skills.FragmentRain"
SHARD_SOURCE = "WillowDmgSource_Skill_IgnoreIOs"    # the shard's hits; her guns and her other skills' cryo are not this
CHANCE = "Crocus_Baroness_ColdMoney.Misc.Att_FragmentRain_ShardChance"
SHARDS = "Crocus_Baroness_ColdMoney.Misc.Att_FragmentRain_NumberOfShards"
CHANCE_DEFAULT = 0.35
SHARDS_DEFAULT = 4
FRAGMENT_DAMAGE = 5.5           # each fragment's cryo, times her skill damage (TPS; RESEARCH.md §6.99)
SLAG_HEADROOM = 3.0             # slag triples a hit in UVHM: counted so a fragment never kills (RESEARCH.md §6.100)
RADIUS = 700.0                  # units: how far from the enemy struck a fragment reaches
RETRIGGER = 0.1                 # seconds: the shard's hit and the status tick that lands with it are one roll
NEW_THROW_GAP = 1.0             # seconds without a shard hit means a fresh throw: its first hit always wins
CHECK_EVERY = 0.25             # seconds between two looks at whether she has the skill
PLAYER = "WillowPlayerPawn"
_FRIENDLY = "OPINION_Friendly"

_skill: list[UObject | None] = [None]
_chance: list[float | None] = [None]
_shards: list[int | None] = [None]
_has: dict[str, tuple[float, bool]] = {}    # controller -> (when looked, whether she has a point in it)
_last: dict[str, float] = {}                # controller -> when its shard last hit (rate limit and new-throw gap)


def _definition() -> UObject | None:
    if _skill[0] is None:
        try:
            _skill[0] = unrealsdk.find_object("SkillDefinition", SKILL)
        except ValueError:
            return None
    return _skill[0]


def _constant(path: str, default: float) -> float:
    try:
        return float(unrealsdk.find_object("AttributeDefinition", path).ValueResolverChain[0].ConstantValue)
    except (ValueError, AttributeError, IndexError, TypeError):
        return default


def chance() -> float:
    """The volley's chance on a shard hit, as her package has it (TPS's 0.35)."""
    if _chance[0] is None:
        _chance[0] = _constant(CHANCE, CHANCE_DEFAULT)
    return _chance[0]


def shards() -> int:
    """How many fragments a volley has, as her package has it (TPS's 4)."""
    if _shards[0] is None:
        _shards[0] = int(round(_constant(SHARDS, SHARDS_DEFAULT)))
    return _shards[0]


def _owned(pc: UObject, now: float) -> bool:
    """Whether she has a point in Fragment Rain (a class mod's included), the game's own state, looked at again when
    the last look is CHECK_EVERY old."""
    key = pc._path_name()
    known = _has.get(key)
    if known is not None and 0.0 <= now - known[0] < CHECK_EVERY:
        return known[1]
    skill = _definition()
    owned = skill is not None and int(pc.GetSkillGradeByDef(skill)) > 0
    _has[key] = (now, owned)
    return owned


def _non_lethal(pawn: UObject, pc: UObject) -> float:
    """The most a fragment may deal this enemy without killing it. A `TakeDamage` call of the mod's own that kills an
    enemy which then detonates - a grenade-dropping bandit in Bloodshot, an EXP loader - sends the game's nested
    radius damage into a loop that never returns, and the game stands still (RESEARCH.md §6.100; the user's crash on
    0.7.1, read out of the hung game). So her fragments are held below a kill, allowing for every way cryo raises a
    hit so the cap holds however the damage lands: a frozen target (`BONUS_CAP`), slag (`SLAG_HEADROOM`) and her
    cryo-damage skills (the InstigatedIceDamage attribute). Her guns and the shard land the kill, where the game's
    own death handling unwinds cleanly. Re-read from current health each hit, so a volley never kills by attrition.
    The cap itself is `skilldamage.non_lethal_cap`, shared with Custom Loads' nova and the Contract's cryo hits."""
    return skilldamage.non_lethal_cap(pawn, pc, SLAG_HEADROOM)


def _deal(pawn: UObject, amount: float, pc: UObject) -> None:
    """A fragment's cryo on one enemy (Custom Loads' `_deal`): her damage type, in her name, as a skill's but not the
    shard's source, so the volley never sets itself off. Held below a kill (`_non_lethal`): a Python-dealt kill on an
    enemy that explodes hangs the game."""
    pawn, amount = actors.hit_for(pawn, amount)          # a turret riding on a robot: the robot takes its share
    definition = cryo.ensure_objects()[cryo.IMPACT]
    if pawn is None or definition is None or amount <= 0.0 or pawn.bDeleteMe or pawn.GetHealth() <= 0:
        return
    amount = min(amount, _non_lethal(pawn, pc))
    if amount <= 0.0:
        return
    pipe = pawn.GetDamagePipeline(InDamageTypeDef=definition, InImpactDef=None, inCanHitFriendly=False, InHitObject=None)
    zero = unrealsdk.make_struct("Vector", X=0.0, Y=0.0, Z=0.0)
    try:
        # calls.script: the SDK's native mark off for this call, so whatever the hit sets off (a death
        # explosion, a body riding on another) calls TakeDamage again safely (RESEARCH 6.111; Nexus 1157613)
        calls.script(pawn.TakeDamage, Damage=float(amount), InstigatedBy=pc, HitLocation=pawn.Location, Momentum=zero,
                        DamageType=unrealsdk.find_class("WillowDmgSource_Skill"),
                        HitInfo=unrealsdk.make_struct("TraceHitInfo"), DamageCauser=None, Pipeline=pipe)
    finally:
        if pipe is not None:
            pawn.ReleaseDamagePipeline(pipe)


def _volley(ref: WeakPointer, x: float, y: float, z: float) -> None:
    """The next tick after a winning shard hit: up to `shards` enemies near the one struck take a fragment's cryo."""
    pc = ref()
    pawn = pc.Pawn if pc is not None else None
    if pawn is None or pawn.bDeleteMe:
        return
    near = [p for p in actors.live_ai_pawns_within(pawn, x, y, z, RADIUS)
            if str(getattr(p.GetOpinion(pawn), "name", "")) != _FRIENDLY]
    if not near:
        return
    near.sort(key=lambda p: (p.Location.X - x) ** 2 + (p.Location.Y - y) ** 2 + (p.Location.Z - z) ** 2)
    amount = FRAGMENT_DAMAGE * skilldamage.player_skill_damage(pc)
    if amount <= 0.0:
        return
    for enemy in near[:shards()]:
        _deal(enemy, amount, pc)


def _on_hit(hit: cryo.Hit) -> None:
    """A hit as the game has worked it out and cryo has changed it (cryo.AFTER_DAMAGE): her shard's cryo hits on an
    enemy roll the volley."""
    if not hit.cryo:
        return
    pc = hit.instigator
    if pc is None:
        return
    source = hit.pipeline.DamageSource
    if source is None or source.Name != SHARD_SOURCE:       # her guns and her other skills' cryo are not the shard
        return
    target = hit.target
    if target is None or target.Class.Name == PLAYER:
        return
    now = time.monotonic()
    if not _owned(pc, now):
        return
    key = pc._path_name()
    delta = now - _last.get(key, -NEW_THROW_GAP)
    if 0.0 <= delta < RETRIGGER:                            # the status tick that lands with the hit is one roll
        return
    _last[key] = now
    if not (delta >= NEW_THROW_GAP or random.random() < chance()):   # a fresh throw's first hit always wins
        return
    loc = target.Location
    later.do(_volley, WeakPointer(pc), float(loc.X), float(loc.Y), float(loc.Z))


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _has.clear()
    _last.clear()


if _on_hit not in cryo.AFTER_DAMAGE:
    cryo.AFTER_DAMAGE.append(_on_hit)

HOOKS = (_on_new_map,)
