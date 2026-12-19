"""Her effects in BL2: materials for her converted effect meshes (RESEARCH.md §7, "Cold as Ice's visuals").

The `skills` build converts her effect meshes from TPS's StaticMesh layout (tools/staticmesh.py), but not their materials.
TPS's are compiled for TPS's engine and cooked without their graphs, so BL2 can't draw them; the meshes load with no
material and BL2 draws its default (lit grey). Each gets two materials of ours:

- **Its own look**, compiled at runtime with BL2's material compiler (shaders.py): HLSL over TPS's own textures.
- **A stand-in** on one of BL2's always-loaded masters, used until the runtime material is compiled (it needs a player
  controller), and for good if runtime materials are off.

The Diadem (Cold as Ice's shard, in flight, on the target and on the way back): TPS's `M_FX_Diadem` is unlit and
opaque, coloured by `T_FX_Diadem_D` (a hand-painted silver frame holding cyan ice crystals), plus a reflection pattern
(`Prop_Crystal.Textures.PatternReflection_Dif`, TPS's Startup package; BL2 has it only in some maps) on the ice that
`T_FX_Diadem_Mask` marks. `DIADEM_TPS` is TPS's shader ported; where the pattern isn't loaded, `DIADEM` stands in (the
same texture, plus glints on the masked ice that move with the view angle and twinkle over time). Where the shard sits
in a wall, TPS draws `SM_FX_Diadem_WallIntersect` with its own additive glow (`DIADEM_WALL`). The stand-in until any
of them compiles is `EngineMaterials.EmissiveTexturedMaterial` with `T_FX_Diadem_D`.

Applied to the mesh components of her projectile archetypes, so every spawned shard carries it. Built once her package
is loaded (the setup) and rooted: nothing else references runtime objects, or the mask texture.
"""

from __future__ import annotations

from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ..core import shaders

DIFFUSE = "Crocus_Baroness_FX.Textures.T_FX_Diadem_D"
MASK = "Crocus_Baroness_FX.Textures.T_FX_Diadem_Mask"
DIADEM = shaders.Shader(
    name="Diadem",
    textures=(("Diffuse", DIFFUSE), ("IceMask", MASK)),
    time=True,
    usage=("bUsedWithParticleSystem",),     # also the field's mesh emitters (particles.py)
    edge_detection=False,                   # no ink outline, as on TPS's M_FX_Diadem
    code="""
float2 uv = Parameters.TexCoords[0].xy;
float3 base = tex2D(TEX(0), uv).rgb;
float ice = tex2D(TEX(1), uv).r;
float3 r = normalize(Parameters.TangentReflectionVector);
float3 cell = floor(r * 5.0 + float3(uv * 9.0, 0.0));
float seed = frac(sin(dot(cell, float3(12.9898, 78.233, 37.719))) * 43758.5453);
float glint = pow(saturate(1.0 - abs(frac(seed + Time * 0.4) - 0.5) * 6.0), 6.0);
return float4(base + ice * (0.12 + 1.5 * glint) * float3(0.8, 1.0, 1.0), 1.0);
""",
)
# TPS's own M_FX_Diadem, ported from its compiled pixel shader (tools/shadercache.py): the reflection pattern looked up
# by the view direction, plus a quarter, times the frame's colours and a brightness from how far the surface faces up,
# s^1.5 with s = 0.65 (1 + up); where the mask marks ice, the frame's colours doubled plus the pattern's green and blue
# instead. The pattern texture is TPS's (BL2 has it only in some maps); DIADEM above stands in where it's missing.
PATTERN = "Crocus_Baroness_FX.Textures.PatternReflection_Dif|Prop_Crystal.Textures.PatternReflection_Dif"   # her copy, else a map's
DIADEM_TPS = shaders.Shader(
    name="DiademTPS",
    textures=(("Pattern", PATTERN), ("Diffuse", DIFFUSE), ("IceMask", MASK)),
    usage=("bUsedWithParticleSystem",),
    world_normal=True,
    edge_detection=False,                   # TPS's has bDisableEdgeDetection: no ink outline over the crystals
    code="""
float2 uv = Parameters.TexCoords[0].xy;
float3 V = normalize(Parameters.TangentCameraVector);
float s = 0.65 * (normalize(WorldNormal).z + 1.0);
float k = s * sqrt(s);
float3 env = tex2D(TEX(0), -V.xy).rgb + 0.25;
float3 d = tex2D(TEX(1), uv).rgb;
float3 tinted = float3(2.0 * d.r, 2.0 * (env.g + d.g), 2.0 * (env.b + d.b));
return float4(min(lerp(k * env * d, tinted, tex2D(TEX(2), uv).rgb), 4.0), 1.0);
""",
)
# TPS's M_FX_Diadem_WallIntersect (where the shard sits in a wall): an additive blue-white glow, (2, 2, 4), fading out
# 50 units from the surface behind.
DIADEM_WALL = shaders.Shader(
    name="DiademWall", blend=shaders.ADDITIVE, scene_depth=True, usage=("bUsedWithParticleSystem",),
    code="""float gap = abs(Parameters.ScreenPosition.w - PreviousDepth(Parameters.ScreenPosition));
return float4(min((1.0 - saturate(gap * 0.02)) * float3(2.0, 2.0, 4.0), 4.0), 1.0);
""",
)


def diadem() -> shaders.Shader:
    """TPS's Diadem when its pattern texture is loaded, else the stand-in look."""
    return DIADEM_TPS if _find_texture(PATTERN) is not None else DIADEM


def _find_texture(path: str) -> Any:
    return shaders.find_texture(path)


EMISSIVE = "EngineMaterials.EmissiveTexturedMaterial"
# mesh -> (its runtime material, (stand-in master, {texture parameter: texture}))
MESH_MATERIALS = {
    "SM_FX_Diadem_Large": (DIADEM, (EMISSIVE, {"Texture": DIFFUSE})),
    "SM_FX_Diadem_WallIntersect": (DIADEM_WALL, (EMISSIVE, {"Texture": DIFFUSE})),
}
KEEP = (DIFFUSE, MASK)
ARCHETYPES = ("Crocus_Baroness_ActionSkill.Projectiles.",)
PACKAGE = "GD_AureliaFX"
_RF_ROOTSET = 0x4000
_stand_ins: dict[str, UObject] = {}
_pending = False          # a runtime material still to compile (no player controller yet)


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] fx: {msg}")


def _find(cls: str, path: str) -> Any:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> UObject:
    flags = int(obj.ObjectFlags)
    if not flags & _RF_ROOTSET:
        obj.ObjectFlags = flags | _RF_ROOTSET
    return obj


def _package() -> UObject:
    pkg = _find("Package", PACKAGE)
    if pkg is None:
        pkg = unrealsdk.construct_object("Package", None, PACKAGE)
    return _root(pkg)


def keep_textures() -> list[str]:
    """Root the textures her effects use right after her package loads: nothing of hers references the mask (TPS's
    material is cut), so the next garbage collection would drop it."""
    kept = []
    for path in KEEP:
        texture = _find("Texture2D", path)
        if texture is not None:
            _root(texture)
            kept.append(texture.Name)
    return kept


def stand_in_for(mesh: str) -> UObject | None:
    """The BL2-master material instance for one of her converted meshes (built once), or None if its pieces are
    missing."""
    if mesh in _stand_ins:
        return _stand_ins[mesh]
    master_path, textures = MESH_MATERIALS[mesh][1]
    master = _find("Material", master_path)
    found = {name: _find("Texture2D", path) for name, path in textures.items()}
    if master is None or any(t is None for t in found.values()):
        return None
    name = f"Mati_{mesh}"
    mic = _find("MaterialInstanceConstant", f"{PACKAGE}.{name}") or unrealsdk.construct_object(
        "MaterialInstanceConstant", _package(), name)
    mic.SetParent(master)
    for param, texture in found.items():
        mic.SetTextureParameterValue(param, _root(texture))
    _stand_ins[mesh] = _root(mic)
    return mic


def material_for(mesh: str) -> tuple[UObject | None, bool]:
    """The material for one of her converted meshes, and whether it's the final one (her own look, or the stand-in
    for good because runtime materials are off or failed)."""
    spec = MESH_MATERIALS[mesh][0]
    if spec is DIADEM:
        spec = diadem()
    own = shaders.material(spec)
    if own is not None:
        return own, True
    final = not shaders.available() or shaders.failed(spec.name)
    return stand_in_for(mesh), final


def apply() -> list[str]:
    """Give her projectile archetypes' converted meshes their materials. Idempotent; the lines say what changed."""
    global _pending  # noqa: PLW0603
    keep_textures()
    lines = []
    pending = False
    for comp in unrealsdk.find_all("StaticMeshComponent", exact=False):
        try:
            path = comp._path_name()
        except (ValueError, UnicodeDecodeError):
            continue
        if not path.startswith(ARCHETYPES) or comp.StaticMesh is None:
            continue
        mesh = comp.StaticMesh.Name
        if mesh not in MESH_MATERIALS:
            continue
        mat, final = material_for(mesh)
        pending = pending or not final
        if mat is None:
            lines.append(f"{path}: no material for {mesh} (an older build without its texture)")
            continue
        current = list(comp.Materials)
        if current and current[0] == mat:
            continue
        comp.Materials = [mat]
        lines.append(f"{path.rpartition('.')[2]}: {mesh} drawn with {mat.Name}")
    _pending = pending
    for line in lines:
        _log(line)
    return lines


@hook("WillowGame.FrontendGFxMovie:Start", Type.POST)
@hook("Engine.WorldInfo:NotifyMatchStarted", Type.POST)
def _retry(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """Runtime materials need a player controller; the setup can run before there is one."""
    if _pending:
        try:
            apply()
        except Exception as ex:  # noqa: BLE001 - looks only; never break a menu or a map start
            _log(f"not applied: {type(ex).__name__}: {ex}")


HOOKS = (_retry,)
