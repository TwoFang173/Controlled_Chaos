"""Cold as Ice's redirect (M4; RESEARCH.md §6.15): the target TPS's native action skill class picked.

The converter turns her TPS action skill (`BaronessActionSkill`, TPS-only) into BL2's base `ActionSkill`: the TPS
class adds only native helpers, and every property her archetype sets is the base class's. BL2's base
already runs a second press while the skill is active: `WillowPlayerController.StartActionSkillActiveAbility()`
sends its aim-assist target as `ServerStartActionSkillActiveAbility(AutoAimTarget, ...)`, which reaches the skill,
which raises `OnActionSkillActiveAbilityActivated(..., SkillTargetIfAvailable)`.
Her own behaviour graph then stores that target as `NewActionSkillTarget` and sends `SetSpecificTarget` to her
shard, which re-throws itself at it.

What TPS's native did was pick the target. BL2 passes its aim-assist target, which a mouse player usually
doesn't have, so when there is none the enemy under the crosshair is supplied (the view ray against enemies'
collision cylinders, up to MAX_DISTANCE: her shard's own search range). Her graph checks friend or foe itself.

Her shard's own target search also needs a TPS behaviour's outputs (_search_outputs below).

How hard the shard hits is a setting per mode (`strength_options`, RESEARCH.md §6.39): a percentage of The
Pre-Sequel's own numbers, which are 80% of skill damage a hit and 10% a second over time.
"""

from __future__ import annotations

import math
from typing import Any

import unrealsdk
from mods_base import SliderOption, get_pc, hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import IGNORE_STRUCT, BoundFunction, UObject, WrappedStruct

from ..core import actors

ARCHETYPE = "Crocus_Baroness_ActionSkill.ActionSkill.ActionSkill_ColdAsIce"
MAX_DISTANCE = 6000.0
CROSSHAIR_MARGIN = 12.0             # units added to an enemy's collision radius: the crosshair's own width, roughly
RENDERED_WITHIN = 0.25              # seconds: an enemy whose mesh was drawn this recently is in sight

# BL2 declares its base ActionSkill abstract, so the engine refuses to create her archetype from it ("Can't create
# object ActionSkill_ColdAsIce: class ActionSkill is abstract", a fatal error while her package loads; 2026-10-01).
# Every concrete subclass is another character's (turret, Deathtrap, Gunzerking, Buzz Axe, Phaselock, Decepti0n),
# so the flag is cleared instead, once, before her package loads. The class object isn't reflected, so the flag
# is written in place: UClass::ClassFlags at 0xD0, measured in game as the one dword whose bit 0 separates abstract
# classes (ActionSkill 0x8800093, Actor, Info, Controller) from concrete ones (ScorpioActionSkill 0x8800092, ...).
CLASS_FLAGS_OFFSET = 0xD0
CLASS_ABSTRACT = 0x1
EXPECTED_FLAGS = 0x8800093          # ActionSkill's measured flags; anything else and nothing is written

_busy = [False]


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] action skill: {msg}")


def allow_base_class() -> bool:
    """Make BL2's ActionSkill instantiable for her archetype. True once it is (idempotent)."""
    import ctypes  # noqa: PLC0415 - only needed here

    flags = ctypes.c_uint32.from_address(unrealsdk.find_class("ActionSkill")._get_address() + CLASS_FLAGS_OFFSET)
    if flags.value == EXPECTED_FLAGS & ~CLASS_ABSTRACT:
        return True
    if flags.value != EXPECTED_FLAGS:
        _log(f"ActionSkill's class flags read {flags.value:#x}, not the measured {EXPECTED_FLAGS:#x}; left alone "
             "(Cold as Ice can't load)")
        return False
    flags.value = EXPECTED_FLAGS & ~CLASS_ABSTRACT
    _log("ActionSkill made instantiable for her Cold as Ice")
    return True


def running_skill(pc: UObject) -> UObject | None:
    """Her Cold as Ice actor if it is running for this controller: her pawn holds it while it runs (`MyActionSkill`,
    the same actor a walk over every object found, which every press of the key paid for, any character's, until
    0.4.5)."""
    pawn = pc.Pawn
    skill = getattr(pawn, "MyActionSkill", None) if pawn is not None else None
    if skill is None or not actors.is_live_actor(skill):
        return None
    archetype = skill.ObjectArchetype
    return skill if archetype is not None and archetype._path_name() == ARCHETYPE else None


def _values(result: Any) -> list[Any]:
    """pyunrealsdk returns (return value, *out params) for functions with out parameters."""
    return list(result) if isinstance(result, tuple) else [result]


def _enemy(obj: Any) -> UObject | None:
    return obj if obj is not None and obj.Class._inherits(unrealsdk.find_class("WillowAIPawn")) else None


def _on_her_side(pawn: UObject, other: UObject) -> bool:
    """A friend of hers: a town's people, or an enemy that serves her (signing.py). Her crosshair passes over it."""
    return str(getattr(other.GetOpinion(pawn), "name", "")) == "OPINION_Friendly"


def _pawns(pc: UObject) -> Any:
    pawn = pc.WorldInfo.PawnList
    while pawn is not None:
        yield pawn
        pawn = pawn.NextPawn


def _ray_hits(where: Any, d: tuple[float, float, float], other: UObject) -> float | None:
    """How far along the view ray (from `where`, unit direction `d`) it enters `other`'s collision cylinder
    (widened by CROSSHAIR_MARGIN), or None if it misses within MAX_DISTANCE."""
    cylinder = other.CylinderComponent
    radius = (cylinder.CollisionRadius if cylinder is not None else 40.0) + CROSSHAIR_MARGIN
    half = cylinder.CollisionHeight if cylinder is not None else 60.0
    loc = other.Location
    ox, oy = where.X - loc.X, where.Y - loc.Y
    a = d[0] * d[0] + d[1] * d[1]
    if a < 1e-6:                                    # looking straight up or down
        return None
    b = 2.0 * (ox * d[0] + oy * d[1])
    c = ox * ox + oy * oy - radius * radius
    disc = b * b - 4.0 * a * c
    if disc < 0.0:
        return None
    root = math.sqrt(disc)
    t_in, t_out = max((-b - root) / (2.0 * a), 0.0), (-b + root) / (2.0 * a)
    if t_out < t_in:
        return None
    low, high = loc.Z - half, loc.Z + half          # where along [t_in, t_out] the ray is also within its height
    z_in, z_out = where.Z + d[2] * t_in, where.Z + d[2] * t_out
    if max(z_in, z_out) < low or min(z_in, z_out) > high:
        return None
    t = t_in if low <= z_in <= high else ((low if z_in < low else high) - where.Z) / d[2]
    return t if t <= MAX_DISTANCE else None


def crosshair_pawn(pc: UObject) -> UObject | None:
    """The pawn under her crosshair, if any: the HUD's current target first (what its health bar shows), else the
    nearest enemy whose collision cylinder the view ray passes through, out to MAX_DISTANCE, that the renderer drew
    a moment ago (on screen and not hidden behind something). Done with geometry because BL2's traces don't work
    when called from Python (measured 2026-10-02: `Trace` never hits, `FastTrace` and `LineOfSightTo` always say
    blocked, even straight up into open sky, from any tick)."""
    pawn = pc.Pawn
    if pawn is None:
        return None
    hud = pc.myHUD
    target = _enemy(getattr(hud, "CurrentTargetable", None)) if hud is not None else None
    if target is not None and not _on_her_side(pawn, target):
        return target
    view = _values(pc.GetPlayerViewPoint(IGNORE_STRUCT, IGNORE_STRUCT))   # out params: placeholders
    where = next((v for v in view if hasattr(v, "X")), None)
    turn = next((v for v in view if hasattr(v, "Yaw")), None)
    if where is None or turn is None:
        return None
    pitch = int(turn.Pitch) / 65536.0 * 2.0 * math.pi
    yaw = int(turn.Yaw) / 65536.0 * 2.0 * math.pi
    d = (math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch))
    now = pc.WorldInfo.TimeSeconds
    best, best_t = None, MAX_DISTANCE
    for other in _pawns(pc):
        if other is pawn or _enemy(other) is None or other.bDeleteMe or other.GetHealth() <= 0:
            continue
        t = _ray_hits(where, d, other)
        if t is None or t >= best_t or _on_her_side(pawn, other):
            continue
        mesh = other.Mesh
        if mesh is not None and now - mesh.LastRenderTime < RENDERED_WITHIN:
            best, best_t = other, t
    return best


# The key's `StartActionSkillActiveAbility()` takes no parameters: it finds its aim-assist target itself and sends
# it on as `ServerStartActionSkillActiveAbility(AutoAimTarget, bNotifyClient)`, which reaches her skill as
# `TheTargetPawn` (measured 2026-10-01). So the target is supplied there, on the calling side: a co-op client's
# own crosshair picks it before the call goes to the host.
@hook("WillowGame.WillowPlayerController:ServerStartActionSkillActiveAbility")
def _supply_target(obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    if _busy[0] or args.AutoAimTarget is not None or running_skill(obj) is None:
        return None
    target = crosshair_pawn(obj)
    if target is None:
        return None
    _busy[0] = True
    try:
        func(AutoAimTarget=target, bNotifyClient=args.bNotifyClient)   # the target TPS's native would have found
    finally:
        _busy[0] = False
    return Block


# TPS's ProjectileBehavior_FindHomingTarget reports its search on two outputs (0: it found a target, 1: none); BL2's
# has no outputs (its ApplyBehaviorToContext never calls ActivateBehaviorOutputLink: compared 2026-10-02, the only such
# behaviour in her package). Her shard's graph runs on them: a failed 60° search widens to 120°, and with nothing there
# either `NoTargetAvailable` sends the shard back to her (`ReturnToPlayer`: Projectile_Hound_Return, which refunds the
# cooldown). Without them it searched once and, with nothing in its cone, flew on for its whole 10 s life while the
# skill stayed on (the user, 2026-10-02: "if there's nothing to target ... it just travels to infinity"). Measured with
# the outputs given: 60°, then 120°, back 0.43 s after the throw, the cooldown refunded.
HER_BEHAVIORS = "Crocus_"
_kernel: list[UObject | None] = [None]


@hook("WillowGame.ProjectileBehavior_FindHomingTarget:ApplyBehaviorToContext", Type.POST)
def _search_outputs(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if not obj._path_name().startswith(HER_BEHAVIORS):
        return
    projectile = args.ContextObject
    found = getattr(projectile, "HomingActor", None) is not None
    if _kernel[0] is None:
        _kernel[0] = unrealsdk.find_class("BehaviorKernel").ClassDefaultObject
    _kernel[0].ActivateBehaviorOutputLink(KernelInfo=args.KernelInfo, OutputLinkId=0 if found else 1)


# The shard's strength, per mode (the user, 2026-10-04: "her ability has a nerf from TPS. Can we have a setting that
# shows this nerf for each of the modes?", and of the ways to do it: one strength per mode).
# TPS sizes the shard below full skill damage, in one place: the behaviour of her action skill that throws it gives
# the projectile 0.8 x skill damage as its damage and 0.1 x (a second) as its damage over time, the same in every
# mode. Everything the shard does afterwards takes its damage from the shard itself: the ice field's three hits a
# second, the cryo status it lands, a re-throw at the next enemy.
# Each mode has a strength here, a percentage of TPS's pair (100 by default), written into that behaviour right before
# it runs. Her package's objects are made afresh after a map change, so a value written once would not last (§6.34),
# and the mode is whichever game is being played at the throw. The projectile is the host's (server side): in co-op
# the host's settings apply.
# The hit is also multiplied by the thrower's Elemental Effect Damage, the stat Badass Rank raises (the user,
# 2026-10-04: "Cold as Ice should multiply with Elemental Status Damage bar Stat"). BL2 applies that stat to a status
# effect's damage over time, the shard's included, and to no action skill's hit: measured with the stat at 1.5, the
# tick went from 3.1 to 4.7 and the hit stayed at 73.7. So the hit's share takes it here, and the damage over time
# is left to the game, which already does.
THROW = ARCHETYPE + ":BehaviorProviderDefinition_0.Behavior_SpawnProjectile_2"      # as the game writes its path
THROW_NAME = THROW.rpartition(".")[2]
HIT_ATTRIBUTE = "D_Attributes.Projectile.ProjectileDamage"
STATUS_ATTRIBUTE = "D_Attributes.Projectile.ProjectileStatusEffectDamage"
TPS_HIT, TPS_STATUS = 0.8, 0.1          # of skill damage: the two BaseValueScaleConstants in her TPS package
ELEMENTAL = "D_Attributes.DamageSourceModifiers.InstigatedStatusEffectDamageModifier"      # Elemental Effect Damage
MODES = ("Normal Mode", "True Vault Hunter Mode", "Ultimate Vault Hunter Mode")    # GetCurrentPlaythrough(): 0, 1, 2

SHORT = ("Normal", "TVHM", "UVHM")           # the modes as the options menu's labels have room for them
# The descriptions fit the options menu's three lines (0.4.2).
strength_options = tuple(
    SliderOption(
        f"Cold as Ice: {short} (%)", 100, 10, 1000, 10, True,
        description=(f"Cold as Ice's damage in {mode}. 100 is The Pre-Sequel's: each hit {TPS_HIT:.0%} of skill "
                     f"damage, its cryo status {TPS_STATUS:.0%} a second. 200 doubles both."))
    for mode, short in zip(MODES, SHORT))


def elemental_effect_damage(pc: UObject | None) -> float:
    """This player's Elemental Effect Damage as a multiplier (1 with no bonus): Badass Rank's stat, and whatever
    else raises it."""
    if pc is None:
        return 1.0
    try:
        value = float(unrealsdk.find_object("AttributeDefinition", ELEMENTAL).GetValue(pc)[0])
    except Exception:  # noqa: BLE001 - a stat that can't be read changes nothing
        return 1.0
    return value if value > 0.0 else 1.0


def shard_damage(pc: UObject | None, thrower: UObject | None = None) -> tuple[float, float]:
    """The shard's hit and its damage over time as shares of skill damage, in the mode this controller plays. The
    hit carries the thrower's Elemental Effect Damage (the game itself applies it to the damage over time)."""
    mode = min(max(int(pc.GetCurrentPlaythrough()), 0), len(MODES) - 1) if pc is not None else 0
    strength = float(strength_options[mode].value) / 100.0
    return TPS_HIT * strength * elemental_effect_damage(thrower or pc), TPS_STATUS * strength


def _thrower(args: WrappedStruct) -> UObject | None:
    """The player whose skill this is (in co-op an Aurelia other than the host's): the behaviour's instigator."""
    who = getattr(args, "MyInstigatorObject", None) or getattr(args, "ContextObject", None)
    controller = unrealsdk.find_class("Controller")
    for _ in range(3):                     # a controller, or a pawn or an actor a controller owns
        if who is None:
            return None
        if who.Class._inherits(controller):
            return who
        who = getattr(who, "Controller", None) or getattr(who, "Instigator", None)
    return None


@hook("WillowGame.Behavior_SpawnProjectile:ApplyBehaviorToContext", Type.PRE)
def _size_shard(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if obj.Name != THROW_NAME or obj._path_name() != THROW:
        return
    hit, status = shard_damage(get_pc(possibly_loading=True), _thrower(args))
    for entry in obj.ChildProjectileBaseValues:           # the elements are the behaviour's own memory
        attribute = entry.Attribute
        path = attribute._path_name() if attribute is not None else ""
        if path == HIT_ATTRIBUTE:
            entry.BaseValue.BaseValueScaleConstant = hit
        elif path == STATUS_ATTRIBUTE:
            entry.BaseValue.BaseValueScaleConstant = status


HOOKS = (_supply_target, _search_outputs, _size_shard)
OPTIONS = strength_options
