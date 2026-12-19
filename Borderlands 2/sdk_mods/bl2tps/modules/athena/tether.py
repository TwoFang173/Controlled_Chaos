"""Hades Shackles' tether: what TPS's native `OzBehavior_Tether` and `OzWillowTether` did (run by core/natives.py).

A slam that hits an enemy spawns a shackle on it (`Projectile_ShackleTarget`, attached to the enemy) and links Athena to
it (here: once the graph's attach has run, `_attached`); for the shackle's 3 s she electrocutes the enemy down the tether, and the tether breaks when she loses sight of it
or is more than 5000 from it. The shackle's own graph then sets off its nova (at the end, or when the enemy dies) and
switches the tether off (`OzBehavior_Tether` with `ETA_Disable`); a broken tether raises `OnTetherComponentBroken` on
the shackle, which ends it without the nova. TPS's settings, from the shackle's `OzWillowTether` (a TPS-only class BL2
can't load; read 2026-10-18): damage per second the projectile damage of her level x 0.6, dealt every 0.2 s, as shock;
broken past 5000. The beam is BL2's shock barrel's chase arc, drawn between her and the shackle each tick (TPS's own
beam, `fx_co_stingray.Part_Tether_Stingray`, isn't carried; _beam_template).

Co-op: the tether runs on the host (the shock, the break), for every Athena. A joined game draws the arc itself
(`_arrived`): each shackle that reaches it, while it lasts, gets the arc from the Athena who threw it (its
instigator); a broken tether ends its shackle on the host, so the arc stops there too. Until 2026-10-19 only the
host's game drew it.
"""

from __future__ import annotations

import math
from typing import Any

import unrealsdk
from mods_base import get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from ...core import actors, behaviours, calls, kernel, maps, natives, timers

SHACKLE = "GD_Gladiator_Skills.Projectiles.Projectile_ShackleTarget"
GRAPH = "GD_Gladiator_Skills.CeraunicStorm.HadesShackles:"
DAMAGE = "GD_Balance_HealthAndDamage.HealthAndDamage.Init_ProjectileDamage"
DAMAGE_SCALE = 0.6                 # OzWillowTether.DamagePerSecond.BaseValueScaleConstant
FREQUENCY = 0.2                    # OzWillowTether.DamageFrequency
MAX_DISTANCE = 5000.0              # OzWillowTether.MaxDistanceFromTarget
SHOCK = "GD_Shock.DamageType.DmgType_Shock_Impact_NoDoT"
BEAM = "FX_IO_Barrels.Particles.Part_ShockBarrel_ChaseBeam"
BROKEN = "OnTetherComponentBroken"
# Where the arc leaves her: ahead of her, at her hands (TPS: her Tether_Attach socket), out of the first-person camera.
AHEAD, HANDS = 90.0, 10.0
_NM_CLIENT = 3
DRAWN_LONGEST = 8.0                # seconds: a joined game stops drawing a shackle's arc after this (it lives 3 s)

_tethers: dict[int, tuple[WeakPointer, WeakPointer]] = {}     # shackle address -> (her controller, the shackle)
_said: set[str] = set()
ticks = [0]
links = [0]
_began: dict[int, float] = {}
lasted: list[float] = []                # how long each tether held, last ones (the check reads them)


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Hades Shackles: {msg}")


def _once(key: str, msg: str) -> None:
    if key not in _said:
        _said.add(key)
        _log(msg)


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _is_shackle(actor: UObject | None) -> bool:
    definition = getattr(actor, "Definition", None) if actor is not None else None
    return definition is not None and definition._path_name() == SHACKLE


def _newest_shackle(pc: UObject | None) -> UObject | None:
    """The newest shackle (hers, given her controller) that has no tether yet (the graph links right after spawning
    it)."""
    pawn = getattr(pc, "Pawn", None) if pc is not None else None
    best = None
    for projectile in unrealsdk.find_all("WillowProjectile", exact=False):
        if projectile.Name.startswith("Default__") or not _is_shackle(projectile):
            continue
        if projectile._get_address() in _tethers or not actors.is_live_actor(projectile):
            continue
        if pawn is not None and projectile.Instigator is not None and projectile.Instigator != pawn:
            continue
        if best is None or float(projectile.CreationTime) > float(best.CreationTime):
            best = projectile
    return best


def _per_tick(pc: UObject) -> float:
    formula = _find("AttributeInitializationDefinition", DAMAGE)
    if formula is None:
        return 0.0
    data = unrealsdk.make_struct("AttributeInitializationData", BaseValueConstant=0.0, BaseValueAttribute=None,
                                 InitializationDefinition=formula, BaseValueScaleConstant=DAMAGE_SCALE)
    evaluator = unrealsdk.find_class("AttributeInitializationDefinition").ClassDefaultObject
    return float(evaluator.EvaluateInitializationData(data, pc)) * FREQUENCY


def _shock(target: UObject, pc: UObject, amount: float) -> None:
    """A tick of shock down the tether, as her skill (cryo.hit's route: a pipeline carrying the damage type)."""
    target, amount = actors.hit_for(target, amount)
    if target is None or amount <= 0.0:
        return
    pipe = target.GetDamagePipeline(InDamageTypeDef=_find("WillowDamageTypeDefinition", SHOCK), InImpactDef=None,
                                    inCanHitFriendly=False, InHitObject=None)
    zero = unrealsdk.make_struct("Vector")
    try:
        calls.script(target.TakeDamage, Damage=float(amount), InstigatedBy=pc, HitLocation=target.Location,
                     Momentum=zero, DamageType=unrealsdk.find_class("WillowDmgSource_Skill"),
                     HitInfo=unrealsdk.make_struct("TraceHitInfo"), DamageCauser=pc.Pawn, Pipeline=pipe)
    finally:
        if pipe is not None:
            target.ReleaseDamagePipeline(pipe)


_beam_system: list[UObject | None] = [None]
USER_SET = 1                       # a beam module's source/target method: the points given by code


def _beam_template() -> UObject | None:
    """BL2's shock barrel arc, copied once with its ends set by code: the barrel's own takes them from its emitter and
    a target of its own, and ignores points handed to it (nothing was drawn, 2026-10-18). The copy is the cryo module's
    safe one (shares nothing with BL2's but materials); without that module, no beam."""
    if _beam_system[0] is None:
        source = _find("ParticleSystem", BEAM)
        if source is None:
            return None
        try:
            from ..cryo import tracers  # noqa: PLC0415
        except ImportError:
            return None
        copy = tracers._copy_system(source, "BL2TPS_HadesShacklesTether")
        for emitter in copy.Emitters:
            for level in emitter.LODLevels:
                # the barrel's arc loops until its code stops it: each of ours plays once (looping, they piled up
                # and never went away, 2026-10-19)
                level.RequiredModule.EmitterLoops = 1
            for module in emitter.LODLevels[0].Modules:
                if module.Class.Name == "ParticleModuleBeamSource":
                    module.SourceMethod = USER_SET
                elif module.Class.Name == "ParticleModuleBeamTarget":
                    module.TargetMethod = USER_SET
        _beam_system[0] = copy
    return _beam_system[0]


def _beam(pc: UObject, start: tuple[float, float, float], end: tuple[float, float, float]) -> None:
    """One arc down the tether (each lasts a fraction of a second: one a tick keeps it lit)."""
    template = _beam_template()
    pool = pc.WorldInfo.MyEmitterPool if pc.WorldInfo is not None else None
    if template is None or pool is None:
        _once("no beam", "no beam to draw (BL2's shock barrel arc or the cryo module not loaded)")
        return
    at = unrealsdk.make_struct("Vector", X=start[0], Y=start[1], Z=start[2])
    to = unrealsdk.make_struct("Vector", X=end[0], Y=end[1], Z=end[2])
    component = pool.SpawnEmitter(template, at, unrealsdk.make_struct("Rotator"))
    if component is None:
        return
    for index in range(len(template.Emitters)):
        component.SetBeamSourcePoint(index, at, 0)
        component.SetBeamTargetPoint(index, to, 0)
        component.SetBeamEndPoint(index, to)


def _beam_start(me: tuple[float, float, float], there: tuple[float, float, float]) -> tuple[float, float, float]:
    dx, dy = there[0] - me[0], there[1] - me[1]
    flat = math.hypot(dx, dy) or 1.0
    return (me[0] + dx / flat * AHEAD, me[1] + dy / flat * AHEAD, me[2] + HANDS)


def _sees(pc: UObject, target: UObject) -> bool:
    """Her pawn's own line of sight to the enemy (the controller's answered no to an enemy in plain sight, 2026-10-18)."""
    try:
        return bool(pc.Pawn.LineOfSightTo(target))
    except Exception as ex:  # noqa: BLE001 - not callable here: the distance alone breaks it
        _once("los", f"line of sight can't be asked ({type(ex).__name__}: {ex}); only distance breaks the tether")
        return True


def _break(shackle: UObject) -> None:
    kernel.raise_event(shackle.GetBehaviorConsumerHandle(), shackle.Definition.BehaviorProviderDefinition, BROKEN)


def _tick(key: int, amount: float) -> None:
    pc_ref, shackle_ref = _tethers.get(key, (None, None))
    pc, shackle = (pc_ref() if pc_ref else None), (shackle_ref() if shackle_ref else None)
    if pc is None or shackle is None or not actors.is_live_actor(shackle):
        _ended(key)
        return
    pawn = getattr(pc, "Pawn", None)
    target = shackle.Base
    if pawn is None or target is None or not actors.is_live_actor(target):
        _ended(key)
        return
    # dying: a pawn that has lost its controller must not be called into (core/actors.live_ai_pawns), nor shocked
    if getattr(target, "Controller", True) is None or (hasattr(target, "GetHealth") and target.GetHealth() <= 0):
        _ended(key)
        return
    me, there = behaviours.where(pawn), behaviours.where(target)
    far, seen = math.dist(me, there), _sees(pc, target)
    if far > MAX_DISTANCE or not seen:
        _ended(key)
        _log(f"tether broken ({far:.0f} away, {'in' if seen else 'out of'} sight)")
        _break(shackle)
        return
    _beam(pc, _beam_start(me, there), behaviours.where(shackle))
    _shock(target, pc, amount)
    ticks[0] += 1
    timers.after(FREQUENCY, _tick, key, amount)


def link(pc: UObject) -> bool:
    """Her newest shackle tethered to her. True when one was."""
    shackle = _newest_shackle(pc)
    if shackle is None:
        _once("no shackle", "a tether with no shackle to link to")
        return False
    key = shackle._get_address()
    _tethers[key] = (WeakPointer(pc), WeakPointer(shackle))
    _began[key] = timers.now()
    links[0] += 1
    _tick(key, _per_tick(pc))
    return True


def _ended(key: int) -> None:
    _tethers.pop(key, None)
    began = _began.pop(key, None)
    if began is not None:
        lasted.append(round(timers.now() - began, 2))
        del lasted[:-8]


@hook("WillowGame.Behavior_AttachActor:ApplyBehaviorToContext", Type.POST)
def _attached(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """The tether starts once Hades Shackles' graph has put the shackle on the enemy. Its own `OzBehavior_Tether`s
    never run in BL2: each takes its context from instance data the graph adds after them, so the kernel passes them
    by (measured 2026-10-18: the graph runs spawn, attach, instance data, the death detector)."""
    if not obj._path_name().startswith(GRAPH):
        return
    timers.after(0.0, _link_newest)


def _link_newest() -> None:
    """The newest untethered shackle, tethered to the player who threw it (its instigator: the attach runs with the
    enemy for its context)."""
    shackle = _newest_shackle(None)
    pawn = shackle.Instigator if shackle is not None else None
    pc = getattr(pawn, "Controller", None) if pawn is not None else None
    if pc is not None:
        link(pc)


@natives.handles("OzBehavior_Tether")
def _tether(call: natives.Call) -> int | None:
    """Should the kernel ever run one (a context the graph did set): Disable stops that shackle's tether; the rest is
    _attached's."""
    if str(call.settings.get("Action", "")) == "ETA_Disable":
        for candidate in (call.context, call.self_object, call.instigator):
            if _is_shackle(candidate):
                _tethers.pop(candidate._get_address(), None)
    return natives.DEFAULT_OUTPUT


_drawn: set[int] = set()               # a joined game: shackles it draws the arc of


@hook("WillowGame.WillowProjectile:ReplicatedEvent", Type.POST)
def _arrived(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A joined game: a shackle has come from the host's game; its arc is drawn here while it lasts."""
    key = obj._get_address()
    if key in _drawn or not _is_shackle(obj) or obj.Instigator is None:
        return
    pc = get_pc()
    if pc is None or pc.WorldInfo is None or int(pc.WorldInfo.NetMode) != _NM_CLIENT:
        return
    _drawn.add(key)
    _draw(key, WeakPointer(obj), WeakPointer(obj.Instigator), timers.now())


def _draw(key: int, shackle_ref: WeakPointer, athena_ref: WeakPointer, began: float) -> None:
    shackle, athena, pc = shackle_ref(), athena_ref(), get_pc()
    if (shackle is None or athena is None or pc is None or not actors.is_live_actor(shackle)
            or not actors.is_live_actor(athena) or timers.now() - began > DRAWN_LONGEST):
        _drawn.discard(key)
        return
    me, there = behaviours.where(athena), behaviours.where(shackle)
    if math.dist(me, there) <= MAX_DISTANCE:
        _beam(pc, _beam_start(me, there), there)
    timers.after(FREQUENCY, _draw, key, shackle_ref, athena_ref, began)



@hook(maps.NEW_WORLD, Type.POST)
def _new_world(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """The old map's shackles are gone, and their ticks with them (core/timers drops what was due): an address kept
    here could come back as a new shackle's, which would then never be tethered or drawn."""
    _tethers.clear()
    _began.clear()
    _drawn.clear()


HOOKS = (_attached, _arrived, _new_world)


def status() -> dict[str, Any]:
    return {"active": len(_tethers), "ticks": ticks[0], "links": links[0], "lasted": list(lasted)}
