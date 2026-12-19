"""Kinetic Aspis: what TPS's native `GladiatorActionSkill` did that BL2's base ActionSkill doesn't.

BL2 runs the skill's own graph (read with dev/bpdgraph.py, 2026-10-18): 11 s, the shield shown and hidden, and the
reactions to events the native class raised. That class did three things, done here with its own data:

- **absorb**: while the Aspis is up, damage that comes at her from the front is blocked and added up - within
  `Att_Gladiator_AegisAngle` (65 degrees each side; `_Melee` 90 for a melee hit) - with the graph's hit sound
  (`AthenaShield_Damaged`); its `OnAegisDamageAbsorbed` branches (skill extras) aren't raised: they hang (see _absorb);
- **throw**: pressing the action skill again (BL2's second press, `ServerStartActionSkillActiveAbility`) throws it, and
  so does the skill running out; the throw is her own `ShieldProjectile` (speed 4200, homing, bouncing, 14 s; it calls
  itself back), spawned from her hands as BL2 spawns a thrown grenade;
- **its damage**: on a hit the projectile's graph explodes (`Behavior_Explode_3`/`_4`: damage formula 0, nothing
  linked - TPS's native projectile supplied it) and then deals its own base hit (`Behavior_CauseDamage_11`, worked out
  in the graph from her attributes: 50 at level 20). The explosion is given what she absorbed times
  `Des_DamageMultiplier` (TPS: 1.0) when she throws (measured 2026-10-18: the projectile's own `Damage`, which this
  set before, is read by nothing in BL2 - the explosion landed 0);
- **the shield on her arm**: the native class put TPS's Aspis model on her `KineticShield` socket while it was up;
  BL2's doesn't, and the graph's own shield effects are particles the build doesn't carry (it was invisible: a Nexus
  report, 2026-11-17). The model (`Weap_Co_AthenaShield.Mesh.Skel_AthenaShield`, carried) goes on her body's socket
  (others see it) and her first-person arms' (she does) while the skill runs;
- **the catch**: the thrown Aspis homes back to her and the native class caught it; BL2 has no catch, so it circled
  inside her, spinning and humming, until its 14 s ran out (the same report). Back within reach, it is caught - the
  outgoing projectile and the one its graph sends back to her after a hit (`ShieldProjectile_Return`) alike;
- **the shield in flight**: TPS's projectiles draw it with a static mesh and a particle the build doesn't carry, so a
  thrown Aspis was invisible (a play-tester, 2026-11-20). Each game puts her carried Aspis model on both projectiles
  as they are made, as TPS's return projectile does (turned flat, larger for her);
- **her arm up**: her anim trees (first person and body) hold the Aspis poses on their off-hand branch behind a
  `DualWieldSwitch` blend, which the native class opened while the skill ran; BL2 opens it only for a Gunzerker's
  skill (`Behavior_SetDualWieldBlendState` asks a `DualWieldActionSkill`), so the Aspis floated with no arm under it
  (a Nexus report, 2026-11-18). The switch is opened here with TPS's raise (`SpecialMove_KineticShield_Start`), and
  closed after its lowering/throw (`_End`).
"""

from __future__ import annotations

import math
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from ...core import calls, looks

ARCHETYPE = "GD_Gladiator_Skills.ActionSkill.ActionSkill_Gladiator"
SHIELD_PROJECTILE = "GD_Gladiator_Skills.Projectiles.ShieldProjectile"
FLYING = ("ShieldProjectile", "ShieldProjectile_Return")   # her projectiles' definitions (GD_Gladiator_Skills.Projectiles)
FLY_PITCH = 16384                           # TPS's turn on the projectiles' shield models: flat, a thrown disc
FLY_SCALES = ((True, 1.5), (False, 1.0))    # (only she sees it, scale): TPS's return projectile's two models
EXPLOSIONS = ("Behavior_Explode_3", "Behavior_Explode_4")   # its graph's two hit branches (dev/bpdgraph.py)
AEGIS_ANGLE = "GD_Gladiator_Skills.Misc.Att_Gladiator_AegisAngle"
AEGIS_ANGLE_MELEE = "GD_Gladiator_Skills.Misc.Att_Gladiator_AegisAngle_Melee"
MULTIPLIER = "GD_Gladiator_Skills.Misc.Des_DamageMultiplier"
# Her holographic shield: TPS's particle meshes, carried apart (athena/build.MESHES), first person -> mesh.
HOLO_MESH = {True: "BL2TPS_Athena_Meshes.Meshes.AthenaShield_Outer",
             False: "BL2TPS_Athena_Meshes.Meshes.KineticShield_3rd"}
HOLO_COLOR = (2.0, 0.04, 0.026, 1.0)
# TPS's own hologram (her graph attaches it to her arm, first person and body), carried since 0.8.0 build 4: then the
# stand-in above isn't drawn
OUTER_PARTICLE = "FX_CO_Gladiator.Particles.Part_Glad_ShieldOuter"
# What only her archetype's TPS-native properties referenced: kept resident (core/hunter.keep_resident).
KEEP = (SHIELD_PROJECTILE, AEGIS_ANGLE, AEGIS_ANGLE_MELEE, "Weap_Co_AthenaShield.Mesh.Skel_AthenaShield",
        "GD_Gladiator_Streaming.ShieldAttachment.AnimTree_Shield", "Anim_Co_1st_Person.Anim_AthenaShield",
        "Weap_Co_AthenaShield.AthenaShield_A_Diff", "Char_Co_Gladiator.Texture.AthenaShield_Comp",
        *(f"StaticMesh'{path}'" for path in HOLO_MESH.values()),
        "GD_Gladiator_Skills.Misc.SpecialMove_KineticShield_Start",
        "GD_Gladiator_Skills.Misc.SpecialMove_KineticShield_End",
        "GD_Gladiator_Skills.Misc.SpecialMove_KineticShield_Finish_1st",
        "GD_Gladiator_Skills.Misc.SpecialMove_KineticShield_Flinch_1st")
SHIELD_MESH = "Weap_Co_AthenaShield.Mesh.Skel_AthenaShield"
SHIELD_TREE = "GD_Gladiator_Streaming.ShieldAttachment.AnimTree_Shield"
SHIELD_ANIMS = "Anim_Co_1st_Person.Anim_AthenaShield"
# Its charge-up as TPS's native class played it on the model (her archetype's ShieldChargeUpAnimationThresholds, read
# 2026-11-27): from each threshold (the player's skill damage times it) a switch of its tree to a child (with a blend
# time), and a node whose play rate goes from its least to its most as the charge goes on to its second threshold,
# then to its capped rate. (threshold, switch, child, blend, rate node, least, most, most at, capped)
CHARGE_STAGES = (
    (3.0, "RingSwitch", 0, 0.0, "InnerRingPlayRate", 1.0, 2.5, 7.0, 5.0),
    (7.0, None, 0, 0.0, None, 0.0, 0.0, 0.0, 0.0),
    (12.0, "RingSwitch", 1, 0.0, "OuterRingPlayRate", 1.0, 2.5, 20.0, 5.0),
    (20.0, "BladesOutPose", 1, 0.2, None, 0.0, 0.0, 0.0, 0.0),
    (20.0, "BladesSpinSwitch", 1, 0.0, "BladesPlayRate", 1.0, 5.0, 32.0, 6.0),
    (32.0, "BladesDeployedPose", 1, 0.15, None, 0.0, 0.0, 0.0, 0.0),
)
SHIELD_TEXTURE = "Weap_Co_AthenaShield.AthenaShield_A_Diff"
SOCKET = "KineticShield"
CATCH_AFTER = 0.75                          # seconds out before a throw can be caught (it leaves from her hands;
                                            # the return, made where the throw ended, is caught at once)
CATCH_REACH = 160.0                         # units from her middle: caught
CATCH_EVERY = 0.1
WATCH_EVERY = 0.25                          # seconds between checks that the skill still runs while her Aspis shows
RAISE = "GD_Gladiator_Skills.Misc.SpecialMove_KineticShield_Start"
LOWER = "GD_Gladiator_Skills.Misc.SpecialMove_KineticShield_End"
ARM_SWITCH = "DualWieldSwitch"              # the per-bone blend over her trees' off-hand branch (first person and body)
ARM_BLEND = 0.1
_absorbed: dict[int, float] = {}            # her pawn's address -> damage absorbed in this Aspis
_shown: dict[int, list[tuple[UObject, UObject]]] = {}   # her pawn's address -> (parent, shield component) shown
_thrown: set[int] = set()
_busy = [False]


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Kinetic Aspis: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _value(cls: str, path: str, context: UObject, default: float) -> float:
    obj = _find(cls, path)
    if obj is None:
        return default
    try:
        return float(obj.GetValue(context)[0])
    except Exception:  # noqa: BLE001 - a value that can't be read: TPS's default
        return default


def running(pawn: UObject | None) -> bool:
    skill = getattr(pawn, "MyActionSkill", None) if pawn is not None else None
    arch = skill.ObjectArchetype if skill is not None else None
    return arch is not None and arch._path_name() == ARCHETYPE and bool(pawn.IsActionSkillRunning())


def _from_front(pawn: UObject, source: Any, half_angle: float) -> bool:
    """Whether `source` (a location) is within `half_angle` degrees of where she faces, flat on the ground."""
    controller = pawn.Controller
    yaw = int((controller.Rotation if controller is not None else pawn.Rotation).Yaw) / 65536.0 * 360.0
    bearing = math.degrees(math.atan2(source.Y - pawn.Location.Y, source.X - pawn.Location.X))
    return abs((bearing - yaw + 180.0) % 360.0 - 180.0) <= half_angle


@hook("WillowGame.WillowPlayerPawn:TakeDamage")
def _absorb(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    if not running(obj) or int(obj.Role) < 3 or args.Damage <= 0:
        return None
    causer = args.DamageCauser
    attacker = args.InstigatedBy.Pawn if args.InstigatedBy is not None else None
    source = causer if causer is not None and causer is not obj else attacker
    if source is None:
        return None
    melee = args.DamageType is not None and "Melee" in args.DamageType.Name
    half = _value("DesignerAttributeDefinition", AEGIS_ANGLE_MELEE if melee else AEGIS_ANGLE, obj, 90.0 if melee else 65.0)
    if not _from_front(obj, source.Location, half):
        return None
    key = obj._get_address()
    before = _absorbed.get(key, 0.0)
    _absorbed[key] = before + float(args.Damage)
    _phalanx(obj, attacker, float(args.Damage), melee)
    _charge_up(obj, before, _absorbed[key])
    _spin_up(obj, _absorbed[key])
    from . import superconductor  # noqa: PLC0415
    from ...core import later  # noqa: PLC0415
    later.first(superconductor.absorbed, obj)
    # Only the graph's sound for a hit on the shield. NOT `OnAegisDamageAbsorbed`: its branches loop on what the native
    # class kept (the absorbed total, read through a property BL2's ActionSkill doesn't have, so always 0), and raised
    # from here it never returned - the game hung inside RunCustomEvent (2026-10-18, read with dev/pystack.py).
    calls.script(obj.MyActionSkill.RunCustomEvent, "AthenaShield_Damaged", obj, attacker)
    return Block


# Its charge-up: TPS's native class raised `OnAegisChargeLevelReached` (the level, 0-5) as the damage absorbed passed
# each of its `ShieldChargeUpAnimationThresholds`: the player's skill damage times these (read from her TPS archetype
# with dev/tps_natives.py-style dumps, 2026-11-22). The graph plays the Aspis's spin-up sounds on them (inner ring,
# its acceleration, middle ring, blades, blades out); without it the shield charged silently (the user, 2026-11-22).
CHARGE_LEVELS = (3.0, 7.0, 12.0, 20.0, 20.0, 32.0)
CHARGE_EVENT = "OnAegisChargeLevelReached"
charged = [0]                               # dev status: charge levels raised


def _charge_up(pawn: UObject, before: float, after: float) -> None:
    from ...core import skilldamage  # noqa: PLC0415

    try:
        unit = skilldamage.player_skill_damage(pawn.Controller)
    except Exception:  # noqa: BLE001 - no curve to read: no charge sounds
        return
    levels = [level for level, scale in enumerate(CHARGE_LEVELS) if before < unit * scale <= after]
    if levels:
        from ...core import later  # noqa: PLC0415

        later.first(_raise_levels, WeakPointer(pawn), tuple(levels))


def _spin_up(pawn: UObject, charge: float) -> None:
    """Her Aspis model's rings and blades for this much absorbed (CHARGE_STAGES), on every model of it she shows."""
    from ...core import skilldamage  # noqa: PLC0415

    try:
        unit = skilldamage.player_skill_damage(pawn.Controller)
    except Exception:  # noqa: BLE001 - no curve to read: the model stays still
        return
    glow = _shield_material(pawn)
    if glow is not None:
        for name, value in _thresholds(min(1.0, charge / max(unit * CHARGE_FULL, 1.0))).items():
            glow.SetScalarParameterValue(name, value)
    for _parent, comp in _shown.get(pawn._get_address(), []):
        if getattr(comp, "SkeletalMesh", None) is None or comp.Animations is None:
            continue
        for start, switch, child, blend, rate_node, least, most, most_at, capped in CHARGE_STAGES:
            if charge < unit * start:
                break
            node = comp.FindAnimNode(switch) if switch else None
            if node is not None and hasattr(node, "SetActiveChild"):
                node.SetActiveChild(child, blend)
            elif node is not None and hasattr(node, "SetBlendTarget"):
                node.SetBlendTarget(float(child), blend)
            rate = comp.FindAnimNode(rate_node) if rate_node else None
            if rate is not None:
                top = unit * most_at
                if charge > top and capped > 0.0:
                    value = capped
                else:
                    span = max(top - unit * start, 1.0)
                    value = least + (most - least) * min(1.0, (charge - unit * start) / span)
                rate.ScaleByValue = value


def _raise_levels(ref: WeakPointer, levels: tuple[int, ...]) -> None:
    from ...core import kernel  # noqa: PLC0415

    pawn = ref()
    if pawn is None or pawn.bDeleteMe or not running(pawn):
        return
    skill = pawn.MyActionSkill
    provider = skill.ObjectArchetype.BehaviorProviderDefinition if skill.ObjectArchetype is not None else None
    if provider is None:
        return
    handle = skill.GetBehaviorConsumerHandle()
    for level in levels:
        kernel.raise_event(handle, provider, CHARGE_EVENT, level)
        charged[0] += 1


# Two Phalanx skills whose effect TPS's native Aspis read (dev/skill_audit.py: their attributes read properties BL2
# hasn't; their values are right, core/skillstats.py reads them):
# - United Front: damage the Aspis absorbs recharges her shield and her friends' near her, by its share (25% at 5/5);
# - Return Fire: an absorbed shot has its chance (50% at 5/5) to go back at the shooter, for the damage it carried.
UNITED_FRONT = "GD_Gladiator_Skills.Misc.Att_UnitedFront_ShieldPowerScale"
RETURN_FIRE = "GD_Gladiator_Skills.Misc.Att_ReturningFire_ReflectChance"
UNITED_FRONT_RANGE = 1500.0                 # "nearby friends": TPS's number wasn't carried; about a room
reflected = [0, 0.0]                        # dev status: shots sent back, their damage


def _phalanx(pawn: UObject, attacker: UObject | None, damage: float, melee: bool) -> None:
    import random  # noqa: PLC0415

    from ...core import later, skillstats  # noqa: PLC0415

    pc = pawn.Controller
    share = skillstats.total(pc, UNITED_FRONT)
    if share > 0.0:
        later.first(_recharge, WeakPointer(pawn), damage * share)
    chance = skillstats.total(pc, RETURN_FIRE)
    if chance > 0.0 and not melee and attacker is not None and random.random() < chance:
        later.first(_send_back, WeakPointer(pc), WeakPointer(attacker), damage)


def _recharge(ref: WeakPointer, amount: float) -> None:
    from ...core import behaviours  # noqa: PLC0415

    pawn = ref()
    if pawn is None or pawn.bDeleteMe:
        return
    here = pawn.Location
    for other in behaviours.players():
        if other is None or other.bDeleteMe:
            continue
        there = other.Location
        if other != pawn and math.dist((here.X, here.Y, here.Z), (there.X, there.Y, there.Z)) > UNITED_FRONT_RANGE:
            continue
        top = float(other.GetMaxShieldStrength())
        if top > 0.0:
            other.SetShieldStrength(min(top, float(other.GetShieldStrength()) + amount))


def _send_back(pc_ref: WeakPointer, attacker_ref: WeakPointer, damage: float) -> None:
    """The shot back at its shooter, in her name (a hit dealt from Python: through hit_for and calls.script)."""
    from ...core import actors  # noqa: PLC0415

    pc, attacker = pc_ref(), attacker_ref()
    if pc is None or attacker is None or attacker.bDeleteMe or float(attacker.GetHealth()) <= 0.0:
        return
    target, amount = actors.hit_for(attacker, damage)
    if target is None or amount <= 0.0:
        return
    zero = unrealsdk.make_struct("Vector")
    calls.script(target.TakeDamage, Damage=float(amount), InstigatedBy=pc, HitLocation=target.Location, Momentum=zero,
                 DamageType=unrealsdk.find_class("WillowDmgSource_Bullet"), HitInfo=unrealsdk.make_struct("TraceHitInfo"),
                 DamageCauser=pc.Pawn)
    reflected[0] += 1
    reflected[1] += amount


def _shield_spec() -> Any:
    """The Aspis model's material, TPS's Mat_Glad_ShieldInner ported from its compiled shader (tools/shadercache.py;
    TPS's mesh names none, its native class put this on it): its own texture, shaded by how it faces the eye (lit by
    the scene it drew black on her first-person arms, 2026-11-27); its rings and blades glow red
    (TPS's GlowColor 2/0.05/0.05) as five thresholds rise with the charge (SHIELD_THRESHOLDS): each zone of the model,
    picked by its vertex colour (inner ring red, outer ring green, blades blue), fills from the inside of its glow mask
    (AthenaShield_Comp's green) outwards, then burns at full where its second UV marks it; the mask's red pulses with
    the second and fourth."""
    from ...core import shaders  # noqa: PLC0415

    return shaders.Shader(
        name="AthenaAspisPort", usage=("bUsedWithSkeletalMesh",), two_sided=True, vertex_color=True, coordinates=2,
        textures=(("Comp", SHIELD_COMP), ("Diffuse", SHIELD_TEXTURE)),
        vectors=(("GlowColor", (2.0, 0.05, 0.05, 1.0)),),
        scalars=tuple((name, 0.0) for name, _curve in SHIELD_THRESHOLDS),
        code="""float2 uv = Parameters.TexCoords[0];
float3 vc = Parameters.VertexColor.rgb;
float4 comp = tex2D(TEX(0), uv);
float s = sqrt(comp.g);
float b1 = saturate(floor(s * 15.0 * p_Threshold1Val)) * vc.x;
float b3 = saturate(floor(s * 12.0 * p_Threshold3Val)) * vc.y;
float b5 = saturate(floor(s * 15.0 * p_Threshold5Val)) * vc.z;
float base = p_Threshold3Val * b3 + p_Threshold1Val * b1 + p_Threshold5Val * b5;
float full = saturate(floor(base + 0.001)) * Parameters.TexCoords[1].x;
float i = comp.r * (p_Threshold2Val * vc.x + p_Threshold4Val * vc.y) * 8.0 + base + 10.0 * full;
float3 d = tex2D(TEX(1), uv).rgb;
float facing = saturate(abs(normalize(Parameters.TangentCameraVector).z));
return float4(d * (0.45 + 0.55 * facing) + min(i * GlowColor.rgb, 4.0), 1.0);
""")


# TPS's ShieldChargeUpMaterialParameters (her archetype): each parameter's linear ramp from 0 to 1 over a share of
# ShieldChargeUpMaximumForFxPurposes (the charge / (player skill damage x 32)).
SHIELD_THRESHOLDS = (("p_Threshold1Val", (0.0, 0.0938)), ("p_Threshold2Val", (0.0938, 0.2188)),
                     ("p_Threshold3Val", (0.2188, 0.375)), ("p_Threshold4Val", (0.55, 0.625)),
                     ("p_Threshold5Val", (0.625, 1.0)))
SHIELD_COMP = "Char_Co_Gladiator.Texture.AthenaShield_Comp"


def _thresholds(fraction: float) -> dict[str, float]:
    return {name: min(1.0, max(0.0, (fraction - lo) / (hi - lo))) for name, (lo, hi) in SHIELD_THRESHOLDS}


def _shield_material(pawn: UObject | None = None) -> UObject | None:
    """Her own instance of it (its charge is hers), or the material itself for a model that never charges."""
    from ...core import shaders  # noqa: PLC0415

    spec = _shield_spec()
    if pawn is None:
        return shaders.material(spec)
    return shaders.instance(spec, f"AthenaAspis_{pawn.Name}", scalars=_thresholds(0.0))


CHARGE_FULL = 32.0                          # ShieldChargeUpMaximumForFxPurposes: the player's skill damage times this


def show(pawn: UObject) -> int:
    """Her Aspis model on her arm (see above): on her body for others, on her first-person arms for her."""
    hide(pawn)
    mesh = _find("SkeletalMesh", SHIELD_MESH)
    if mesh is None:
        return 0
    shown = []
    material = _shield_material(pawn)
    for parent, first_person in ((pawn.Mesh, False), (getattr(pawn, "Arms", None), True)):
        if parent is None or parent.SkeletalMesh is None:
            continue
        if not any(str(s.SocketName) == SOCKET for s in parent.SkeletalMesh.Sockets):
            continue
        comp = unrealsdk.construct_object("SkeletalMeshComponent", pawn, looks.part_name("Aspis"))
        tree, anims = _find("AnimTree", SHIELD_TREE), _find("AnimSet", SHIELD_ANIMS)
        if tree is not None and anims is not None:
            comp.AnimSets = [anims]
            comp.SetAnimTreeTemplate(tree)
        comp.SetSkeletalMesh(mesh)
        if material is not None:
            comp.SetMaterial(0, material)
        if first_person:
            comp.SetOnlyOwnerSee(True)
            comp.bInWorldForeground = bool(parent.bInWorldForeground)   # drawn with her arms, at their FOV
        else:                               # seen as her body is (BL2 shows it to her too in third person)
            comp.SetOwnerNoSee(bool(parent.bOwnerNoSee))
        comp.SetShadowParent(parent)
        if getattr(parent, "LightEnvironment", None) is not None:
            comp.SetLightEnvironment(parent.LightEnvironment)
        parent.AttachComponentToSocket(comp, SOCKET)
        shown.append((parent, comp))
        holo = None if _find("ParticleSystem", OUTER_PARTICLE) is not None else _hologram(pawn, parent, first_person)
        if holo is not None:
            shown.append((parent, holo))
    _shown[pawn._get_address()] = shown
    return len(shown)


def _hologram_material() -> UObject | None:
    """TPS's energy shield (Mat_Glad_ShieldOuter, its graph not carried): additive, its glow colour (TPS's GlowColor,
    2.0/0.04/0.026), brightest at the rim, a slow scan running over it."""
    from ...core import shaders  # noqa: PLC0415

    spec = shaders.Shader(
        name="AthenaAspisHologram", blend=shaders.ADDITIVE, two_sided=True, time=True,
        vectors=(("GlowColor", HOLO_COLOR),),
        code="""float facing = saturate(abs(normalize(Parameters.TangentCameraVector).z));
float rim = pow(1.0 - facing, 2.0);
float scan = 0.75 + 0.25 * sin(Time * 5.0 + Parameters.TexCoords[0].y * 60.0);
return float4(GlowColor.rgb * (0.12 + 0.6 * rim) * scan, 1.0);
""")
    return shaders.material(spec)


def _hologram(pawn: UObject, parent: UObject, first_person: bool) -> UObject | None:
    mesh = _find("StaticMesh", HOLO_MESH[first_person])
    material = _hologram_material()
    if mesh is None or material is None:
        return None
    comp = unrealsdk.construct_object("StaticMeshComponent", pawn, looks.part_name("AspisHologram"))
    comp.SetStaticMesh(mesh)
    comp.SetMaterial(0, material)
    if first_person:
        comp.SetOnlyOwnerSee(True)
        comp.bInWorldForeground = bool(parent.bInWorldForeground)
    else:
        comp.SetOwnerNoSee(bool(parent.bOwnerNoSee))
    comp.CastShadow = False
    parent.AttachComponentToSocket(comp, SOCKET)
    return comp


def hide(pawn: UObject) -> None:
    for parent, comp in _shown.pop(pawn._get_address(), []):
        try:
            parent.DetachComponent(comp)
        except Exception:  # noqa: BLE001 - a part already gone with its pawn
            pass


def _arm_switch(pawn: UObject, weight: float) -> None:
    for comp in (pawn.Mesh, getattr(pawn, "Arms", None)):
        node = comp.FindAnimNode(ARM_SWITCH) if comp is not None and comp.Animations is not None else None
        if node is not None and hasattr(node, "SetBlendTarget"):
            node.SetBlendTarget(weight, ARM_BLEND)


def _play(pawn: UObject, path: str) -> float:
    """One of TPS's Aspis moves on her (each game plays it for the pawns it sees); its length, 0 if not played."""
    move = _find("Object", path)
    sm = getattr(pawn, "SMComponent", None)
    if move is None or sm is None:
        return 0.0
    return float(sm.PlayLocal(move, 1.0, 0.0, "", None, None) or 0.0)


def raise_arm(pawn: UObject) -> None:
    _arm_switch(pawn, 1.0)
    _play(pawn, RAISE)


def lower_arm(pawn: UObject) -> None:
    from ...core import timers  # noqa: PLC0415

    took = _play(pawn, LOWER)
    timers.after(max(took, ARM_BLEND), _arm_down, WeakPointer(pawn))


def _arm_down(pawn_ref: WeakPointer) -> None:
    pawn = pawn_ref()
    if pawn is not None and not pawn.bDeleteMe and not running(pawn):
        _arm_switch(pawn, 0.0)


def _catch(projectile_ref: WeakPointer, since: float) -> None:
    """The thrown Aspis back in her hands once it has come back within reach (see above). Her pawn is the projectile's
    instigator, read at each check: a projectile has none yet as it is set up from its definition (measured)."""
    from ...core import timers  # noqa: PLC0415

    projectile = projectile_ref()
    if projectile is None or projectile.bDeleteMe:
        return
    pawn = projectile.Instigator
    returning = projectile.GetProjectileDefinition().Name == FLYING[1]
    if returning and pawn is not None and not pawn.bDeleteMe and projectile._get_address() not in _homing:
        _homing.add(projectile._get_address())
        timers.after(0.0, _fly_home, projectile_ref,
                     {"at": None, "when": timers.now(), "blocked": 0.0, "key": projectile._get_address()})
    if pawn is not None and not pawn.bDeleteMe and (returning or timers.now() - since >= CATCH_AFTER):
        a, b = projectile.Location, pawn.Location
        if math.dist((a.X, a.Y, a.Z), (b.X, b.Y, b.Z)) <= CATCH_REACH:
            # Its own behaviour: the actor's Destroy() is refused for these projectiles (returns False, measured).
            calls.script(projectile.Behavior_Destroy)
            return
    timers.after(CATCH_EVERY, _catch, projectile_ref, since)


# Its flight home. TPS's returning class (OzWillowReturningProjectile) flew it back to her; BL2's has no target for it
# (it stopped where it was, "the shield floats", 2026-11-20) and stops at the world (a throw that hit a wall pressed
# against it). Made to fly through the world instead (0.8.0 build 2), it cut through the ground on its way back,
# often (the user, 2026-11-27). Flown here each tick: straight at her chest at its speed (ShieldProjectile_Return's
# 4000), the world still in its way; blocked (it moved under a third of what it should have, or BL2 stopped it), it
# climbs; blocked a whole second, it goes through after all, so it always comes home.
RETURN_SPEED = 4000.0
RETURN_AIM_UP = 30.0                         # units above her middle: her chest
CLIMB = 0.95                                 # of its speed straight up while blocked
THROUGH_AFTER = 1.0                          # seconds blocked before it flies through
PHYS_PROJECTILE = 6
_homing: set[int] = set()


def _fly_home(projectile_ref: WeakPointer, state: dict[str, Any]) -> None:
    from ...core import timers  # noqa: PLC0415

    projectile = projectile_ref()
    pawn = projectile.Instigator if projectile is not None and not projectile.bDeleteMe else None
    if pawn is None or pawn.bDeleteMe:
        _homing.discard(state["key"])
        return
    now = timers.now()
    step = max(now - state["when"], 1e-3)
    a = projectile.Location
    if state["at"] is not None and projectile.bCollideWorld:
        moved = math.dist(state["at"], (a.X, a.Y, a.Z))
        blocked = int(projectile.Physics) != PHYS_PROJECTILE or moved < RETURN_SPEED * step / 3.0
        state["blocked"] = state["blocked"] + step if blocked else max(0.0, state["blocked"] - step)
        if state["blocked"] >= THROUGH_AFTER:
            projectile.bCollideWorld = False
    state["at"], state["when"] = (a.X, a.Y, a.Z), now
    b = pawn.Location
    dx, dy, dz = b.X - a.X, b.Y - a.Y, b.Z + RETURN_AIM_UP - a.Z
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length <= CATCH_REACH + RETURN_SPEED * step:
        # in her hands this tick (checked each tick: at its speed it passed through her between two catch checks
        # and circled back, half a second, measured)
        calls.script(projectile.Behavior_Destroy)
        _homing.discard(state["key"])
        return
    if length >= 1.0:
        if projectile.HomingActor is not None:
            projectile.SetHomingTarget(None, 0)
        if int(projectile.Physics) != PHYS_PROJECTILE:
            projectile.SetPhysics(PHYS_PROJECTILE)
        if state["blocked"] > 0.0 and projectile.bCollideWorld:
            flat = math.hypot(dx, dy) or 1.0
            side = RETURN_SPEED * math.sqrt(1.0 - CLIMB * CLIMB) / flat
            velocity = (dx * side, dy * side, RETURN_SPEED * CLIMB)
        else:
            k = RETURN_SPEED / length
            velocity = (dx * k, dy * k, dz * k)
        projectile.Velocity = unrealsdk.make_struct("Vector", X=velocity[0], Y=velocity[1], Z=velocity[2])
    timers.after(0.0, _fly_home, projectile_ref, state)


def throw(pawn: UObject) -> UObject | None:
    """Her Aspis thrown from her hands, carrying what she absorbed; once per Aspis."""
    key = pawn._get_address()
    if key in _thrown:
        return None
    pc = pawn.Controller
    definition = _find("ProjectileDefinition", SHIELD_PROJECTILE)
    if pc is None or definition is None:
        _log(f"can't throw: controller {pc}, projectile {definition}")
        return None
    _thrown.add(key)
    made = calls.script(pc.Behavior_SpawnCurrentProjectile, definition, False, False, False, False)
    projectile = made[0] if isinstance(made, tuple) else made
    if projectile is None:
        _log("the throw made no projectile")
        return None
    absorbed = _absorbed.get(key, 0.0)
    multiplier = _value("DesignerAttributeDefinition", MULTIPLIER, pawn, 1.0)
    charge = absorbed * multiplier
    # The graph's explosions are shared by every throw (a definition's behaviours), so each throw sets them as it
    # leaves her hands; the hit follows within seconds.
    for name in EXPLOSIONS:
        explode = _find("Behavior_Explode", f"{SHIELD_PROJECTILE}:BehaviorProviderDefinition_0.{name}")
        if explode is not None:
            formula = explode.DamageFormula
            formula.BaseValueConstant = charge
            explode.DamageFormula = formula
    projectile.Damage = charge
    projectile.MyDamageType = unrealsdk.find_class("WillowDmgSource_Skill")
    # Her as its thrower: BL2 leaves a projectile made this way without one (TPS's native class set it). Its graph's
    # every search for a target is made from its thrower's side - the enemy in her sights as it leaves, the nearest
    # enemy after each hit (Wrath of the Goddess's ricochets) - and with nobody there each found nothing: the Aspis
    # flew straight on, or came back after the first hit (the user, 2026-11-27: "the shield doesn't go anywhere").
    projectile.Instigator = pawn
    if projectile.HomingActor is None:
        # Its graph looks for its target as it spawns (ProjectileBehavior_FindHomingTarget_7: the enemy in her sights,
        # 30 degrees, 7500 units; _9: the spot she aims at), from her view - but BL2 gives a projectile its thrower
        # only after that, so the search found nothing and the Aspis flew straight on and away (the user,
        # 2026-11-27). The same searches, once she is its thrower.
        projectile.FindHomingTarget(HOMING_VIEW_PAWN, 7500.0, 30.0, True, False, True, False, False)
        if projectile.HomingActor is None:
            projectile.FindHomingTarget(HOMING_VIEW_LOCATION, 7500.0, 1.0, True, False, True, False, False)
    # The two values its graph reads from the projectile that TPS's native class kept on it: the targets it may still
    # go on to (Wrath of the Goddess's ricochets: the graph counts them down from what its spawn branch writes, 5, into
    # a plain variable of that name) and how long it seeks the next before coming back (its first seek, 1.25 s). Unset
    # they read 0: no ricochet, and back at once.
    _datum(projectile, "UserSkill_Number", IDT_INT, RICOCHETS)
    _datum(projectile, "TimerDelay", IDT_FLOAT, SEEK_TIME)
    from ...core import timers  # noqa: PLC0415
    timers.after(0.0, _home, WeakPointer(projectile),
                 {"hit": set(), "left": RICOCHETS, "by": WeakPointer(pawn), "aim": None})
    return projectile


IDT_INT, IDT_FLOAT = 1, 2                   # EInstanceDataType
RICOCHETS = 5                               # ShieldProjectile's Behavior_IntMath_6
SEEK_TIME = 1.25                            # ShieldProjectile's Behavior_ModifyTimer_3


def _datum(holder: UObject, name: str, kind: int, value: float) -> None:
    holder.RemoveInstanceData(name)
    fields = {"Int": int(value)} if kind == IDT_INT else {"Float": float(value)}
    holder.SetInstanceData(unrealsdk.make_struct("InstanceDataUnion", Name=name, Type=kind, **fields), False)


# Its flight from enemy to enemy. Its definition doesn't collide with actors: TPS's native class
# (OzWillowAegisShieldProjectile) raised `OnCloseToTarget` as it reached its homing target, and the graph does the rest
# (dev/bpdgraph.py): the explosion and the hit, Zeus's Rage, a count of targets, the next enemy near it
# (FindHomingTarget) or, with none left or the count reached, the return to her. Made to collide instead (0.7.0) it
# ended on the first touch through BL2's own projectile code, hit once and came back ("the shield doesn't go
# anywhere", the user, 2026-11-27). Here each tick watches its target and raises the event once per target as it
# arrives. A target riding on another body (a turret on a vehicle) is hit BL2's way instead, by touch: a hit started
# from Python can hang the game on one (core/actors.hit_for).
CLOSE_REACH = 160.0
HOMING_VIEW_PAWN, HOMING_VIEW_LOCATION = 2, 3   # EHomingTargetType: HTARGET_ViewGuidePawn, _ViewGuideLocation                         # units beyond the target's own collision radius


def _home(projectile_ref: WeakPointer, flight: dict[str, Any]) -> None:
    from ...core import kernel, timers  # noqa: PLC0415

    projectile = projectile_ref()
    if projectile is None or projectile.bDeleteMe:
        return
    aim = flight["aim"]() if flight["aim"] is not None else None
    if aim is None and not flight["hit"]:
        aim = projectile.HomingActor            # its first target, found as it left her hands
        if aim is not None:
            flight["aim"] = WeakPointer(aim)
    if aim is None or aim.bDeleteMe or aim.GetHealth() <= 0:
        # no target (flying on until its graph's timer brings it back), or its next one died on the way
        if flight["hit"] and not _ricochet(projectile, flight):
            _send_home(projectile)
            return
        timers.after(0.0, _home, projectile_ref, flight)
        return
    if flight["hit"]:
        _steer(projectile, aim)                 # after its first hit BL2's homing lets go of any target (measured)
    a, b = projectile.Location, aim.Location
    cylinder = getattr(aim, "CylinderComponent", None)
    reach = CLOSE_REACH + (float(cylinder.CollisionRadius) if cylinder is not None else 0.0)
    if math.dist((a.X, a.Y, a.Z), (b.X, b.Y, b.Z)) <= reach:
        flight["hit"].add(aim._get_address())
        flight["aim"] = None
        base = aim.Base
        if base is not None and base.IsA("Pawn"):
            projectile.SetCollision(True, False, False)     # BL2's own touch lands this one's hit
            return
        definition = projectile.GetProjectileDefinition()
        kernel.raise_event(projectile.GetBehaviorConsumerHandle(), definition.BehaviorProviderDefinition,
                           "OnCloseToTarget", aim)      # its one output, CurrentTarget
        hops[0] += 1
        if projectile.bDeleteMe:
            return
        if not _ricochet(projectile, flight):
            _send_home(projectile)
            return
    timers.after(0.0, _home, projectile_ref, flight)


# Wrath of the Goddess's ricochets (TPS's Phalanx "User"; the Aspis goes on to up to 5 more enemies): its graph's own
# count and search for the next enemy find nothing in BL2 (the same searches made from Python find them; 2026-11-27),
# so the next enemy is chosen here as TPS's native class answered the graph: the nearest one in reach, alive,
# hostile to her and not hit by this throw. Without the skill, or with none left, it comes back to her.
RICOCHET_SKILL = "GD_Gladiator_Skills.Phalanx.User"
RICOCHET_REACH = 5000.0                     # ShieldProjectile's FindHomingTarget_6


def _skill_running(pawn: UObject, path: str) -> bool:
    skill = _find("SkillDefinition", path)
    pc = pawn.Controller if pawn is not None else None
    if skill is None or pc is None:
        return False
    for manager in unrealsdk.find_all("SkillEffectManager", exact=False):
        if not manager.Name.startswith("Default__"):
            return bool(manager.IsSkillActive(pc, skill))
    return False


def _ricochet(projectile: UObject, flight: dict[str, Any]) -> bool:
    from ...core import actors, behaviours  # noqa: PLC0415

    pawn = flight["by"]()
    if pawn is None or flight["left"] <= 0 or not _skill_running(pawn, RICOCHET_SKILL):
        return False
    here = projectile.Location
    best, best_d = None, RICOCHET_REACH
    for enemy in actors.live_ai_pawns_within(projectile, here.X, here.Y, here.Z, RICOCHET_REACH):
        if enemy._get_address() in flight["hit"] or enemy.GetHealth() <= 0 or not behaviours.hostile(enemy, pawn):
            continue
        there = enemy.Location
        d = math.dist((here.X, here.Y, here.Z), (there.X, there.Y, there.Z))
        if d < best_d:
            best, best_d = enemy, d
    if best is None:
        return False
    flight["left"] -= 1
    flight["aim"] = WeakPointer(best)
    _aim_at(projectile, best)
    return True


def _aim_at(projectile: UObject, target: UObject) -> None:
    projectile.HomingTargetType = HOMING_VIEW_PAWN
    projectile.SetHomingTarget(target, 0)


FLIGHT_SPEED = 4200.0                       # ShieldProjectile's SpeedFormula


def _steer(projectile: UObject, target: UObject) -> None:
    """Straight at `target`'s middle at its own speed: its graph's hit turns BL2's homing off, and from then on BL2
    drops every target given to it, each tick (measured 2026-11-27), so the ricochets are flown here."""
    a, b = projectile.Location, target.Location
    dx, dy, dz = b.X - a.X, b.Y - a.Y, b.Z - a.Z
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length < 1.0:
        return
    k = FLIGHT_SPEED / length
    projectile.Velocity = unrealsdk.make_struct("Vector", X=dx * k, Y=dy * k, Z=dz * k)
    projectile.SetRotation(unrealsdk.make_struct("Rotator", Pitch=int(math.degrees(math.atan2(dz, math.hypot(dx, dy)))
                                                                    / 360.0 * 65536),
                                                 Yaw=int(math.degrees(math.atan2(dy, dx)) / 360.0 * 65536), Roll=0))


def _send_home(projectile: UObject) -> None:
    """Its graph's own return (`ReturnShield`: the returning Aspis made where it is), then gone, as its graph does."""
    from ...core import kernel  # noqa: PLC0415

    definition = projectile.GetProjectileDefinition()
    kernel.raise_event(projectile.GetBehaviorConsumerHandle(), definition.BehaviorProviderDefinition, "ReturnShield")
    if not projectile.bDeleteMe:
        calls.script(projectile.Behavior_Destroy)


hops = [0]                                  # dev status: targets reached


def _dress(projectile: UObject) -> None:
    """Her Aspis model on a flying projectile (see above), in whichever game makes or receives it."""
    mesh = _find("SkeletalMesh", SHIELD_MESH)
    if mesh is None:
        return
    material = _shield_material()
    own = [c for c in projectile.Components if c is not None and getattr(c, "SkeletalMesh", None) is not None]
    if own:                                 # the return projectile's own models (their TPS material isn't carried)
        for comp in own:
            if material is not None:
                comp.SetMaterial(0, material)
        return
    for own, scale in FLY_SCALES:
        comp = unrealsdk.construct_object("SkeletalMeshComponent", projectile, looks.part_name("AspisFlying"))
        comp.SetSkeletalMesh(mesh)
        if material is not None:
            comp.SetMaterial(0, material)
        turn = comp.Rotation
        turn.Pitch = FLY_PITCH
        comp.SetRotation(turn)
        comp.SetScale(scale)
        if own:
            comp.SetOnlyOwnerSee(True)
        else:
            comp.SetOwnerNoSee(True)
        projectile.AttachComponent(comp)


@hook("WillowGame.WillowProjectile:InitializeFromDefinition", Type.POST)
def _made(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    definition = obj.GetProjectileDefinition()
    if definition is None or definition.Name not in FLYING or definition.Outer is None \
            or definition.Outer.Name != "Projectiles":
        return
    try:
        _dress(obj)
    except Exception as ex:  # noqa: BLE001 - a look: never worth the throw
        _log(f"thrown shield not drawn: {type(ex).__name__}: {ex}")
    if int(obj.Role) >= 3:
        from ...core import timers  # noqa: PLC0415
        if definition.Name == FLYING[1]:
            _returned[0] = timers.now()
        timers.after(CATCH_EVERY, _catch, WeakPointer(obj), timers.now())


# Every throw comes back. Thrown at the ground close by, its graph's world-hit branch (Wrath of the Goddess's ricochet
# search, which finds nothing in BL2) detonated the Aspis and made no return: it was simply gone (measured 2026-11-27).
# As a thrown Aspis goes, unless a return was just made (its graph's and _send_home make it first, then destroy it),
# its return is made here, where it is.
RETURN_GRACE = 0.5
_returned = [-1.0]


@hook("WillowGame.WillowProjectile:Destroyed")
def _gone(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    from ...core import kernel, timers  # noqa: PLC0415

    if int(obj.Role) < 3:
        return
    definition = obj.GetProjectileDefinition()
    if definition is None or definition.Name != FLYING[0] or definition.Outer is None             or definition.Outer.Name != "Projectiles" or timers.now() - _returned[0] < RETURN_GRACE:
        return
    pawn = obj.Instigator
    if pawn is None or pawn.bDeleteMe:
        return
    kernel.raise_event(obj.GetBehaviorConsumerHandle(), definition.BehaviorProviderDefinition, "ReturnShield")
    returned_late[0] += 1


returned_late = [0]                         # dev status: returns made as a throw went without one


@hook("WillowGame.WillowPlayerController:ServerStartActionSkillActiveAbility")
def _second_press(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    pawn = obj.Pawn
    if _busy[0] or not running(pawn):
        return None
    _busy[0] = True
    try:
        throw(pawn)
        _end_skill(pawn)                        # thrown, the Aspis is down (its graph hides the shield on the end)
    finally:
        _busy[0] = False
    return Block


def _end_skill(pawn: UObject) -> None:
    """The skill ended as BL2 ends one early: its skill (Skill_Gladiator) deactivated in the skill manager, which ends
    the action skill, takes the meter off the HUD and starts the cooldown. The pawn's EndActionSkill alone (before
    0.8.0 build 4) ended the skill but left BL2's duration running: the meter kept counting down its 16.5 s after the
    throw and the cooldown only began then (the user, 2026-11-27: "after throwing the shield, the action skill still
    remains active"; measured: cooldown pool full and still 2 s after the throw, draining at once this way)."""
    pc = pawn.Controller
    definition = pc.PlayerSkillTree.GetActionSkill() if pc is not None and pc.PlayerSkillTree is not None else None
    manager = next((m for m in unrealsdk.find_all("SkillEffectManager", exact=False)
                    if not m.Name.startswith("Default__")), None)
    if definition is not None and manager is not None and manager.IsSkillActive(pc, definition):
        calls.script(manager.DeactivateSkill, pc, definition, False)
    if not pawn.bDeleteMe and pawn.IsActionSkillRunning():
        calls.script(pawn.EndActionSkill)


@hook("WillowGame.WillowPawn:ActionSkillStarted", Type.POST)
def _up(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if running(obj):
        key = obj._get_address()
        _absorbed[key] = 0.0
        _thrown.discard(key)
        try:
            show(obj)
            raise_arm(obj)
        except Exception as ex:  # noqa: BLE001 - the model is a look: never worth the skill
            _log(f"shield not shown: {type(ex).__name__}: {ex}")
        from ...core import timers  # noqa: PLC0415
        timers.after(WATCH_EVERY, _watch, WeakPointer(obj))


def _watch(pawn_ref: WeakPointer) -> None:
    """Her Aspis off her arm, and the arm down, once the skill isn't running, however it ended: a play-tester's level-80
    Athena kept it on her arm, its glow too, with her gun out after a throw (2026-11-21; not reproduced here, where
    ActionSkillEnded takes it off)."""
    from ...core import timers  # noqa: PLC0415

    pawn = pawn_ref()
    if pawn is None or pawn.bDeleteMe:
        return
    if running(pawn):
        timers.after(WATCH_EVERY, _watch, pawn_ref)
        return
    if _shown.get(pawn._get_address()):
        hide(pawn)
        _arm_switch(pawn, 0.0)
        _log("taken off her arm after the skill ended (ActionSkillEnded didn't)")


@hook("WillowGame.WillowPawn:ActionSkillEnded", Type.PRE)
def _down(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    skill = getattr(obj, "MyActionSkill", None)
    arch = skill.ObjectArchetype if skill is not None else None
    if arch is not None and arch._path_name() == ARCHETYPE:
        hide(obj)
        try:
            lower_arm(obj)
        except Exception as ex:  # noqa: BLE001 - a look: never worth the skill
            _log(f"arm not lowered: {type(ex).__name__}: {ex}")
        if int(obj.Role) >= 3:
            throw(obj)                          # running out throws it, as TPS's did


def absorbed(pawn: UObject) -> float:
    return _absorbed.get(pawn._get_address(), 0.0)


HOOKS = (_absorb, _second_press, _up, _down, _made, _gone)
