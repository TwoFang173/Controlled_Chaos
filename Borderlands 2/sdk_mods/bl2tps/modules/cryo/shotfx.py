"""TPS's cryo shot effects on her cryo guns: muzzle flashes, bullet tracer, rocket trail, first-person barrel glow.

Folded in from Pherdee's Cryo Shot FX add-on (bl2-cryo-fx), which built on the mod's own convert tools and particle
library; RESEARCH.md §6.107. Her cryo guns otherwise fire with BL2's plain muzzle flash and tracer and no barrel glow
(guns.build leaves `FirstPersonParticle = None`, "TPS's ice glow isn't converted yet"). TPS's own particle systems are
carried into GD_BL2TPS_IceFX_SF now (tools/icefx.py). Here, at each map:
- a cryo entry (a copy of an element's, its test turned to `WeaponDamage_Is_Ice`) is added to BL2's muzzle-flash,
  tracer and rocket-trail lists, the same way `guns.patch_explosions` adds one to the explosion lists;
- each cryo gun part gets a first-person glow component of its own, its template TPS's `Part_Ice_Elemental_<type>`.
The cryo bullet impact is TPS's own too now (`guns.dress_ice_impact` points her `Bullet_Ice` at `Part_Ice_ImpactFX`).
The systems' TPS-only materials are drawn at run time by core/particles.py, stand-ins like her other ice effects.
"""

from __future__ import annotations

import copy
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ...core import maps, particles
from . import attributes, guns

FX = "BL2TPS_IceFX.Particles."
OWN = particles.OWN
_RF_ROOTSET = 0x4000

# BL2's per-gun-type muzzle-flash list -> the carried cryo flash for it
MUZZLE_FLASHES = {
    "GD_Weap_AssaultRifle.Effects.AR_Default_MuzzleFlashes": "Part_Assault_MuzzleFlash_Ice",
    "GD_Weap_Launchers.Effects.L_Default_MuzzleFlashes": "Part_RL_MuzzleFlash_Ice",
    "GD_Weap_Pistol.Effects.Pistol_Default_MuzzleFlashes": "Part_Pistol_MuzzleFlash_Ice",
    "GD_Weap_Shotgun.Effects.SG_Default_MuzzleFlashes": "Part_SG_MuzzleFlash_Ice",
    "GD_Weap_SMG.Effects.SMG_Default_MuzzleFlashes": "Part_SMG_MuzzleFlash_Ice",
    "GD_Weap_SniperRifles.Effects.SR_Default_MuzzleFlashes": "Part_SR_MuzzleFlash_Ice",
}
TRAILS = {
    "GD_Weap_Shared_Effects.Default_Tracers": "Part_Wep_Tracer_Ice",
    "GD_Weap_Shared_Effects.Default_Elemental_Rocket_Trails": "Part_InFlight_Ice",
}
# cryo gun type (a guns.TYPES key) -> its first-person barrel glow (TPS has none for launchers, so no "RL")
GLOWS = {"Pistol": "Part_Ice_Elemental_Pistol", "SMG": "Part_Ice_Elemental_SMG", "AR": "Part_Ice_Elemental_AR",
         "Shotgun": "Part_Ice_Elemental_SG", "SR": "Part_Ice_Elemental_Sniper"}
# a list entry whose test an ice entry can be a copy of (turned to ice), best first
TEMPLATES = ("WeaponDamage_Is_Amp", "WeaponDamage_Is_Shock")
# an emitter whose TPS material has no BL2 twin to import and no look to draw: BL2's own material in its place
BORROWED = {FX + "Part_Ice_Trail_Fast": {1: "FX_WEP_Trails.Materials.Instances.Default.Mati_Default_Bullet_Trail"}}

_said: set[str] = set()

# The carried systems' emitters -> the TPS material of each (OWN: BL2's own, imported with the package; read from TPS's
# files with fxscan, Pherdee's Cryo Shot FX). core/particles.py draws the named materials; the three new ones
# (Mat_Shared_SpotAdditive, Material_Default_MuzzleFlashSide, Mat_BlowingSnow) are added to its LOOKS. The impact's
# emitters are listed so its materials draw when guns.dress_ice_impact wires it onto her Bullet_Ice.
particles.EMITTERS.update({
    FX + "Part_Assault_MuzzleFlash_Ice": (OWN, OWN, OWN, OWN, OWN, OWN, OWN),
    FX + "Part_Pistol_MuzzleFlash_Ice": (OWN, "Mat_IceSpecs", "Mat_Shared_SpotAdditive",
                                         "Material_Default_MuzzleFlashSide", "Material_Default_MuzzleFlashSide",
                                         "Mat_SimpleSnow", "Mat_IceSpecs", "Mat_IceSpecs"),
    FX + "Part_RL_MuzzleFlash_Ice": (OWN, OWN, OWN, OWN, OWN, OWN, OWN),
    FX + "Part_SG_MuzzleFlash_Ice": (OWN, OWN, "Mat_IceSpecs", "Mat_Shared_SpotAdditive",
                                     "Material_Default_MuzzleFlashSide", "Material_Default_MuzzleFlashSide",
                                     "Mat_SimpleSnow", "Mat_SimpleSnow", "Mat_IceSpecs", "Mat_IceSpecs"),
    FX + "Part_SMG_MuzzleFlash_Ice": (OWN, OWN, "Mat_IceSpecs", "Mat_Shared_SpotAdditive",
                                      "Material_Default_MuzzleFlashSide", "Material_Default_MuzzleFlashSide",
                                      "Mat_SimpleSnow", "Mat_IceSpecs", "Mat_IceSpecs"),
    FX + "Part_SR_MuzzleFlash_Ice": (OWN, OWN, "Mat_IceSpecs", "Mat_Shared_SpotAdditive",
                                     "Material_Default_MuzzleFlashSide", "Material_Default_MuzzleFlashSide",
                                     "Mat_SimpleSnow", "Mat_IceSpecs", "Mat_IceSpecs"),
    FX + "Part_Ice_Elemental_AR": (OWN, OWN, OWN, OWN, OWN),
    FX + "Part_Ice_Elemental_Pistol": (OWN, OWN, OWN),
    FX + "Part_Ice_Elemental_SG": (OWN, OWN, OWN, OWN),
    FX + "Part_Ice_Elemental_SMG": (OWN, OWN, OWN),
    FX + "Part_Ice_Elemental_Sniper": (OWN, OWN, OWN),
    FX + "Part_Wep_Tracer_Ice": (OWN, OWN, OWN),
    FX + "Part_Ice_Trail_Fast": ("Mat_IceChunk2", OWN),
    FX + "Part_InFlight_Ice": (OWN, OWN),
    FX + "Part_Ice_ImpactFX": (OWN, "Mat_SimpleSnow", "Mat_SimpleSnow", "Mat_BlowingSnow",
                               "Mat_IceChunk2", "Mat_IceChunk2", "Mat_IceSpecs"),
})


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] cryo shot fx: {msg}")


def _once(key: str, msg: str) -> None:
    if key not in _said:
        _said.add(key)
        _log(msg)


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _system(name: str) -> UObject | None:
    return _find("ParticleSystem", FX + name)


def _root(obj: UObject) -> None:
    obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET


def _asks(entry: Any) -> str | None:
    """The weapon-damage attribute a list entry tests (None for the untested last entry)."""
    evaluator = entry.Expression
    attribute = evaluator.Expression.AttributeOperand1 if evaluator is not None else None
    return attribute.Name if attribute is not None else None


def _borrow() -> None:
    """Lend a BL2 material to an emitter whose TPS one is neither imported nor drawn (the fast trail's streak)."""
    for path, by_emitter in BORROWED.items():
        system = _find("ParticleSystem", path)
        for index, material_path in by_emitter.items():
            material = _find("MaterialInstanceConstant", material_path) or _find("Material", material_path)
            if system is None or material is None or index >= len(system.Emitters):
                continue
            for lod in system.Emitters[index].LODLevels:
                if lod is not None and lod.RequiredModule is not None:
                    lod.RequiredModule.Material = material


# ------------------------------------------------------------------------------------------------- lists
def _patch_list(path: str, system_name: str, is_ice: UObject) -> str:
    coll = _find("EffectCollectionDefinition", path)
    system = _system(system_name)
    if coll is None or system is None:
        return "not loaded"
    entries = [copy.copy(e) for e in coll.ParticleEffects]
    asked = [_asks(e) for e in entries]
    if is_ice.Name in asked:
        return "has cryo"
    source = next((asked.index(name) for name in TEMPLATES if name in asked), None)
    if source is None:
        return "no element entry to copy"
    template = entries[source]
    evaluator = unrealsdk.construct_object(template.Expression.Class, coll, "AttributeExpressionEvaluator_Ice", 0,
                                           template.Expression)
    _root(evaluator)
    expression = copy.copy(evaluator.Expression)
    expression.AttributeOperand1 = is_ice
    evaluator.Expression = expression
    entry = copy.copy(template)
    entry.Expression = evaluator
    entry.ParticleEffect = system
    last = len(entries) - 1 if asked and asked[-1] is None else len(entries)   # ahead of the untested entry
    coll.ParticleEffects = [*entries[:last], entry, *entries[last:]]
    return "added"


def patch_lists() -> list[str]:
    is_ice = attributes.ensure_attributes()[attributes.WEAPON_IS_ICE]
    out = []
    for path, name in {**MUZZLE_FLASHES, **TRAILS}.items():
        try:
            out.append(f"{path.rpartition('.')[2]}: {_patch_list(path, name, is_ice)}")
        except Exception as ex:  # noqa: BLE001 - one list never stops the others
            out.append(f"{path.rpartition('.')[2]}: failed ({type(ex).__name__}: {ex})")
    return out


# ------------------------------------------------------------------------------------------------- glow
def dress_glow() -> list[str]:
    """Each cryo part's first-person barrel glow: a component of its own (made like shock's, with TPS's ice glow as
    template). Idempotent; the cryo parts are guns.build's (before a save is read), not made here."""
    parts = dict(guns._parts)
    if not parts:
        return []
    twins = {mine.Name: shock for mine, shock in guns._copies}       # cryo part -> the shock part it copies
    # some shock parts carry no glow component to read, so every part is made from the first one found
    sample = next((c for c in (twins[p.Name].FirstPersonParticle for p in parts.values() if p.Name in twins)
                   if c is not None), None)
    if sample is None:
        return []
    out = []
    for kind, part in parts.items():
        system = _system(GLOWS[kind]) if kind in GLOWS else None
        if system is None:
            continue
        current = part.FirstPersonParticle
        if current is not None and current.Template == system:
            continue
        component = unrealsdk.construct_object(sample.Class, part, "FirstPersonParticle_Cryo", 0, sample)
        _root(component)
        component.Template = system
        part.FirstPersonParticle = component
        out.append(f"{kind}: glow set")
    return out


def register() -> None:
    """At each map start: patch whatever muzzle-flash, tracer and rocket-trail lists are loaded, and give the cryo
    parts their glow. Each step on its own; everything idempotent."""
    if _system("Part_Wep_Tracer_Ice") is None:
        _once("nopackage", "shot FX systems not loaded (GD_BL2TPS_IceFX_SF is older than this version, or a restart is "
                           "pending after a rebuild)")
        return
    _borrow()
    for label, step in (("lists", patch_lists), ("glow", dress_glow)):
        try:
            for line in step():
                _once(f"{label}:{line}", f"{label}: {line}")
        except Exception as ex:  # noqa: BLE001 - looks; never block the rest
            _once(f"{label}-error", f"{label} not applied: {type(ex).__name__}: {ex}")


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    register()


HOOKS = (_on_new_map,)
