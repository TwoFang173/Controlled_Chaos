"""Butt slam (M9; RESEARCH.md §6.9, §6.40): TPS's crouch-in-the-air slam, rebuilt for BL2.

TPS does it in native code (`ShouldSlam`, `DoSlam`, `DoSlamEffects`) and in her player-events graph (sequence Slam);
BL2 has none of it. BL2 ignores crouch while a player is falling, so the input is free, and this module does the rest:
- **Start:** crouch while falling (the controller's `bDuck` goes up). With hold-to-crouch, letting go before landing
  cancels it, as in TPS. When a crouch starts one is the "Slam height" setting:
  - Always: when the ground is at least `ALWAYS_HEIGHT` below her feet (150 units; a BL2 standing jump peaks at 198),
    so any jump can slam and every slam that starts hits. Lower down, crouch is just crouch. Up to 0.4.8 this was
    Only When Available.
  - Only When Available: when the ground is at least TPS's 250 units below her feet (`TPS_MINIMUM`, the fall a slam
    needs there to count), so again every slam that starts hits. Lower down, crouch is just crouch: nothing pulls her
    down. A jump from level ground doesn't get there; a ledge or a drop does (the user, 2026-10-05, §6.54).
  - Standard TPS (a new install's, since 0.4.9): always. TPS checks no height when a slam starts, so a crouch low
    over the ground drops her for nothing.
  - Standard BL2: never. Crouch in the air is just crouch, as in BL2.
- **Fall:** straight down at a constant 2000 units/s (TPS's `SlamForce` on every player pawn). Sideways speed and air
  control stay.
- **Impact** (`WillowPlayerPawn.Landed`): under Standard TPS only if she fell more than TPS's 250 units since the slam
  started. Everything hostile within 500 units takes full damage and is pushed away, the camera shakes by height
  band, and a toggled crouch is let go (TPS does too). A held one stays the player's: she lands crouched for as long as
  the key is down (the user, 2026-10-05; until 0.4.9 the landing let go of that too, and she stood up under a held key).
- **Damage:** BL2's player skill damage at her level x TPS's distance curve, ((min(d, 1200) + 200) / 450) ^ 2.1: about
  1x at 250 units and 10.8x from 1200 units up, x1.2 for the explosive slam (TPS's plain slam), x her class mod's Slam
  Damage (High-Def's, TPS's `Att_Slam_DamageScalar`). TPS sized it by the Oz kit's level on its 1.1 balance scaler; on
  BL2's 1.13 skill curve it keeps pace with the other characters' skills.
- **Effects:** TPS's own. The ring of dust and stones every slam raises (`Part_PlayerSlam_500r`, as wide as the
  damage) and, for the cryo slam, its burst of snow (`PS_Slam_Ice_500r`) with TPS's ice explosion; both carried into
  Crocus_IceFX_SF by the build (tools/icefx.py). Its sounds too (`Play_Cork_FX_Slam`, `..._Ice`), which the build adds
  to her effects bank (tools/audiobuild.py; the slam's without the Oz kit's hiss that ends it in TPS: the event stops
  itself 650 ms in). The explosive slam keeps BL2's explosion on top. Where a build doesn't
  carry them, or her bank isn't loaded (another character slamming with no Aurelia in the game), BL2's stand in.
- **Options:** who slams (Aurelia only, everyone, no one), the damage type (explosive by default, cryo, or plain), and
  when a crouch slams. No shattering of frozen enemies (decided 2026-09-30): a frozen enemy just takes the hit, which
  for the explosive slam includes TPS's frozen explosive bonus (cryo/element.py).

The ground's distance: BL2's traces don't work when called from Python (measured 2026-10-02), so it is asked the way
the engine places an actor: `Actor.FindSpot` says whether a box holds any of the world, and a thin box from her feet
down the rule's height that holds none means the ground is further than that (`ground_within`). It sees what a player
stands on, the invisible floors included (blocking volumes). The first try, a weapon's own trace
(`Weapon.CalcWeaponFire`, script, so its trace does run), is what a bullet meets, and a bullet passes through those
floors: on them every crouch in the air slammed, however low (the user, 2026-10-04; four of Windshear Waste's 74 path
nodes stand on one). If the call fails, the height she has gained since she left the ground stands in. There is no
line-of-sight test at the impact for the same reason: an enemy must be within a slab of height around it
(SLAB_BELOW..SLAB_ABOVE), which keeps a slam from reaching other floors.

Co-op (2026-10-19): a joined player's crouch is read in their own game, which starts the slam there (the fall is
theirs to draw: their game moves their body first) and tells the host (`_start` / `_stop`, the SDK's networking
library). The host holds one slam a joined player (`_remote`), pulls that body down too (its movement is the one
that counts), and deals the impact when that body lands, so a joined player's slam hurts as the host's own does.
Every slam's dust, blast and sound are shown in the other players' games too (`_fx`). Up to 0.8.3 only the host
could slam.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import SpinnerOption, get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from .. import cryo
from ..core import actors, calls, maps, particles, shaders, tpsports

try:
    import networking       # the SDK's own library: messages between the players' games
except ImportError:  # pragma: no cover - an SDK without it: only the host slams, as up to 0.8.3
    networking = None
from . import roster, skilldamage

SLAM_SPEED = 2000.0                 # TPS SlamForceBaseValue, units/s straight down
TPS_MINIMUM = 250.0                 # GD_Globals.General.Globals.PlayerSlamRequiredDistance
ALWAYS_HEIGHT = 150.0               # "Always": a BL2 standing jump peaks at 198
PROBE_RADIUS = 8.0                  # half the width of the box that looks for the ground under her (a wall beside
                                    # her, or the ledge she just left, is not the ground)
RADIUS = 500.0                      # Behavior_CauseDamage RadiusFormula, no falloff
SLAB_BELOW, SLAB_ABOVE = 150.0, 250.0
CAP_DISTANCE = 1200.0               # D_Attributes.Slam.Slam_DamageCapDistance
BONUS_DISTANCE = 200.0              # D_Attributes.Slam.Slam_DamageBonusDistanceToAdd
EXPONENT = 2.1                      # D_Attributes.Slam.Slam_DamageExponent
EXPLOSIVE_SCALE = 1.2               # TPS's plain (explosive) slam
MOMENTUM = 50000.0                  # GD_Balance_HealthAndDamage.HealthAndDamage.Att_SlamMomentum
DAMAGE_SCALAR = "GD_Crocus_SlamScalar.Misc.Att_Slam_DamageScalar"     # her High-Def class mod's "Slam Damage"

# Height bands (TPS: <= 375, <= 700, above): momentum scale, camera shake, BL2's explosion and its sound, TPS's ice
# explosion.
_STARTUP_FX = "FX_WEP_Explosions.Particles.Default.Part_ExplosiveExplosion_"
_STARTUP_SOUND = "Ake_Exp_Elemental.Exp_Explosive.Ak_Play_Exp_Elemental_Explosive_"
_SHAKE = "Anim_CameraAnimations.Explosions.Canim_Explosion_"
BANDS = ((375.0, 1.0, "Minor", "Small", "SM", "Small"), (700.0, 1.5, "Medium", "Medium", "MED", "Medium"),
         (math.inf, 2.0, "Large", "Large_Light", "LG", "Large"))
# TPS's slam, carried by the build into cryo's effects package.
FX = "Crocus_IceFX.Particles."
RING = FX + "Part_PlayerSlam_500r"
ICE_BURST = FX + "PS_Slam_Ice_500r"
ICE_BLAST = FX + "Part_IceExplosion_"
# Builds before 0.4.2 carry neither: her own ice stood in (Backhand to Remember's spikes, Cold as Ice's shatter).
OLD_CRYO_FX = "Crocus_Baroness_FX.Particles.PS_Crocus_BackhandToRemember"
OLD_CRYO_SOUND = "Ake_Crocus_FX_Player_Baroness.Askill.Ak_Play_Dlc_Crocus_FX_Baroness_Askill_Crystal_Shatter"
# TPS's slam sounds, in her effects bank since 0.4.2: Wwise's event names; the AkEvents are made here.
SOUNDS = "GD_AureliaSlam.Sounds"
SLAM_SOUND, ICE_SOUND = "Play_Cork_FX_Slam", "Play_Cork_FX_Slam_Ice"
HER_BANK = "Transient.Crocus_Baroness_Streaming_SF_SFX"
HER_PACK = Path("DLC/Aurelia/Compat/Audio/Audio_Banks_aurelia.pck")   # the pack that holds it (the build's)
EXPLOSIVE_TYPE = "GD_Explosive.DamageType.DmgType_Explosive_Impact_ForceFlinch"
PLAIN_TYPE = "GD_Impact.DamageType.DmgType_Normal"

# The ring's materials (TPS's names; core/particles.py draws by them). Its shockwave dome and its two own-material
# emitters draw with BL2's; the dust is TPS's snow puff in dust's colour (an instance of that port, which carries the
# emitters' dynamic parameter); the ring wall has a small material of its own; the ground flash (a loader's footstep
# in TPS) is left off. The cryo burst's flakes are her Snowflakes'.
SHOCKWAVE = "FX_Shared_Explosions.Materials.Mati_Distortion_Ring_Add"       # BL2's own, on TPS's dome mesh
WALL = shaders.Shader(
    name="SlamWall", blend=shaders.ADDITIVE, mesh_color=True, usage=particles.MESH_USAGE, two_sided=True,
    code="""float v = Parameters.TexCoords[0].y;
float band = saturate(v * 4.0) * saturate((1.0 - v) * 1.5);
float facing = saturate(abs(normalize(Parameters.TangentCameraVector).z));
return float4(min(MeshColor.rgb * MeshColor.a * band * (0.35 + 0.65 * (1.0 - facing)), 4.0), 1.0);
""",
)
tpsports.INSTANCES.setdefault("Mat_Steam_Trans", ("Mat_IceP_Snow", None, (1.9, 1.75, 1.6, 1.0), None))
tpsports.INSTANCES.setdefault("M_FX_SnowFlakes", ("M_FX_Crocus_Snowflakes", None, None, None))
particles.LOOKS.update({
    "Mat_Steam_Trans": particles.tran(0, textures={"Tex0": particles.SNOW_DUST}, fade=64.0, tint=(0.8, 0.75, 0.7)),
    "Mat_Goliath_LevelUp_Ring": particles.Look(WALL),
    "Mat_Footstep_Loader": None,
    "M_FX_SnowFlakes": particles.add(1, 2.0, tint=(0.8, 0.93, 1.0)),
})
OWN = particles.OWN
particles.EMITTERS.update({
    RING: (OWN, "Mat_Footstep_Loader", OWN, "Mat_Steam_Trans", "Mat_Steam_Trans", "Mat_Goliath_LevelUp_Ring", OWN),
    ICE_BURST: ("M_FX_SnowFlakes", "M_FX_SnowFlakes", "M_FX_SnowFlakes", OWN, "Mat_IceSpecs", "Mat_IceSpecs"),
})

WHO_AURELIA, WHO_EVERYONE, WHO_NOBODY = "Aurelia only", "Everyone", "No one"
KIND_EXPLOSIVE, KIND_CRYO, KIND_PLAIN = "Explosive", "Cryo", "Plain"
RULE_ALWAYS, RULE_AVAILABLE, RULE_BL2, RULE_TPS = "Always", "Only When Available", "Standard BL2", "Standard TPS"
# How far under her feet the ground must be for a crouch to start a slam, under the two rules that look first.
HEIGHTS = {RULE_ALWAYS: ALWAYS_HEIGHT, RULE_AVAILABLE: TPS_MINIMUM}
# 0.4.1 and older: "TPS rule (250)" is Standard TPS; the lower rule let a slam from the top of a jump hit, which is
# what Always does. (From 0.4.2 to 0.4.8 that rule was named Only When Available, and a settings file of theirs can't
# be told from today's: its "Only When Available" is today's, 250 units.)
OLD_RULES = {"TPS rule (250)": RULE_TPS, "Lower (150, a jump)": RULE_ALWAYS}


class _Rule(SpinnerOption):
    """A spinner whose saved value may be an older release's name for one of its choices."""

    def _from_json(self, value: Any) -> None:
        super()._from_json(OLD_RULES.get(str(value), value))


# The descriptions fit the options menu's three lines (0.4.2).
who_option = SpinnerOption(
    "Slams for", WHO_AURELIA, [WHO_AURELIA, WHO_EVERYONE, WHO_NOBODY], wrap_enabled=True,
    description="Who can slam: crouch in mid-air to drop and hit the ground around you, as in The Pre-Sequel.")
kind_option = SpinnerOption(
    "Slam damage type", KIND_EXPLOSIVE, [KIND_EXPLOSIVE, KIND_CRYO, KIND_PLAIN], wrap_enabled=True,
    description=("Explosive: The Pre-Sequel's plain slam; a frozen enemy takes its frozen bonus. Cryo: can freeze. "
                 "Plain: no element."))
height_option = _Rule(
    "Slam height", RULE_TPS, [RULE_ALWAYS, RULE_AVAILABLE, RULE_BL2, RULE_TPS], wrap_enabled=True,
    description=("Always: any jump can slam. Only When Available: only from 250 units up, off a ledge. Standard TPS: "
                 "always drops you, hits after 250. Standard BL2: no slam."))

_RF_ROOTSET = 0x4000
_state: dict[str, Any] = {"pawn": None, "start_z": 0.0, "start_t": 0.0, "duck": 0, "minimum": TPS_MINIMUM,
                          "ground_z": None}
_cache: dict[str, UObject | None] = {}
_said: set[str] = set()
# On the host: joined players' slams, by their body's address: their body, controller, height at the start and the fall
# that counts (each joined game decides when its player's slam starts and says so).
_remote: dict[int, dict[str, Any]] = {}
REMOTE_LONGEST = 10.0               # seconds: a joined player's slam that never lands (a lost message) is let go
_NM_CLIENT = 3


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] slam: {msg}")


def _once(key: str, msg: str) -> None:
    if key not in _said:
        _said.add(key)
        _log(msg)


def _get(cls: str, path: str) -> UObject | None:
    """A BL2 or her object by path, cached (a miss isn't: her FX can load later)."""
    obj = _cache.get(path)
    if obj is None:
        try:
            obj = unrealsdk.find_object(cls, path)
        except ValueError:
            return None
        _cache[path] = obj
    return obj


def can_slam(pc: UObject) -> bool:
    who = who_option.value
    if who == WHO_NOBODY or height_option.value == RULE_BL2:
        return False
    return who == WHO_EVERYONE or roster.is_ours(getattr(pc, "PlayerClass", None))


def slamming() -> bool:
    ref = _state["pawn"]
    return ref is not None and ref() is not None


def _cancel() -> None:
    _state["pawn"] = None


def _falling(pawn: UObject) -> bool:
    return str(getattr(pawn.Physics, "name", pawn.Physics)) in ("PHYS_Falling", "2")


def _half_height(pawn: UObject) -> float:
    return float(pawn.CylinderComponent.CollisionHeight) if pawn.CylinderComponent else 0.0


def ground_within(pawn: UObject, depth: float) -> bool:
    """Whether the world has anything within `depth` under her feet (see the module notes): a thin box from her feet
    down `depth`, which FindSpot leaves where it is only if it holds nothing."""
    loc = pawn.Location
    middle = float(loc.Z) - _half_height(pawn) - depth / 2.0
    box = unrealsdk.make_struct("Vector", X=PROBE_RADIUS, Y=PROBE_RADIUS, Z=depth / 2.0)
    fits, spot = pawn.FindSpot(box, unrealsdk.make_struct("Vector", X=loc.X, Y=loc.Y, Z=middle))
    moved = abs(float(spot.X) - float(loc.X)) + abs(float(spot.Y) - float(loc.Y)) + abs(float(spot.Z) - middle)
    return not fits or moved > 0.5


def available(pawn: UObject, height: float) -> bool:
    """Always, Only When Available: the ground is at least `height` below her feet."""
    try:
        return not ground_within(pawn, height)
    except Exception as ex:  # noqa: BLE001 - the stand-in below serves
        _once(f"ground:{type(ex).__name__}", f"the ground's distance isn't measured ({type(ex).__name__}: {ex})")
    ground = _state["ground_z"]                 # the height gained since she left the ground
    return ground is not None and float(pawn.Location.Z) - ground >= height


def start(pc: UObject, pawn: UObject) -> bool:
    """A crouch in mid-air: a slam starts, if the settings have one start here."""
    if pawn.DrivenVehicle is not None or not can_slam(pc):
        return False
    rule = height_option.value
    if rule == RULE_TPS:
        minimum = TPS_MINIMUM               # TPS: it always starts, and counts if she then falls this far
    elif available(pawn, HEIGHTS.get(rule, TPS_MINIMUM)):
        minimum = 0.0                       # it only starts where it will hit
    else:
        return False                        # too low: crouch is just crouch, and nothing pulls her down
    _state.update(pawn=WeakPointer(pawn), start_z=float(pawn.Location.Z), start_t=float(pc.WorldInfo.TimeSeconds),
                  minimum=minimum)
    return True


_DUCK = actors.Field("PlayerController", "bDuck")


@hook("WillowGame.WillowPlayerController:PlayerTick", Type.POST)
def _tick(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    duck = int(_DUCK(obj))
    was = _state["duck"]
    _state["duck"] = duck
    if _remote:
        _pull_remote(obj)
    if not (duck and not was) and not slamming():
        return                              # all but a few frames: one read (it was a dozen, 0.3 ms a frame, §6.44)
    pawn = obj.Pawn
    if pawn is None or pawn.Class.Name != "WillowPlayerPawn":
        return
    joined = int(obj.Role) < 3              # a joined game's own player (a client runs only its own controller)
    falling = _falling(pawn)
    if slamming():
        if _state["pawn"]() != pawn or not falling or pawn.DrivenVehicle is not None:
            _cancel()
        elif not duck and not bool(obj.bCrouchToggle):
            _cancel()                       # hold-to-crouch let go mid-air: a normal fall again (TPS)
            if joined:
                _tell_stop()
        else:
            velocity = pawn.Velocity
            velocity.Z = -SLAM_SPEED
            pawn.Velocity = velocity
        return
    if duck and not was and falling and start(obj, pawn) and joined:
        _tell_start(_state["start_z"], _state["minimum"])


@hook("WillowGame.WillowPlayerPawn:Landed", Type.POST)
def _landed(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _state["ground_z"] = float(obj.Location.Z)      # where she last stood (for `available`'s stand-in)
    if _remote and _landed_remote(obj):
        return
    ref = _state["pawn"]
    if ref is None or ref() != obj:
        return
    _cancel()
    pc = obj.Controller
    fallen = _state["start_z"] - float(obj.Location.Z)
    if pc is not None and obj.Class.Name == "WillowPlayerPawn" and bool(pc.bCrouchToggle):
        pc.bDuck = 0                        # TPS lets go of crouch after a slam, so a toggled crouch doesn't stick;
                                            # a held one is let go by the key (WillowPlayerInput.DuckReleased)
    if pc is None or fallen <= _state["minimum"] or int(obj.Role) < 3:
        return                              # a joined game: the host deals its player's impact (_landed_remote)
    try:
        impact(obj, pc, fallen)
    except Exception as ex:  # noqa: BLE001 - a slam must never take the game down
        _once(f"impact:{type(ex).__name__}", f"impact failed: {type(ex).__name__}: {ex}")


def damage_scale(pc: UObject) -> float:
    """Her class mod's Slam Damage (TPS's attribute, 1 without one)."""
    attribute = _get("AttributeDefinition", DAMAGE_SCALAR)
    if attribute is None:
        return 1.0
    try:
        value = float(attribute.GetValue(pc)[0])
    except Exception:  # noqa: BLE001 - an attribute that can't be read changes nothing
        return 1.0
    return value if value > 0.0 else 1.0


def damage_for(pc: UObject, fallen: float, kind: str) -> float:
    curve = ((min(fallen, CAP_DISTANCE) + BONUS_DISTANCE) / (TPS_MINIMUM + BONUS_DISTANCE)) ** EXPONENT
    base = skilldamage.player_skill_damage(pc) * curve * damage_scale(pc)
    return base * EXPLOSIVE_SCALE if kind == KIND_EXPLOSIVE else base


def _damage_type(kind: str) -> UObject | None:
    if kind == KIND_CRYO:
        return cryo.ensure_objects().get(cryo.IMPACT)
    return _get("WillowDamageTypeDefinition", EXPLOSIVE_TYPE if kind == KIND_EXPLOSIVE else PLAIN_TYPE)


def _hostile(pawn: UObject, other: UObject) -> bool:
    return str(getattr(other.GetOpinion(pawn), "name", "")) == "OPINION_Enemy"


def victims(pawn: UObject, where: tuple[float, float, float]) -> list[UObject]:
    x, y, z = where
    out = []
    for other in actors.live_ai_pawns(pawn):
        loc = other.Location
        cylinder = other.CylinderComponent
        reach = RADIUS + (float(cylinder.CollisionRadius) if cylinder is not None else 0.0)
        if (loc.X - x) ** 2 + (loc.Y - y) ** 2 > reach * reach or not z - SLAB_BELOW <= loc.Z <= z + SLAB_ABOVE:
            continue                        # nearby first (properties only), then the calls into the game
        if other.GetHealth() > 0 and _hostile(pawn, other):
            out.append(other)
    return out


def impact(pawn: UObject, pc: UObject, fallen: float) -> int:
    """The slam lands: damage, push, effects. Returns how many enemies it hit."""
    kind = kind_option.value
    band = next(b for b in BANDS if min(fallen, CAP_DISTANCE) <= b[0])
    push = band[1]
    feet = pawn.Location.Z - _half_height(pawn)
    where = (float(pawn.Location.X), float(pawn.Location.Y), float(feet))
    amount = damage_for(pc, fallen, kind)
    dtype = _damage_type(kind)
    hit = 0
    for other in victims(pawn, where):
        dx, dy = other.Location.X - where[0], other.Location.Y - where[1]
        flat = math.hypot(dx, dy) or 1.0
        momentum = unrealsdk.make_struct("Vector", X=dx / flat * MOMENTUM * push * 0.7, Y=dy / flat * MOMENTUM * push * 0.7,
                                         Z=MOMENTUM * push * 0.7)
        _hurt(other, pc, amount, dtype, momentum)
        hit += 1
    _effects(pawn, pc, where, kind, band)
    if networking is not None and int(pc.WorldInfo.NetMode) != 0:
        pri = pawn.PlayerReplicationInfo
        _tell_fx(list(where), kind, BANDS.index(band), int(pawn.Rotation.Yaw), int(pri.PlayerID) if pri else -1)
    _once("first", f"first slam: fell {fallen:.0f}, {kind.lower()} {amount:.0f} damage, {hit} hit")
    return hit


def _hurt(other: UObject, pc: UObject, amount: float, dtype: UObject | None, momentum: WrappedStruct) -> None:
    """Damage through a pipeline carrying the damage type (cryo.hit's route), as her skill: skill damage bonuses apply."""
    other, amount = actors.hit_for(other, amount)    # a turret riding on a robot: the robot takes its share
    if other is None:
        return
    pipe = other.GetDamagePipeline(InDamageTypeDef=dtype, InImpactDef=None, inCanHitFriendly=False, InHitObject=None)
    try:
        # Through calls.script: a slam that kills an enemy which explodes on death sets off the game's radius damage,
        # which calls TakeDamage again from script; called plainly from Python, that nested call is lost or never
        # returns (RESEARCH.md 6.100). With the SDK's mark off for the call, the slam may kill like any blow.
        calls.script(other.TakeDamage, Damage=float(amount), InstigatedBy=pc, HitLocation=other.Location,
                     Momentum=momentum, DamageType=unrealsdk.find_class("WillowDmgSource_Skill"),
                     HitInfo=unrealsdk.make_struct("TraceHitInfo"), DamageCauser=pc.Pawn, Pipeline=pipe)
    finally:
        if pipe is not None:
            other.ReleaseDamagePipeline(pipe)


# ---------------------------------------------------------------- effects
def _package(path: str) -> UObject:
    try:
        pkg = unrealsdk.find_object("Package", path)
    except ValueError:
        outer, _, name = path.rpartition(".")
        pkg = unrealsdk.construct_object("Package", _package(outer) if outer else None, name)
    pkg.ObjectFlags = int(pkg.ObjectFlags) | _RF_ROOTSET
    return pkg


def sound(name: str) -> UObject | None:
    """TPS's slam sound as an AkEvent bound to her effects bank (made once, from one of her own events), or None
    while her bank isn't loaded."""
    bank = _get("AkBank", HER_BANK)
    template = _get("AkEvent", OLD_CRYO_SOUND)
    if bank is None or template is None:
        return None
    path = f"{SOUNDS}.Ak_{name}"
    event = _get("AkEvent", path)
    if event is None:
        event = unrealsdk.construct_object("AkEvent", _package(SOUNDS), f"Ak_{name}", _RF_ROOTSET, template)
        short = 2166136261
        for byte in name.lower().encode("ascii"):               # Wwise's id of an event: FNV-1 of its name
            short = ((short * 16777619) & 0xFFFFFFFF) ^ byte
        event.ShortId = short if short < 0x80000000 else short - 0x100000000
        _cache[path] = event
    if event.RequiredBank != bank:
        event.RequiredBank = bank
    return event


_has: dict[tuple[str, ...], bool] = {}


def built_with(names: tuple[str, ...]) -> bool:
    """Whether her built effects bank holds these TPS events (read once a session off the pack the game opened at
    its start: a build that adds events writes the new pack for the next start)."""
    if names not in _has:
        try:
            here = Path(__file__).resolve().parents[1]          # the converter: shipped (aurelia/convert) or tools/
            folder = next(c for c in (here / "convert", here.parents[1] / "tools") if (c / "audiobuild.py").is_file())
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))
            import audiobuild  # noqa: PLC0415

            pack = Path.cwd().parents[1] / HER_PACK
            _has[names] = pack.is_file() and audiobuild.bank_has(pack, names)
        except Exception as ex:  # noqa: BLE001 - a pack that can't be read: keep what plays now
            _once("bank", f"her effects bank not read ({type(ex).__name__}: {ex})")
            _has[names] = False
    return _has[names]


def ice_explosion_sounds(names: tuple[str, ...]) -> list[UObject] | None:
    """TPS's cryo explosion sounds, for cryo's explosions (cryo/explosions.sound): her bank's AkEvents for them, once
    the bank she was built with holds them and is loaded; else None (they keep shock's)."""
    if not built_with(names):
        return None
    events = [sound(name) for name in names]
    return None if any(event is None for event in events) else events


cryo.explosions.SOUNDS_FROM[0] = ice_explosion_sounds


def _play(pawn: UObject, event: UObject | None) -> bool:
    """Whether the sound engine took the event (an event of a bank that isn't loaded gets playing id 0)."""
    if event is None:
        return False
    return int(pawn.PostAkEvent(event, False, False).AkPlayingId) != 0


def _shockwave(system: UObject) -> None:
    """The ring's shockwave dome draws with BL2's own distortion ring (TPS's dome mesh, carried, has no material)."""
    material = _get("MaterialInstanceConstant", SHOCKWAVE)
    emitters = list(system.Emitters)
    if material is None or not emitters or emitters[0] is None:
        return
    for lod in emitters[0].LODLevels:
        if lod is not None and lod.RequiredModule.Material != material:
            lod.RequiredModule.Material = material
            if lod.TypeDataModule is not None:
                lod.TypeDataModule.bOverrideMaterial = True


def _effects(pawn: UObject, pc: UObject, where: tuple[float, float, float], kind: str, band: tuple) -> None:
    _show(pawn, pc.WorldInfo, where, int(pawn.Rotation.Yaw), kind, band)
    anim = _get("CameraAnim", _SHAKE + band[2])
    if anim is not None:
        pc.ClientPlayCameraAnim(AnimToPlay=anim, Scale=1.0, Rate=1.0, BlendInTime=0.05, BlendOutTime=0.2,
                                bLoop=False, bRandomStartTime=False)


def _show(pawn: UObject | None, world: UObject, where: tuple[float, float, float], yaw: int, kind: str,
          band: tuple) -> None:
    """The slam's dust, blast and sound in this game (its sound from the slammer's body, where this game has it)."""
    _limit, _push, _shake, blast, loud, ice = band
    pool = world.MyEmitterPool
    at = unrealsdk.make_struct("Vector", X=where[0], Y=where[1], Z=where[2] + 8.0)
    flat = unrealsdk.make_struct("Rotator", Pitch=0, Yaw=yaw, Roll=0)
    ring = _get("ParticleSystem", RING)
    if ring is not None:
        _shockwave(ring)
    if kind == KIND_CRYO:
        systems = [ring, _get("ParticleSystem", ICE_BURST), _get("ParticleSystem", ICE_BLAST + ice)]
        if systems[1] is None:
            systems.append(_get("ParticleSystem", OLD_CRYO_FX))         # a build from before 0.4.2
    elif kind == KIND_EXPLOSIVE:
        systems = [ring, _get("ParticleSystem", _STARTUP_FX + blast)]
    else:
        systems = [ring] if ring is not None else [_get("ParticleSystem", _STARTUP_FX + "Small")]
    for template in systems:
        if template is not None and pool is not None:
            pool.SpawnEmitter(template, at, flat)
    if pawn is None:
        return
    # TPS's slam sound (the cryo slam's on top of it), and under the explosive slam BL2's explosion as before. Where
    # TPS's can't play, BL2's explosion stands in, one size up.
    tps = _play(pawn, sound(SLAM_SOUND))
    if kind == KIND_CRYO:
        if not _play(pawn, sound(ICE_SOUND)):
            _play(pawn, _get("AkEvent", OLD_CRYO_SOUND))
    if kind == KIND_EXPLOSIVE or not tps:
        _play(pawn, _get("AkEvent", _STARTUP_SOUND + (loud if tps else "LG" if loud != "SM" else "MED")))


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _cancel()
    _remote.clear()
    _cache.clear()
    _state["ground_z"] = None


# ---------------------------------------------------------------- co-op
def _hosting() -> bool:
    pc = get_pc()
    return pc is not None and pc.WorldInfo is not None and int(pc.WorldInfo.NetMode) != _NM_CLIENT


def _pull_remote(pc: UObject) -> None:
    """On the host, once a frame (its own player's tick): each joined player's slam pulls their body down."""
    if pc.WorldInfo is None or not pc.IsLocalPlayerController():
        return
    now = float(pc.WorldInfo.TimeSeconds)
    for key, slam in list(_remote.items()):
        pawn = slam["pawn"]()
        if pawn is None or pawn.bDeleteMe or pawn.DrivenVehicle is not None or now - slam["t"] > REMOTE_LONGEST:
            del _remote[key]
            continue
        if not _falling(pawn):
            if now - slam["t"] > 1.0:       # landed without the engine saying so here: over
                del _remote[key]
            continue
        velocity = pawn.Velocity
        velocity.Z = -SLAM_SPEED
        pawn.Velocity = velocity


def _landed_remote(pawn: UObject) -> bool:
    """On the host: a joined player's slamming body landed. True when it was one (the impact dealt here)."""
    slam = _remote.pop(pawn._get_address(), None)
    if slam is None:
        return False
    pc = slam["pc"]()
    fallen = slam["start_z"] - float(pawn.Location.Z)
    if pc is not None and fallen > slam["minimum"]:
        try:
            impact(pawn, pc, fallen)
        except Exception as ex:  # noqa: BLE001 - a slam must never take the game down
            _once(f"impact:{type(ex).__name__}", f"a joined player's impact failed: {type(ex).__name__}: {ex}")
    return True


def _on_start(start_z: Any, minimum: Any) -> None:
    """On the host: a joined player's game says its player started a slam (at that height; the fall that counts)."""
    pri = _start.sender
    pc = pri.Owner if pri is not None else None
    if not _hosting() or pc is None or pc == get_pc() or not actors.is_live_actor(pc):
        return
    pawn = pc.Pawn
    if pawn is None or pawn.Class.Name != "WillowPlayerPawn" or pawn.DrivenVehicle is not None or not can_slam(pc):
        return
    try:
        start_z, minimum = float(start_z), max(0.0, min(float(minimum), TPS_MINIMUM))
    except (TypeError, ValueError):
        return
    _remote[pawn._get_address()] = {"pawn": WeakPointer(pawn), "pc": WeakPointer(pc), "start_z": start_z,
                                    "minimum": minimum, "t": float(pc.WorldInfo.TimeSeconds)}
    _once("remote", f"a joined player's slam (from {start_z:.0f}): dealt here when they land")


def _on_stop() -> None:
    """On the host: a joined player let go of crouch mid-air (hold-to-crouch): their slam is off."""
    pri = _stop.sender
    pc = pri.Owner if pri is not None else None
    pawn = pc.Pawn if pc is not None else None
    if pawn is not None:
        _remote.pop(pawn._get_address(), None)


def _on_fx(where: Any, kind: Any, band: Any, yaw: Any, player: Any) -> None:
    """In a joined game: a slam landed in the host's game; its effects here."""
    pc = get_pc()
    if pc is None or pc.WorldInfo is None or int(pc.WorldInfo.NetMode) != _NM_CLIENT:
        return
    try:
        at = (float(where[0]), float(where[1]), float(where[2]))
        chosen = BANDS[int(band)]
        player = int(player)
    except (TypeError, ValueError, IndexError):
        return
    if kind not in (KIND_EXPLOSIVE, KIND_CRYO, KIND_PLAIN):
        return
    slammer, pawn = None, pc.WorldInfo.PawnList
    while pawn is not None:
        pri = pawn.PlayerReplicationInfo
        if pri is not None and int(pri.PlayerID) == player and not pawn.bDeleteMe:
            slammer = pawn
            break
        pawn = pawn.NextPawn
    try:
        _show(slammer, pc.WorldInfo, at, int(yaw), kind, chosen)
    except Exception as ex:  # noqa: BLE001 - looks only
        _once(f"fx:{type(ex).__name__}", f"a slam's effects can't be shown here: {type(ex).__name__}: {ex}")


if networking is not None:
    # Short names: a message's name travels with it.
    _start = networking.host.json_message(_on_start, "aurelia:slam")
    _stop = networking.host.message(_on_stop, "aurelia:unslam")
    _fx = networking.broadcast.json_message(_on_fx, "aurelia:slamfx")
    NETWORK: tuple[Any, ...] = (_start, _stop, _fx)
else:
    NETWORK = ()


def _tell_start(start_z: float, minimum: float) -> None:
    if networking is not None:
        _start(float(start_z), float(minimum))


def _tell_stop() -> None:
    if networking is not None:
        _stop()


def _tell_fx(where: list[float], kind: str, band: int, yaw: int, player: int) -> None:
    _fx(where, kind, band, yaw, player)


HOOKS = (_tick, _landed, _on_new_map)
OPTIONS = (who_option, kind_option, height_option)
