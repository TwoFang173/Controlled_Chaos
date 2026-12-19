"""Her particle effects' materials (RESEARCH.md §7, "Her particles"): what the shared library doesn't have.

The `skills` build keeps her particle systems: 20 of `Crocus_Baroness_FX.Particles`, all but Custom Loads' screen
wheel, which customloads.py draws itself. Her skills' graphs spawn them. core/particles.py gives every emitter its
material, by the name of the TPS material it had, and compiles the materials. This module brings what is hers:
- `SYSTEMS`: her systems, and the TPS material of each of their emitters, in order (read with tools/fxscan.py);
- `LOOKS`: how her own materials are drawn (the shared effects' materials she borrows are the library's). The dome
  (TPS's, ported), the Contract's scroll, the Diadem's field (fx.diadem()), Save the Queen's mark and Winter's Fury's
  beams have small materials of their own;
- the Contract's two effects carry one emitter per language, named `Contract_<language>` (TPS's language picks one;
  nothing in the data says how): only the emitter for BL2's language is kept on, with that language's scroll art.
"""

from __future__ import annotations

from ...core import particles, shaders, tpsports
from ...core.particles import MESH_USAGE, Look
from . import fx

FXP = "Crocus_Baroness_FX.Particles."
T = "Crocus_Baroness_FX.Textures."

# Whiteout's dome, TPS's own shader ported (its compiled pixel shader, read with tools/shadercache.py): the frost
# texture, tiled 3x and panning, shown only where the dome is just in front of something (a glowing line where it meets
# the ground) and mostly where it faces the camera. The signed facing and the abs() of the products are TPS's: inside
# the dome, where she stands, its walls face away and glow in a taller band. Matched against TPS in the same room,
# outside and inside (dev/fxcompare.py, 2026-10-02).
DOME = shaders.Shader(
    name="Dome", blend=shaders.ADDITIVE, two_sided=True, time=True, usage=MESH_USAGE, scene_depth=True,
    textures=(("Ice", tpsports.carried("FX_CO_Gladiator.Textures.T_FX_GladShield_Ice")),),
    code="""float f = normalize(Parameters.TangentCameraVector).z;
float3 ice = min(tex2D(TEX(0), Parameters.TexCoords[0] * 3.0 + float2(frac(Time), 0.0)).rgb, 4.0);
float gap = Parameters.ScreenPosition.w - PreviousDepth(Parameters.ScreenPosition);
float glow = saturate(2.0 * saturate(abs(gap * lerp(0.001, 0.05, f)))) * (1.0 - saturate(abs(gap * lerp(0.005, 0.02, f))));
return float4(ice * glow * saturate(2.0 * pow(abs(f), 6.0)), 1.0);
""",
)

# The Contract's scroll (a mesh emitter), TPS's M_FX_Crocus_Contract ported: its language's art, lit by how far it
# faces up, revealed from one height to another as the particle's colour (red) runs over its life: a lookup texture
# times the height above the scroll's centre against a threshold that sweeps across its radius, frayed by a panning
# dissolve noise, with a blue edge where it's being revealed. Masked at TPS's clip value (a third).
CONTRACT = shaders.Shader(
    name="ContractTPS", blend=shaders.MASKED, mesh_color=True, usage=MESH_USAGE, time=True,
    world_normal=True, world_position=True, object_bounds=True,
    textures=(("Emissive", T + "T_FX_Crocus_Contract_D"), ("Lut", "FX_CharacterAbilities.Textures.FastTravel_Enter_LUT"),
              ("Mask", T + "T_FX_Crocus_Contract_M"), ("Dissolve", "FX_CharacterAbilities.Textures.Re_Rez_Dissolve_4")),
    code="""float2 uv = Parameters.TexCoords[0];
float s = 0.65 * (normalize(WorldNormal).z + 1.0);
float k = s * sqrt(s);
float d = -tex2D(TEX(1), uv).r * (WorldPos.z - ObjPos.z) + (frac(-0.2 * MeshColor.r) * 2.0 - 1.0) * ObjRadius * 0.5;
float e = saturate(d + 1.0);
float n = abs(tex2D(TEX(3), uv + frac(0.02 * Time)).r);
float lg = n >= 1e-6 ? log2(n) : -19.9315681;
float mask = tex2D(TEX(2), uv).r * (1.0 - saturate(d)) * exp2(e * lg);
return float4(min(k * tex2D(TEX(0), uv).rgb + e * float3(0.0, 1.0, 4.0), 4.0), mask);
""",
)

# Save the Queen's mark, TPS's M_FX_SaveTheQueen ported (a mesh emitter): its texture's green in the emitter's colour,
# its red the opacity, bobbing by 0.07 sin 2πt like Excellent Shot's marker (TPS's signed "Periodic", see tpsports).
QUEEN = shaders.Shader(
    name="SaveTheQueenTPS", blend=shaders.TRANSLUCENT, mesh_color=True, usage=MESH_USAGE, time=True,
    textures=(("Mark", T + "T_FX_SaveTheQueen_C"),),
    code="""float4 t = tex2D(TEX(0), Parameters.TexCoords[0] + float2(0.0, 0.07 * sin(6.28319 * Time)));
return float4(min(t.g * MeshColor.rgb, 4.0), t.r * MeshColor.a);
""",
)

# Winter's Fury's beams, TPS's M_FX_Crocus_FuryBeam ported: the snow panner twice (half and full scale) racing along
# the beam, doubled over the particle's colour; its opacity is the panner's red shaped across the beam ((1-v)^2 v^2,
# times 10), fading 129 units from what's behind.
BEAM = shaders.Shader(
    name="FuryBeamTPS", blend=shaders.TRANSLUCENT, two_sided=True, time=True, scene_depth=True,
    usage=("bUsedWithBeamTrails",),
    textures=(("Panner", tpsports.carried("FX_ENV_Weather.Textures.Snow_Panner_Dif")),),
    code="""float4 vc = Parameters.VertexColor;
float2 uv = Parameters.TexCoords[0];
float race = frac(-0.8 * Time) + 0.15;
float3 s = tex2D(TEX(0), float2(uv.x * 0.5 + race, uv.y * 0.5)).rgb
         + tex2D(TEX(0), float2(uv.x + race, uv.y + frac(-0.05 * Time))).rgb;
float across = (1.0 - uv.y) * (1.0 - uv.y) * uv.y * uv.y;
float gap = PreviousDepth(Parameters.ScreenPosition) - Parameters.ScreenPosition.w;
return float4(min(s * 2.0 + vc.rgb, 4.0), saturate(saturate(gap * 0.00775194) * 2.0 * s.r * across * 10.0) * vc.a);
""",
)

# her own TPS materials -> their looks (None: the emitter stays off)
LOOKS: dict[str, Look | None] = {
    "M_FX_IceSparkles": particles.add(0, 3.0, textures={"Tex0": tpsports.carried("FX_Shared_Dirt.Textures.Tex_Dustmotes2")}),
    "M_FX_Crocus_Snowflakes": particles.add(1, 2.0, tint=(0.8, 0.93, 1.0)),
    "M_FX_Crocus_LetItGo_Radius": Look(DOME),
    "M_FX_Diadem": Look(fx.DIADEM, choose=fx.diadem),      # TPS's own where its pattern is loaded
    "M_FX_Crocus_FuryBeam": Look(BEAM),
    "M_FX_Crocus_Contract": Look(CONTRACT, language_art=("Emissive", T + "T_FX_Crocus_Contract_D_{}")),
    "M_FX_Crocus_HeyMadamNiceShot": particles.tran(1, textures={"Tex0": T + "T_FX_HeyMadamNiceShot"}),
    "MI_FX_Crocus_Master": particles.tran(3, textures={"Tex0": T + "T_FX_Master_E", "Tex1": T + "T_FX_Crocus_Contract_Screen_M"}),
    "MI_FX_Crocus_Servant": particles.tran(3, textures={"Tex0": T + "T_FX_Servant_E", "Tex1": T + "T_FX_Crocus_Contract_Screen_M"}),
    "M_FX_SaveTheQueen": Look(QUEEN),
}
# her particle systems (in her FX package) -> the TPS material of each of their emitters, in order (tools/fxscan.py)
SYSTEMS: dict[str, tuple[str, ...]] = {
    "PS_Crocus_Avalanche": ("Mat_IceP_Snow", "M_FX_IceSparkles", "M_FX_Crocus_Snowflakes", "M_FX_Crocus_Snowflakes"),
    "PS_Crocus_BackhandToRemember": ("Mati_Explosive_Spikes", "Mat_Emp_Trans", "Mat_IceP_Snow", "M_FX_IceSparkles",
                                     "Mat_AcidSprayGoop", "Mat_ExplosionFlashModulate", "Mat_IceChunk2",
                                     "M_FX_Crocus_Snowflakes", "M_FX_Crocus_Snowflakes"),
    "PS_Crocus_ChinUp_Screen": ("Mat_TransfusionOrb_Suck",),
    "PS_Crocus_Cryo_Singularity": ("Mat_IceP_Snow_SubUV2x2_01", "Mat_IceP_Snow_SubUV2x2_01", "M_FX_IceSparkles",
                                   "M_FX_Crocus_Snowflakes"),
    "PS_Crocus_IndenturedServitude": ("M_FX_Crocus_Contract",) * 7,
    "PS_Crocus_LetItGo_Radius": ("M_FX_Crocus_LetItGo_Radius",),
    "PS_Crocus_LetItGo_Screen": ("Mat_GreySmoke", "Mati_Snow_Flakes", "Mat_Snow_Screen_Dissipate",
                                 "Mat_Snow_Screen_Dissipate", "Mat_Snow_Screen_Dissipate", "Mat_Snow_Screen_Dissipate"),
    "PS_Crocus_LetItGo_ThirdPerson": ("Mati_Snow_Flakes", "Mat_IceP_Snow", "Mat_CloudsA", "Mat_CloudsA"),
    "PS_Crocus_WintersFury": ("M_FX_Crocus_FuryBeam",) * 4 + ("M_FX_IceSparkles", "Mat_IceP_Snow_SubUV2x2_01",
                                                              "M_FX_Crocus_Snowflakes", "Mat_ExplosionFlashModulate",
                                                              "Mat_Distortion_Wash"),
    "PS_Crocus_YouFirst_ThirdPerson_Gainer": ("Mat_Hologram_Flare", "Mat_Explosion_Flash_Add_Procedural",
                                              "Mat_Assassin_Dash_Impact_Flash"),
    "PS_Crocus_YouFirst_ThirdPerson_Sufferer": ("Mat_Hologram_Flare", "Mat_Explosion_Flash_Add_Procedural",
                                                "Mat_Assassin_Dash_Impact_Flash"),
    "PS_Diadem_Impact": ("M_FX_Diadem", "M_FX_Diadem", "M_FX_IceSparkles"),
    "PS_Diadem_Trail": ("Mat_IceP_Snow", "M_FX_Crocus_Snowflakes"),
    "PS_ExcellentShotMadam_Marked": ("M_FX_Crocus_HeyMadamNiceShot",),
    "PS_Frostbite": ("M_FX_Diadem", "M_FX_Diadem"),
    "PS_Frostbite_End": ("M_FX_Diadem",),
    "PS_IndentServ_ActivatedMaster_Screen": ("MI_FX_Crocus_Master",) * 7,
    "PS_IndentServ_ActivatedServant_Screen": ("MI_FX_Crocus_Servant",) * 7,
    "PS_MagicBullet_Nova": ("Mat_Ring_MH_NonMesh", "Mat_Distortion_Multiring_Trans", "Mat_Lens_Flare_PD",
                            "Mat_SirenGlowMOD", "Mat_TransfusionOrb_Suck"),
    "PS_SaveTheQueen_Marked": ("M_FX_SaveTheQueen", "M_FX_SaveTheQueen"),
}
LANGUAGE_EMITTER = "Contract_"        # the Contract's per-language emitters: Contract_Eng, Contract_DEU, ...

particles.LOOKS.update(LOOKS)
particles.EMITTERS.update({FXP + name: emitters for name, emitters in SYSTEMS.items()})
if LANGUAGE_EMITTER not in particles.LANGUAGE_EMITTERS:
    particles.LANGUAGE_EMITTERS.append(LANGUAGE_EMITTER)
