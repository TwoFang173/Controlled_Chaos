"""His particle effects' materials (the same machinery as Athena's, athena/emitters.py).

His build keeps his TPS-only particle systems (build.PARTICLES: `FX_CO_Prototype.Particles` and its `_Px` twins, 37):
Start with a Bang's nova, the VaultHunter.EXE screens and activation, the rainbow nova, Clap-in-the-Box's bomb on the
screen, the cannons, the Blightbot's summoning. His copies of effects BL2 has under the same path stay cut. Here each
emitter gets its material: BL2's own where its Startup/WillowGame has it (`OWN`); for his TPS materials a first-pass
look of the shared sprite materials with the texture TPS's instance draws (read from his package, 2026-11-27), and his
screen overlays (TPS's M_FX_Prototype_Rubber_Screen and its instances: a mesh in front of the eye showing a prop's own
texture) a small mesh material with that texture. Emitters whose looks aren't made stay off.
"""

from __future__ import annotations

from ...core import particles, shaders
from ...core.particles import MESH_USAGE, Look
from . import build

FX = "FX_CO_Prototype.Particles."
PX = "FX_CO_Prototype_Px.Particles."
T = "FX_CO_Prototype.Textures."
P = "Prop_Co_FragtrapAttach.Textures."
OWN = particles.OWN


def _overlay(name: str, texture: str) -> shaders.Shader:
    """A screen prop mesh (TPS's M_FX_Prototype_Rubber_Screen family: the bomb in his hand, the cannons, the glove):
    TPS draws it opaque (masked), its texture lit through a normal map, revealed through a dissolve as it comes. Here
    its texture with a facing shade, shown whole for the effect's life (the dissolve isn't ported)."""
    return shaders.Shader(name=name, blend=shaders.MASKED, two_sided=True, usage=MESH_USAGE, mesh_color=True,
                          textures=(("Tex0", texture),),
                          code="""float3 d = tex2D(TEX(0), Parameters.TexCoords[0]).rgb;
float facing = saturate(abs(normalize(Parameters.TangentCameraVector).z));
return float4(d * (0.55 + 0.45 * facing), 1.0);
""")


def add(texture: str, boost: float = 1.5, **kw) -> Look:
    return particles.add(0, boost, textures={"Tex0": texture}, **kw)


def tran(texture: str, boost: float = 1.0, **kw) -> Look:
    return particles.tran(0, boost, textures={"Tex0": texture}, **kw)


LOOKS: dict[str, Look | None] = {
    "M_FX_EXE_1_0": add(T + "T_FX_1_0_C"),                                       # the EXE's ones and zeroes
    "MI_FX_BangFlash": add("FX_Shared_Water.Textures.T_Pyro_Attacks_GP_01"),      # Start with a Bang's flash
    "Mat_Blast_1_SubUV": add("FX_Shared_Explosions.Textures.Tex_Roiling_Blast2_SubUV_1024", 1.2),
    "Mati_FoamRings": add("FX_Shared_Gradients.Textures.Round_Fire_Mask_Dif"),     # Repulsive's blast wave
    "MI_FX_RainbowNova_Icons": add(T + "T_FX_RainbowNova_E"),
    "MI_FX_ThumbsUp": add(T + "T_FX_ThumbsUp_E"),
    "M_FX_CO_Discord_Sprites": add(T + "T_FX_Discord_Sprite"),
    "MI_FX_LuckyCharms": tran("FX_CO_Env_Magic.Textures.ButtStallionImpact"),
    "M_FX_Narwhal": tran(T + "T_FX_Narwal"),
    "MI_FX_Sacrifice_Impact": tran("FX_Shared_Energy.Textures.Energy_Spike_Dif"),
    "Mati_MoneyShotMuzzle": tran("FX_Shared_Muzzleflashes.Textures.AlienMuzzleFlash_Dif"),
    "Mat_Coin": tran("FX_Shared_Metal.Textures.Tex_Coin"),
    "Mat_SirenEnergySwirl": add("FX_Shared_Energy.Textures.EnergySwirl_Dif_Tex"),
    "Mat_SirenHandInnerOrb": add("FX_Shared_Energy.Textures.EnergyOrbCenter2_Dif_Tex"),
    "Mat_SirenHandGlowShattered": add("FX_Shared_Energy.Textures.EnergyShatter_Dif_Tex"),
    "Mat_SirenHandPowerDiffuse": tran("FX_Shared_Smoke.Textures.Tiling_Nebulous_Dif"),
    "Mat_SirenSuction": None,                                                     # a refraction
    "Mat_FierySmokeDynParam": tran("FX_Shared_Smoke.Textures.GenericSmoke1_Dif", tint=(0.6, 0.45, 0.35)),
    "Mat_FT_CombinedSmoke": tran("FX_Shared_Smoke.Textures.GenericSmoke1_Dif", tint=(0.7, 0.7, 0.7)),
    "Mati_SoldierTurret_Backblast": tran("FX_Shared_Smoke.Textures.GenericSmoke1_Dif", tint=(0.8, 0.6, 0.4)),
    "Mati_HypShip_LaserGlow": None,                                               # a lens glow; a soft flash stand-in washed the screen
    "Mat_Desat_ScreenDepthBiased": None,                                          # a screen desaturation
    "M_FX_Discord_ScreenEdge": None,                                              # a screen-edge vignette
    "MI_FX_Prototype_Bomb": Look(_overlay("FragtrapBombProp", P + "LrgBomb_Dif")),
    "MI_FX_Prototype_Cannon_Screen": Look(_overlay("FragtrapCannonProp", P + "Pirateship_Dif")),
    "MI_FX_BoxingGlove": Look(_overlay("FragtrapGloveProp", P + "BoxingGlove_Dif")),
    "M_FX_Prototype_Rubber_Screen": Look(_overlay("FragtrapRubberProp", T + "T_Prototype_Rubber_D")),
    "M_FX_Prototype_Bomb_Wick": Look(_overlay("FragtrapWickProp", P + "LrgBomb_Dif")),
}
# his particle systems -> the TPS material of each emitter, in order (read 2026-11-27 from his package)
SYSTEMS: dict[str, tuple[str, ...]] = {
    FX + 'Part_GunWizard_Wand': ('None',),
    FX + 'Part_LaserShow_DiscoBall': (OWN, OWN, 'M_FX_DiscoRays', 'M_FX_DiscoLaserBeam', 'M_FX_DiscoBall', 'M_FX_Confetti', 'M_FX_MoonlightSaga_Sparkle', 'M_FX_MoonlightSaga_Sparkle', 'M_FX_MoonlightSaga_Sparkle', 'M_FX_MoonlightSaga_Sparkle'),
    FX + 'Part_Medbot_MuzzleFlash': ('Mati_Glad_ShieldGlowSpot',),
    FX + 'Part_Prototype_ActivateActionSkill': ('M_FX_EXE_1_0', 'M_FX_EXE_1_0', 'M_FX_EXE_1_0', 'M_FX_EXE_1_0', 'M_FX_EXE_1_0', OWN, 'Mat_Lens_Flare_PD', 'M_FX_EXE_1_0', 'M_FX_EXE_1_0', 'M_FX_EXE_1_0', 'M_FX_EXE_1_0', 'M_FX_EXE_1_0'),
    FX + 'Part_Prototype_Clone': (OWN, OWN, OWN, OWN, OWN),
    FX + 'Part_Prototype_DropShotImpact': (OWN, OWN, OWN, OWN, OWN, 'Mat_Coin'),
    FX + 'Part_Prototype_DropShotSkill': (OWN, OWN, 'Mati_MoneyShotMuzzle'),
    FX + 'Part_Prototype_HotPotatoMode_Sparks': (OWN, OWN, OWN, OWN),
    FX + 'Part_Prototype_HyperionPunch': ('Mat_FireSkag_SmeshBase', 'Mat_Skag_AOE_Fire', OWN),
    FX + 'Part_Prototype_RepulsiveBlastwave': ('Mati_FoamRings',),
    FX + 'Part_Prototype_StartWithABang': ('Mat_Hologram_Flare', OWN, 'MI_FX_BangFlash', OWN),
    FX + 'Part_Prototype_StartWithABang_Nova': (OWN, 'MI_FX_BangFlash', OWN, 'Mat_Blast_1_SubUV'),
    FX + 'PS_BlightBot_Summon': (OWN, OWN, OWN, 'Mat_SirenEnergySwirl', 'Mat_SirenSuction', 'Mat_SirenGlowMOD', 'Mat_SirenHandInnerOrb', 'Mat_SirenHandPowerDiffuse', 'Mat_SirenGlowMOD', 'Mat_SirenHandGlowShattered', 'Mat_SirenGlowMOD'),
    FX + 'PS_Cannon_DigiIn_BottomLeft': ('MI_FX_Prototype_Cannon_Screen',),
    FX + 'PS_Cannon_DigiIn_BottomRight': ('MI_FX_Prototype_Cannon_Screen',),
    FX + 'PS_Cannon_DigiIn_TopLeft': ('MI_FX_Prototype_Cannon_Screen',),
    FX + 'PS_Cannon_DigiIn_TopRight': ('MI_FX_Prototype_Cannon_Screen',),
    FX + 'PS_Cannon_Fire_BottomLeft': ('MI_FX_Prototype_Cannon_Screen', 'MI_FX_Prototype_Cannon_Screen', 'Mat_FierySmokeDynParam'),
    FX + 'PS_Cannon_Fire_BottomRight': ('MI_FX_Prototype_Cannon_Screen', 'MI_FX_Prototype_Cannon_Screen', 'Mat_FierySmokeDynParam'),
    FX + 'PS_Cannon_Fire_TopLeft': ('MI_FX_Prototype_Cannon_Screen', 'MI_FX_Prototype_Cannon_Screen', 'Mat_FierySmokeDynParam'),
    FX + 'PS_Cannon_Fire_TopRight': ('MI_FX_Prototype_Cannon_Screen', 'MI_FX_Prototype_Cannon_Screen', 'Mat_FierySmokeDynParam'),
    FX + 'PS_Cannons_Digistruct_Out': ('MI_FX_Prototype_Cannon_Screen', 'MI_FX_Prototype_Cannon_Screen', 'MI_FX_Prototype_Cannon_Screen', 'MI_FX_Prototype_Cannon_Screen'),
    FX + 'PS_ClapInTheBox_Screen': ('MI_FX_Prototype_Bomb', 'M_FX_Prototype_Bomb_Wick', OWN, 'Mati_HypShip_LaserGlow', OWN),
    FX + 'PS_Discord_Screen': ('M_FX_CO_Discord_Sprites', 'M_FX_CO_Discord_Sprites', 'MI_FX_RainbowNova_Icons', 'MI_FX_RainbowNova_Icons', 'M_FX_Discord_ScreenEdge', OWN),
    FX + 'PS_HighFive_Screen': ('MI_FX_ThumbsUp', 'MI_FX_ThumbsUp', 'M_FX_Discord_ScreenEdge', OWN),
    FX + 'PS_OneShotWonder_MuzzleFlash': (OWN, 'Mat_FierySmokeDynParam', OWN, OWN, OWN, OWN, OWN),
    FX + 'PS_Rainbow_Nova': (OWN, OWN, 'Mat_Distortion_Multiring_Trans', OWN, 'Mat_Lens_Flare_PD', 'MI_FX_RainbowNova_Icons', 'MI_FX_LuckyCharms', 'MI_FX_RainbowNova_Icons', 'M_FX_Narwhal'),
    FX + 'PS_Rubber_Screen': ('M_FX_Prototype_Rubber_Screen',),
    FX + 'PS_Sacrifice_3rdPerson': ('MI_FX_BoxingGlove', 'Mati_SoldierTurret_Backblast', 'Mat_FT_CombinedSmoke', OWN, 'Mati_MoneyShotMuzzle', 'MI_FX_Sacrifice_Impact', 'MI_FX_Sacrifice_Impact', OWN),
    FX + 'PS_Sacrifice_Player_Screen': (OWN, OWN, 'M_FX_Discord_ScreenEdge'),
    FX + 'PS_StartWithABang_Screen': (OWN, OWN, OWN),
    FX + 'PS_Summon_MiniDeathTrap': ('Mat_Desat_ScreenDepthBiased', OWN, OWN, OWN, OWN),
    FX + 'PS_TumbsDown_Screen': ('MI_FX_ThumbsUp', 'MI_FX_ThumbsUp', 'M_FX_Discord_ScreenEdge', OWN),
    FX + 'PS_URGoing2LoveMe_Nova': (OWN, 'Mat_Distortion_Multiring_Trans', 'Mat_Lens_Flare_PD', OWN, 'Mat_Lens_Flare_PD', 'MI_FX_RainbowNova_Icons', OWN),
    PX + 'Part_Prototype_DropShotImpact': (OWN, OWN, OWN, OWN, OWN, 'Mat_Coin'),
    PX + 'Part_Prototype_HyperionPunch_Px': ('Mat_FireSkag_SmeshBase', 'Mat_Skag_AOE_Fire', OWN, OWN, OWN),
    PX + 'Part_Prototype_StartWithABang_Nova_Px': (OWN, 'MI_FX_BangFlash', OWN, 'Mat_Blast_1_SubUV', OWN, OWN),
}
# the textures his looks draw with that only his package has (build.py roots them)
TEXTURES = build.FX_TEXTURES

for _key, _look in LOOKS.items():
    particles.LOOKS.setdefault(_key, _look)      # a shared name another hunter's module gave first keeps its look
particles.EMITTERS.update(SYSTEMS)


def dress() -> list[str]:
    """His emitters whose material is BL2's own but isn't loaded (the screen-edge masks' own frames): off, not drawn
    with the engine's default checkerboard. Idempotent."""
    import unrealsdk  # noqa: PLC0415

    lines = []
    for path, keys in SYSTEMS.items():
        try:
            system = unrealsdk.find_object("ParticleSystem", path)
        except ValueError:
            continue
        for index, emitter in enumerate(system.Emitters):
            if emitter is None or index >= len(keys) or keys[index] != OWN:
                continue
            for lod in emitter.LODLevels:
                if lod is not None and lod.bEnabled and lod.RequiredModule is not None and lod.RequiredModule.Material is None:
                    lod.bEnabled = False
                    lines.append(f"{path}[{index}]: off (its BL2 material isn't loaded)")
    return lines
