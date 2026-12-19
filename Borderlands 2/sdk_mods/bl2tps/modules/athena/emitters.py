"""Her particle effects' materials: the Aspis's trail, flare, burst and hologram, Zeus's Rage, Smite, Blood Rush...

Her build keeps her TPS particle systems (build.PARTICLES: 19, `FX_CO_Gladiator.Particles` and
`GD_Gladiator_Skills.Particles`) and converts their effect meshes; her graphs spawn them as TPS's did (the projectile's
own flare component, its trail, the hit burst, the shield hologram on her arm, Zeus's Rage's storm). Their TPS
materials can't load in BL2; core/particles.py gives each emitter a runtime one by the name of the TPS material it had:

- `SYSTEMS`: her systems and the TPS material of each emitter, in order (read 2026-11-27 from her package);
  `particles.OWN` where the material is BL2's own (its Startup.upk / WillowGame.upk has it): drawn as it is;
- `LOOKS`: her own materials, ported line for line from TPS's compiled shaders (tools/shadercache.py): the hologram
  (Mat_Glad_ShieldOuter), the trail (Mat_Glad_Proj_Trail and the melee trail, its instance), the shield's glow flash,
  Zeus's Rage's fireball (FX_ENV_Fire's Mat_Explosion, a copy BL2 lacks); the rest first-pass looks of the shared
  sprite materials, with her own textures;
- `INSTANCES`: TPS material instances of a master BL2 has, made here as BL2 instances with TPS's values (the glint of
  the burst and of the flying shield, Smite's flare).
"""

from __future__ import annotations

from typing import Any

import unrealsdk

from ...core import particles, shaders
from ...core.particles import MESH_USAGE, SPRITE_USAGE, Look
from . import build

FX = "FX_CO_Gladiator.Particles."
SKILLS = "GD_Gladiator_Skills.Particles."
T = "FX_CO_Gladiator.Textures."
OWN = particles.OWN
BEAM_USAGE = ("bUsedWithBeamTrails",)

# Mat_Glad_Proj_Trail (the thrown Aspis's two ribbons), additive: the screen-noise texture three times, racing down the
# ribbon at two speeds, over a shape that fades in over its first sixth and out (squared) to its tail and across it;
# a near-camera fade (FadeNearCamera: 1 here, 0 on the melee trail's instance).
_TRAIL = """float2 uv = Parameters.TexCoords[0];
float2 uv2 = Parameters.TexCoords[1];
float4 vc = Parameters.VertexColor;
float n = tex2D(TEX(0), uv2 * float2(4.0, -4.0) + float2(0.0, frac(-1.2 * Time))).g
        + tex2D(TEX(0), uv2 * 2.0 + float2(0.0, frac(-0.6 * Time))).g
        + tex2D(TEX(0), uv2 * float2(1.0, -1.0) + float2(0.0, frac(-0.6 * Time))).g;
float a = saturate(6.0 * uv.x) * (1.0 - uv.x) * (1.0 - uv.x) * saturate((1.0 - uv.y) * uv.y * 4.0);
float3 c = min((n * a + a * 0.5) * vc.rgb, 4.0);
float nearby = lerp(1.0, saturate((Parameters.ScreenPosition.w - 500.0) * 0.001), FadeNearCamera);
return float4(c * nearby * vc.a, 1.0);
"""
TRAIL = shaders.Shader(name="AthenaTrailTPS", blend=shaders.ADDITIVE, two_sided=True, time=True, usage=BEAM_USAGE,
                       coordinates=2, textures=(("Noise", "FX_Shared_Gradients.Textures.ScreenNoise_Dif"),),
                       scalars=(("FadeNearCamera", 1.0),), code=_TRAIL)
MELEE_TRAIL = shaders.Shader(name="AthenaMeleeTrailTPS", blend=shaders.ADDITIVE, two_sided=True, time=True,
                             usage=BEAM_USAGE, coordinates=2,
                             textures=(("Noise", "FX_Shared_Gradients.Textures.ScreenNoise_Dif"),),
                             scalars=(("FadeNearCamera", 0.0),), code=_TRAIL)

# Mat_Glad_ShieldOuter (the hologram on her arm, a mesh emitter), additive: a hex pattern turning (once a second the
# other way, -1 rad/s) and shimmering through two panning noises, bright at the rim (its second UV's x) and at its
# edge, flickering with the emitter's dynamic parameter (x), in TPS's red: (2, 0.07, 0.055) + x (14, 0.49, 0.385).
OUTER = shaders.Shader(
    name="AthenaShieldOuterTPS", blend=shaders.ADDITIVE, two_sided=True, time=True, usage=MESH_USAGE, coordinates=2,
    textures=(("Noise", "FX_Shared_Gradients.Textures.ScreenNoise_Dif"),
              ("Hex", "FX_Shared_Tech.Textures.Tex_Shield_Hex_Pattern_Diff")),
    vectors=(("MeshEmitterDynamicParameter", (1.0, 1.0, 1.0, 1.0)),),
    code="""float2 uv0 = Parameters.TexCoords[0];
float2 uv1 = Parameters.TexCoords[1];
float4 dyn = MeshEmitterDynamicParameter;
float n1 = tex2D(TEX(0), uv1 * 2.0 + float2(0.0, frac(-0.3 * Time))).g;
float a = (1.0 - n1) * (1.0 - n1);
float4 n2 = tex2D(TEX(0), uv1 * float2(8.0, -8.0) + a + float2(0.0, frac(-0.87 * Time)));
float2 cuv = uv0 * 2.0 - 1.0;
float s = sin(-Time), c = cos(-Time);
float2 ruv = float2(dot(float2(c, -s), cuv), dot(float2(s, c), cuv)) + 1.0 + n2.g * 0.01;
float hex = tex2D(TEX(1), ruv).g;
hex *= hex;
float e1 = 1.0 - 2.0 * uv1.x * (1.0 - n2.r);
e1 *= e1;
float edge = (abs(uv1.x) > 1e-6 ? pow(abs(uv1.x), 256.0) : 0.0) + e1 * 0.025;
float rim = abs(1.0 - uv1.x) > 1e-6 ? pow(abs(1.0 - uv1.x), 16.0) : 0.0;
float flicker = saturate(sin(Time * 50.2655));
float i = (e1 * 0.05 + flicker * dyn.x + n2.g + 0.01) * hex + rim + edge;
float3 col = dyn.x * float3(14.0, 0.49, 0.385) + float3(2.0, 0.07, 0.055);
return float4(min(i * col, 4.0), 1.0);
""")

# Mat_Glad_Shield_GlowFlash (a mesh emitter: the flash as the Aspis comes up, and Superconductor's), additive: a band
# across the mesh (its UV's v), 4v(1-v) to the 8th, in the emitter's colour.
GLOW_FLASH = shaders.Shader(
    name="AthenaGlowFlashTPS", blend=shaders.ADDITIVE, two_sided=True, usage=MESH_USAGE, mesh_color=True,
    code="""float v = Parameters.TexCoords[0].y;
float x = 4.0 * v * (1.0 - v);
float k = x * x;
k = saturate(k * k * k * k);
return float4(min(abs(x) > 1e-6 ? k * MeshColor.rgb * MeshColor.a : 0.0, 4.0), 1.0);
""")

# FX_ENV_Fire's Mat_Explosion (Zeus's Rage's fireball, an 8x4 flipbook), additive: the frame's colour times the
# particle's, weighted by its alpha texture and its own green.
FIREBALL = shaders.Shader(
    name="AthenaFireballTPS", blend=shaders.ADDITIVE, two_sided=True, usage=SPRITE_USAGE, coordinates=3,
    textures=(("Diffuse", "FX_ENV_Fire.Textures.FireBurst_Dif"), ("Alpha", "FX_ENV_Fire.Textures.FireBurst_A")),
    code="""float4 vc = Parameters.VertexColor;
float2 uv0 = Parameters.TexCoords[0];
float2 uv1 = Parameters.TexCoords[1];
float m = Parameters.TexCoords[2].x;
float a = lerp(tex2D(TEX(1), uv0).r, tex2D(TEX(1), uv1).r, m);
float3 d = lerp(tex2D(TEX(0), uv0).rgb, tex2D(TEX(0), uv1).rgb, m);
return float4(min(d * vc.rgb, 4.0) * a * d.g * vc.a, 1.0);
""")

# First-pass ribbons and beams (their materials need the beam usage): a texture's red in the particle's colour.
def _beam(name: str, texture: str, boost: float) -> shaders.Shader:
    return shaders.Shader(name=name, blend=shaders.ADDITIVE, two_sided=True, usage=BEAM_USAGE,
                          textures=(("Tex0", texture),),
                          code=f"""float4 vc = Parameters.VertexColor;
float4 t = tex2D(TEX(0), Parameters.TexCoords[0]);
return float4(min(t.rgb * t.a * vc.rgb * vc.a * {boost:.2f}, 4.0), 1.0);
""")


BLOOD_TRAIL = _beam("AthenaBloodTrail", "FX_CO_ColZ.Textures.T_WeaponTrail", 1.5)
HEAL_BEAM = _beam("AthenaHealBeam", T + "Glad_ShieldHeal_Comp", 1.5)

# First-pass meshes: Superconductor's charge (its gradient through cloudy noise) and Vanguard's sphere (its gradient up
# the sphere through streaks), in the emitter's colour.
CHARGE = shaders.Shader(
    name="AthenaSuperconductorCharge", blend=shaders.ADDITIVE, two_sided=True, time=True, usage=MESH_USAGE,
    mesh_color=True, textures=(("Clouds", "FX_Shared_Mesh_px.Textures.Clouds64"),
                               ("Gradient", T + "T_SuperConductorGradient")),
    code="""float2 uv = Parameters.TexCoords[0];
float n = tex2D(TEX(0), uv * 2.0 + float2(0.0, frac(-0.5 * Time))).r;
float3 g = tex2D(TEX(1), float2(saturate(uv.y * n * 1.5), 0.5)).rgb;
return float4(min(g * n * MeshColor.rgb * MeshColor.a * 2.0, 4.0), 1.0);
""")
VANGUARD = shaders.Shader(
    name="AthenaVanguardSphere", blend=shaders.ADDITIVE, two_sided=True, time=True, usage=MESH_USAGE,
    textures=(("Noise", "FX_CO_Env_InnerCore.Textures.SmoothNoise_Small"),
              ("Streaks", "FX_CO_Env_InnerCore.Textures.VerticalStreaks"),
              ("Gradient", T + "T_VangaurdGradient")),
    code="""float2 uv = Parameters.TexCoords[0];
float n = tex2D(TEX(0), uv + float2(frac(0.069 * Time), frac(0.04 * Time))).r;
float s = tex2D(TEX(1), uv + float2(0.0, frac(Time))).r;
float3 g = tex2D(TEX(2), float2(saturate(uv.y + n * 0.2), 0.5)).rgb;
return float4(min(g * (0.25 + s * n), 4.0), 1.0);
""")

RING = T + "T_FX_GladShield_ElementalRing"
LOOKS: dict[str, Look | None] = {
    "Mat_Glad_Proj_Trail": Look(TRAIL),
    "Mati_Glad_Melee_Trail": Look(MELEE_TRAIL),
    "Mat_Glad_ShieldOuter": Look(OUTER),
    "Mat_Glad_ShieldOuter_Consoles": None,            # the consoles' copy of the hologram: TPS on PC draws the other
    "Mat_Glad_Shield_GlowFlash": Look(GLOW_FLASH),
    "Mati_Glad_ShieldGlowSpot": particles.add(0, 1.5, textures={"Tex0": "FX_ENV_LensFlare.Textures.Lensflare9"}),
    "Mati_PWR_Loader_Spinning_Blades": particles.tran(0, textures={"Tex0": "FX_CREA_EXPLoader.Textures.Tex_PWR_Loader_Spinning_Blade_Dif"}),
    "Mat_Explosion": Look(FIREBALL),
    # Prismatic Aegis's elemental rings on the Aspis
    "M_FX_Glad_Shield_Corrosive": particles.add(0, 1.5, textures={"Tex0": RING}, tint=(0.4, 1.6, 0.2)),
    "M_FX_Shield_Ice_Sprite": particles.add(0, 1.5, textures={"Tex0": RING}, tint=(0.6, 1.0, 1.6)),
    "M_FX_Glad_Shield_Fire": particles.add(0, 1.5, textures={"Tex0": RING}, tint=(1.8, 0.6, 0.15)),
    "M_FX_Shield_Shock": particles.add(0, 1.5, textures={"Tex0": RING}, tint=(0.4, 0.8, 2.0)),
    "Mat_Glad_ShieldHeal": Look(HEAL_BEAM),
    "Mat_SuperconductorChargeup": Look(CHARGE),
    "Mat_VanguardActive": Look(VANGUARD),
    "Mat_BloodRushTrail": Look(BLOOD_TRAIL),
    "Mat_BloodRushStreaks": particles.add(0, 1.2, textures={"Tex0": "FX_CO_Env_InnerCore.Textures.SmoothNoise_Small"},
                                          tint=(1.6, 0.1, 0.08)),
    "Mat_GladiatorBloodRushVFX": None,                # Blood Rush's screen tint: bloodrush.py's own
    "Mat_FacingFire": particles.add(0, 1.5, textures={"Tex0": "FX_Shared_Fire.Textures.Tex_Fire_Flipbook_03"}),
    "Mat_ThrowerFlame": None,                         # Smite's flame cone: its mesh (FX_BOSS_FinalBoss) isn't carried
    "Mat_LargeDustCloud": particles.tran(0, textures={"Tex0": "FX_Shared_Smoke.Textures.GenericSmoke1_Dif"},
                                         fade=48.0, tint=(0.55, 0.5, 0.45)),
    "Mati_Shared_PlayerSlamDistort": None,            # a refraction BL2's translucency can't do here
}

SYSTEMS: dict[str, tuple[str, ...]] = {
    FX + "Part_BloodRushVFX": ("Mat_BloodRushTrail", "Mat_BloodRushStreaks"),
    FX + "Part_BloodRushVFXScreen": ("Mat_GladiatorBloodRushVFX", "Mat_GladiatorBloodRushVFX"),
    FX + "Part_Glad_Melee_Trail": ("Mati_Glad_Melee_Trail", "Mati_Glad_Melee_Trail"),
    FX + "Part_Glad_Shield_Explosion": (OWN, OWN, OWN, OWN, "Mati_Laser_Default_ImpactBlast", OWN, OWN, OWN,
                                         "Mati_PWR_Loader_Spinning_Blades"),
    FX + "Part_Glad_Shield_GlowFlash": ("Mat_Glad_Shield_GlowFlash", "Mati_Glad_ShieldGlowSpot"),
    FX + "Part_Glad_Shield_Proj": (OWN, OWN),
    FX + "Part_Glad_Shield_Trail": ("Mat_Glad_Proj_Trail", "Mat_Glad_Proj_Trail"),
    FX + "Part_Glad_ShieldHeal": ("Mat_Glad_ShieldHeal",),
    FX + "Part_Glad_ShieldOuter": ("Mat_Glad_ShieldOuter", "Mat_Glad_ShieldOuter_Consoles"),
    FX + "Part_Glad_ShieldOuter_3rd": ("Mat_Glad_ShieldOuter", "Mat_Glad_ShieldOuter_Consoles"),
    FX + "Part_Glad_SlamSuck": ("Mati_Shared_PlayerSlamDistort", OWN, "Mat_LargeDustCloud"),
    FX + "Part_SuperConductorBeam": (OWN, OWN),
    FX + "Part_SuperConductorCharge": ("Mat_SuperconductorChargeup", "Mat_Glad_Shield_GlowFlash"),
    FX + "Part_VanguardSphere": ("Mat_VanguardActive",),
    FX + "PS_Glad_Shield_Elemental_1stPerson": ("M_FX_Glad_Shield_Corrosive", "M_FX_Shield_Ice_Sprite",
                                                "M_FX_Glad_Shield_Fire", "M_FX_Shield_Shock"),
    FX + "PS_Glad_Shield_Elemental_3rdPerson": ("M_FX_Glad_Shield_Corrosive", "M_FX_Shield_Ice_Sprite",
                                                "M_FX_Glad_Shield_Fire", "M_FX_Shield_Shock"),
    SKILLS + "Part_Overload_Fire": (OWN,) * 6,
    SKILLS + "Part_Smite": (OWN,) * 6 + ("Mat_FacingFire", OWN, "Mat_ThrowerFlame"),
    SKILLS + "Part_ZuesRage": ("Mat_Explosion",) + (OWN,) * 10,
}

# TPS instances of a master BL2 has: (system, emitter) -> (BL2 master, scalars, textures). Their TPS copies are cut, so
# these emitters would draw with the engine's default; each gets a BL2 instance with TPS's values instead.
GLINT = ("FX_Shared_Materials.Materials.Math_Based_Spark_Mat", {"Size": 4.1, "DepthBiasValue": -32.0}, {})
INSTANCES: dict[tuple[str, int], tuple[str, dict[str, float], dict[str, str]]] = {
    (FX + "Part_Glad_Shield_Explosion", 0): GLINT,
    (FX + "Part_Glad_Shield_Proj", 1): GLINT,
    (SKILLS + "Part_Smite", 7): ("FX_ENV_LensFlare.MasterMaterial.Mat_LensFlair_Simple", {"sw_DepthBias_Rate": -50.0},
                                 {"Texture_Name": "FX_Shared_Lighting.Textures.Round_LensFlare_Dif"}),
}
# what her looks draw with and her package carries (build.py roots them; particles.keep_textures keeps them loaded)
TEXTURES = build.FX_TEXTURES
_RF_ROOTSET = 0x4000
_made: dict[str, Any] = {}

particles.LOOKS.update(LOOKS)
particles.EMITTERS.update(SYSTEMS)


def _find(cls: str, path: str) -> Any:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _instance(key: tuple[str, int], master: str, scalars: dict[str, float], textures: dict[str, str]) -> Any:
    name = f"Mati_Athena_{key[0].rsplit('.', 1)[-1]}_{key[1]}"
    if name in _made:
        return _made[name]
    parent = _find("MaterialInterface", master)
    if parent is None:
        return None
    mic = unrealsdk.construct_object("MaterialInstanceConstant", parent.Outer, name)
    mic.ObjectFlags |= _RF_ROOTSET
    mic.SetParent(parent)
    for param, value in scalars.items():
        mic.SetScalarParameterValue(param, value)
    for param, path in textures.items():
        texture = _find("Texture2D", path)
        if texture is not None:
            mic.SetTextureParameterValue(param, texture)
    _made[name] = mic
    return mic


def dress() -> list[str]:
    """The emitters drawn with a BL2 instance (INSTANCES); idempotent."""
    lines = []
    for key, (master, scalars, textures) in INSTANCES.items():
        system = _find("ParticleSystem", key[0])
        if system is None or key[1] >= len(system.Emitters) or system.Emitters[key[1]] is None:
            continue
        mic = _instance(key, master, scalars, textures)
        if mic is None:
            continue
        for lod in system.Emitters[key[1]].LODLevels:
            if lod is not None and lod.RequiredModule is not None and lod.RequiredModule.Material != mic:
                lod.RequiredModule.Material = mic
                lines.append(f"{key[0]}[{key[1]}]: {mic.Name}")
    return lines
