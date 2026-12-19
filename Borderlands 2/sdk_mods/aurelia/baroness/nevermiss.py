"""I Never Miss: a shot that hits is no miss (RESEARCH.md §6.89).

TPS's skill: "Shooting an enemy with a Sniper Rifle grants you a stack of I Never Miss. ... All stacks are lost
if/when you fire a Sniper Rifle and miss." Its graph does the second half on the game's own event for a missed
shot: the stacks are set to none.

The game raises that event for every bullet that lands on no one, when it lands: not for a pull of the trigger.
BL2 has sniper rifles that fire more than one bullet a shot: the Skullmasher's five pellets, the Lyuda's bullet
that splits in three, the Pimpernel's that throws off five more, the Pitchfork's row of five. Measured, 2026-10-07:
a Skullmasher at 2600 units with four of five pellets on the enemy, three shots, never had a stack: the fifth
pellet's miss took what the four had given. A Pimpernel's hit gave a stack and its stray bullets took it a second
later. ("Basically impossible to stack I Never Miss ... with snipers that have multiple projectiles", a player.)

So the graph's miss event runs a stub of ours in place of the behaviour that takes the stacks (`prepare`, at the
setup, before any skill starts), and Python judges each miss by the shot it belongs to:
- her sniper shots are written down as they are fired (the gun's `ConsumeAmmo`: once a shot, whatever it fires),
  each with the pellets it fires;
- a sniper hit of hers on an enemy is the newest shot's of the last second that has a pellet left to land (a burst's
  rounds are in the air together: the older ones after it);
- a miss belongs to the oldest shot that nothing has been heard of: that shot missed, and the stacks go. With no
  such shot it is a stray bullet of a shot that has hit (or one more of a shot that has missed already), and
  nothing happens.
A bullet can be in the air for seconds (shots into the open told of their misses 2.9 and 5.0 s later, when the
bullets gave out), so nothing here goes by how long ago a hit was. A miss told of within FRESH of its shot waits that long first: the shot's other bullets
may be about to land on the enemy.

What stays as in TPS: a shot that hits no one costs the stacks; each round of a burst is a shot of its own (a
burst that kills with its first round loses them to the next); Wait for It and Warning Shot count misses as the
game tells of them.

TPS itself judges by the pellet (measured in it, RESEARCH.md §6.91: a Skullmasher's shot with three of its six
pellets on the enemy took twelve stacks). So which it is here is a setting, "I Never Miss": Per Shot (the above,
and what the mod starts with) or Per Pellet (TPS's: every miss the game tells of takes the stacks, and nobody's
shots are written down).

The host's game does this for every player, as it runs every player's skills.
"""

from __future__ import annotations

import time
from typing import Any

import unrealsdk
from mods_base import SpinnerOption, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from .. import cryo
from ..core import actors, graphs, later, maps
from . import behaviours

# The user's names for the setting's two choices (2026-10-07: "Keep it, but add a setting"). The description fits
# the options menu's three lines.
PER_PELLET, PER_SHOT = "Per Pellet", "Per Shot"
miss_option = SpinnerOption(
    "I Never Miss", PER_SHOT, [PER_PELLET, PER_SHOT], wrap_enabled=True,
    description=("Per Pellet: one stray pellet takes every stack, as in The Pre-Sequel. Per Shot: only a shot that "
                 "hits no enemy does (Skullmasher, Lyuda, Pimpernel)."))
OPTIONS = (miss_option,)

SKILL = "Crocus_Baroness_Huntress.Skills.INeverMiss"
SEQUENCE = "NewSequence"
EVENT = "OnMissedWeaponShot"
STUB = "AureliaBehavior_MissedShot"         # ours, in her graph: where Python hears of a miss
STACKS = "Crocus_Baroness_Huntress.Misc.Att_INeverMiss_Stacks"
SNIPER = "WillowDmgSource_Sniper"
PELLETS = "D_Attributes.Weapon.WeaponProjectilesPerShot"
PLAYER = "WillowPlayerPawn"
SNIPER_RIFLE = 3        # EWeaponType.WT_SniperRifle
IN_THE_AIR = 12.0       # seconds after a shot in which a miss can still be that shot's (into the open: 2.9 to 5.0)
HIT_WITHIN = 1.0        # a hit is a shot's of this long ago at most
FRESH = 0.75            # a miss told of this soon after its shot waits that long for the shot's other bullets
ASK_EVERY = 30.0        # seconds between two looks at whether a player who isn't watched has the skill
FIRED, ROOM, HITS, MISSED = 0, 1, 2, 3      # a shot: when it was fired, its pellets, how many have hit, has it missed

_SOURCE = actors.Field("WillowDamagePipeline", "DamageSource")
_OWNER = actors.Field("Actor", "Owner")
_shots: dict[UObject, list[list[float]]] = {}   # a watched player's controller -> her sniper shots, oldest first
_asked: dict[UObject, float] = {}               # a controller without the skill -> when that was looked at
_waiting: list[tuple[WeakPointer, list[float]]] = []    # misses of shots too fresh to judge: (controller, the shot)
_queued = [-1.0]                                # when `_settle` was queued; -1: it isn't
_objects: dict[str, UObject | None] = {}
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] I Never Miss: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _kept(cls: str, path: str) -> UObject | None:
    if path not in _objects:
        _objects[path] = _find(cls, path)
    return _objects[path]


def prepare() -> str:
    """Her graph's miss event runs our stub in place of what it ran (once; idempotent). Before any skill starts:
    a graph is not edited under a skill that runs it (core/graphs.py)."""
    skill = _find("SkillDefinition", SKILL)
    bpd = skill.BehaviorProviderDefinition if skill is not None else None
    if bpd is None:
        return "her skill isn't loaded: left alone"
    if _find("Behavior_DebugMessage", f"{bpd._path_name()}.{STUB}") is not None:
        return "has it"
    seq = graphs.Sequence(bpd, SEQUENCE)
    event = seq.event(EVENT)
    was = seq.event_outputs(event) if event is not None else []
    if event is None or not was:
        said = f"no {EVENT} event with something to run: left alone"
        _log(said)
        return said
    stub = unrealsdk.construct_object("Behavior_DebugMessage", bpd, STUB)
    stub.ObjectFlags = int(stub.ObjectFlags) | 0x4000              # RF_RootSet
    place = seq.add(stub)
    seq.link_event(event, [(was[0][0], place)])
    seq.write()
    said = f"a missed shot is Python's to judge (the event ran behaviour {was[0][1]}, now {place})"
    _log(said)
    return said


def _watch(pc: UObject) -> list[list[float]]:
    """Her sniper shots are written down from now on (the hook on every gun's shot is on only while someone is
    watched)."""
    shots = _shots.get(pc)
    if shots is None:
        shots = _shots[pc] = []
        _on_shot.enable()
    return shots


def _has_skill(pc: UObject, now: float) -> bool:
    """Does her I Never Miss run for this player (paused or not)? The game's own answer; a no is kept ASK_EVERY."""
    if 0.0 <= now - _asked.get(pc, -ASK_EVERY - 1.0) < ASK_EVERY:
        return False
    skill = _kept("SkillDefinition", SKILL)
    if skill is not None and pc.GetSkillManager().GetActiveSkillForInstigatorByDefinition(pc, skill) is not None:
        return True
    _asked[pc] = now
    return False


def _on_hit(hit: cryo.Hit) -> None:
    """Every hit (cryo.AFTER_DAMAGE): a sniper hit of a watched player's on an enemy settles her newest shot."""
    if miss_option.value != PER_SHOT:
        return                                  # by the pellet: no shot is judged, so none is written down
    pc = hit.instigator
    if pc is None:
        return
    sniper = _objects.get(SNIPER)
    if sniper is None:
        sniper = _objects[SNIPER] = unrealsdk.find_class(SNIPER)
    if _SOURCE(hit.pipeline) != sniper:
        return
    target = hit.target
    if target is None or target.Class.Name == PLAYER:
        return
    now = time.monotonic()
    shots = _shots.get(pc)
    if shots is None:
        if not _has_skill(pc, now):
            return
        _watch(pc)                              # this shot wasn't written down: its strays find no shot to blame
        return
    for shot in reversed(shots):                # the newest first
        if now - shot[FIRED] > HIT_WITHIN:
            break
        if shot[HITS] < shot[ROOM]:
            shot[HITS] += 1                     # (a shot a stray had just called a miss is a hit again: `_settle`)
            break


def _pellets(gun: UObject) -> float:
    try:
        got = _kept("AttributeDefinition", PELLETS).GetValue(gun)
        return max(1.0, float(got[0] if isinstance(got, tuple) else got))
    except (AttributeError, TypeError, ValueError):
        return 1.0


@hook("WillowGame.WillowWeapon:ConsumeAmmo")
def _on_shot(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A gun takes the rounds of a shot from its magazine: once a shot, for every gun in the game. On only while a
    player is watched, so it is not one of the mod's listed hooks."""
    if not _shots:
        _on_shot.disable()
        return
    owner = _OWNER(obj)
    if owner is None or owner.Class.Name != PLAYER:     # (a class and its name are not looked up: no slow read)
        return
    shots = _shots.get(actors.CONTROLLER_OF(owner))
    if shots is None:
        return
    kind = obj.DefinitionData.WeaponTypeDefinition
    if kind is None or int(kind.WeaponType) != SNIPER_RIFLE:
        return
    now = time.monotonic()
    while shots and now - shots[0][FIRED] > IN_THE_AIR:
        del shots[0]
    shots.append([now, _pellets(obj), 0, 0])


def _player(args: WrappedStruct) -> UObject | None:
    """The player whose bullet missed: the game hands the stub her running skill."""
    for thing in (args.ContextObject, args.SelfObject, args.MyInstigatorObject):
        if thing is None:
            continue
        name = thing.Class.Name
        if name == "Skill":
            return thing.SkillInstigator
        if name == "WillowPlayerController":
            return thing
        if name == PLAYER:
            return thing.Controller
    return None


def _missed(_stub: UObject, args: WrappedStruct, _skill_name: str) -> None:
    pc = _player(args)
    if pc is None:
        if "nobody" not in _said:
            _said.add("nobody")
            _log(f"a miss names no player ({args.ContextObject}, {args.SelfObject}, {args.MyInstigatorObject})")
        return
    if miss_option.value != PER_SHOT:
        clear(pc)                               # by the pellet, as TPS's graph: every miss the game tells of
        return
    shots = _shots.get(pc)
    if shots is None:
        _watch(pc)                              # nothing of hers was written down: a miss as the game tells it
        clear(pc)
        return
    now = time.monotonic()
    shot = next((s for s in shots if not s[HITS] and not s[MISSED] and now - s[FIRED] <= IN_THE_AIR), None)
    if shot is None:
        return                                  # a stray bullet of a shot that has hit, or has missed already
    shot[MISSED] = 1
    if now - shot[FIRED] >= FRESH:
        clear(pc)
        return
    _waiting.append((WeakPointer(pc), shot))     # weak: a joined player who leaves within the frame is gone by then
    if not 0.0 <= now - _queued[0] < 1.0:       # not queued, or queued and dropped (a new map)
        _queued[0] = now
        later.first(_settle)


def _settle() -> None:
    """A frame on: the misses that waited for their shots' other bullets."""
    _queued[0] = -1.0
    now = time.monotonic()
    still = []
    for ref, shot in _waiting:
        if shot[HITS]:
            continue                            # the shot hit after all
        pc = ref()
        if pc is None:
            continue                            # the player left
        if now - shot[FIRED] < FRESH:
            still.append((ref, shot))
        elif not actors.deleted(pc):
            clear(pc)
    _waiting[:] = still
    if still:
        _queued[0] = now
        later.first(_settle)


def clear(pc: UObject) -> bool:
    """Her stacks set to none, as her graph does it for a miss."""
    attribute = _kept("AttributeDefinition", STACKS)
    return bool(attribute.SetAttributeBaseValue(pc, 0.0)) if attribute is not None else False


def stop() -> None:
    """Nobody is watched (a new map; the mod switched off): the hook on every gun's shot goes off."""
    _on_shot.disable()
    _shots.clear()
    _asked.clear()
    _waiting.clear()
    _queued[0] = -1.0


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    stop()


def _mode_changed(_option: SpinnerOption, mode: str) -> None:
    """The setting was switched (the new value comes before the option holds it). By the pellet nobody is watched:
    the hook on every gun's shot goes off at once. By the shot, a player is watched from her next sniper hit or miss."""
    if mode != PER_SHOT:
        stop()


miss_option.on_change_while_enabled = _mode_changed
behaviours.handle(STUB, "INeverMiss", _missed)
if _on_hit not in cryo.AFTER_DAMAGE:
    cryo.AFTER_DAMAGE.append(_on_hit)

# _on_shot is not listed: `_watch` turns it on
HOOKS = (_on_new_map,)
