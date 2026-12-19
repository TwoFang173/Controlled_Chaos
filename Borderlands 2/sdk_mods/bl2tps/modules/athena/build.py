"""Build Athena the Gladiator's game files from the player's own TPS (base game, no DLC).

Measured 2026-10-18 with dev/measure_hunter.py Gladiator: her class (Startup.upk `GD_Gladiator.Character.
CharClass_Gladiator`) points at `GD_Gladiator_Streaming.Pawn_Gladiator` and `.SkillTree.SkillTree_Gladiator`; her
action skill is `Skill_Gladiator` -> `ActionSkill_Gladiator` (Kinetic Aspis; TPS-only `GladiatorActionSkill`, renamed
to BL2's base ActionSkill). Closure 2793 of 6369. BL2 lacks nine behaviours in it (substituted with BL2's do-nothing
behaviour) and TPS's tether classes (Hades Shackles; cut). Her shield's anim tree uses TPS's `OzAnimNodeBlendPerBone`,
which only extends BL2's `AnimNodeBlendPerBone`: substituted, so the shield arm still blends.
"""

from __future__ import annotations

from pathlib import Path

from ...core import converter
from ...core.converter import character

PACK_MARKER = None
STREAMING = "GD_Gladiator_Streaming_SF.upk"
RECIPE = "athena_streaming"
NOTHING = "WillowGame.Behavior_DebugMessage"
PARTICLES = ("FX_CO_Gladiator.Particles.", "GD_Gladiator_Skills.Particles.")
# the textures her particles' runtime materials draw with that only her package has (emitters.py)
FX_TEXTURES = tuple(f"FX_CO_Gladiator.Textures.{name}" for name in (
    "Glad_ShieldHeal_Comp", "T_FX_GladShield_ElementalRing", "T_SuperConductorGradient", "T_VangaurdGradient")) + (
    "FX_CREA_EXPLoader.Textures.Tex_PWR_Loader_Spinning_Blade_Dif", "FX_ENV_Fire.Textures.FireBurst_Dif",
    "FX_ENV_Fire.Textures.FireBurst_A", "FX_CO_ColZ.Textures.T_WeaponTrail",
    "FX_CO_Env_InnerCore.Textures.SmoothNoise_Small", "FX_CO_Env_InnerCore.Textures.VerticalStreaks")


def profile() -> character.CharacterProfile:
    (tps2bl2,) = converter.engine("tps2bl2")
    hers = dict.fromkeys((
        "WillowGame.Behavior_SetPawnSliceDeath", "WillowGame.OzBehavior_ActorList",
        "WillowGame.OzBehavior_BroadcastCustomEventToList", "WillowGame.OzBehavior_ForceSpreadStatusEffect",
        "WillowGame.OzBehavior_GetRandomEnemyInRange", "WillowGame.OzBehavior_SetForceDualWieldBlendState",
        "WillowGame.OzBehavior_Tether", "WillowGame.OzBehavior_TriggerSpawnProjectileFromHandsEvent",
        "WillowGame.OzPlayerBehavior_BloodRushAttack",
        "WillowGame.OzBehavior_IsStatusEffectInstigator", "WillowGame.OzBehavior_Gib",   # You've Got Red On You (her Startup objects)
        # BL2 has a class of this name, without TPS's override-mesh and second-socket switches: run as TPS's
        # (core/meleemeshes.py), or her shield catches would show her sword
        "WillowGame.PlayerBehavior_ToggleMeleeWeapon",
    ), NOTHING)
    return character.CharacterProfile(
        name="Athena",
        pawn_roots=("GD_Gladiator_Streaming.Pawn_Gladiator",),
        skill_roots=("GD_Gladiator_Streaming.SkillTree.SkillTree_Gladiator",),
        action_skill_roots=("GD_Gladiator_Skills.ActionSkill.ActionSkill_Gladiator",),
        # her Aspis model's texture (aspis.py draws the model on her arm with it; TPS's native skill class did)
        extra_roots=("Weap_Co_AthenaShield.AthenaShield_A_Diff", "Weap_Co_AthenaSword.Material.Mati_Gladiator_Attachment",
                     # and its glow mask (aspis.py's port of TPS's Mat_Glad_ShieldInner), and her effects' own textures
                     "Char_Co_Gladiator.Texture.AthenaShield_Comp", *FX_TEXTURES),
        tps_only_classes=frozenset({
            "Engine.OzParticleModuleLocationLine", "WillowGame.OzInstanceDataExpressionEvaluator",
            "WillowGame.OzWillowTether",
            "WillowGame.OzWillowTetherBeamDefinition", "WillowGame.OzWillowTetherTargetActor"}),
        disable_marker="WillowGame.OzWillowDmgSource_Slam",
        # Her action skill to BL2's base ActionSkill (its native part is aspis.py); her two projectile actor classes
        # (the thrown Aspis's ProjectileClass and the returning one) to BL2's plain projectile: a definition naming a
        # class BL2 lacks reads None, and spawning it crashed the game (a null read, 2026-10-18).
        # Hades Shackles' shackle (an OzTetherProjectileDefinition: a projectile definition with TPS's tether added)
        # to BL2's projectile definition: cut, the slam's spawn made nothing (2026-10-18); its beam stays TPS's
        class_renames={"WillowGame.OzTetherProjectileDefinition": "ProjectileDefinition",
                       "WillowGame.GladiatorActionSkill": "ActionSkill",
                       "WillowGame.OzWillowAegisShieldProjectile": "WillowProjectile",
                       "WillowGame.OzWillowReturningProjectile": "WillowProjectile"},
        class_substitutes={**tps2bl2.CLASS_SUBSTITUTES, "WillowGame.OzAnimNodeBlendPerBone": "Engine.AnimNodeBlendPerBone"},
        behavior_substitutes={**tps2bl2.BEHAVIOR_SUBSTITUTES, **hers},
        body_material_paths=("Char_Co_Gladiator.", "Common_Materials.Player.Master_Player", "Weap_Co_AthenaSword."),
        custom_material_paths=("CD_Heads_Gladiator_", "CD_Skins_Gladiator_"),   # his look packages' heads and skins
        # her TPS particle systems (the Aspis's trail, flare, burst and hologram, Zeus's Rage, Smite, Blood Rush, ...):
        # kept, each emitter drawn with a runtime material (athena/emitters.py); their effect meshes converted
        particle_prefixes=PARTICLES,
        fx_mesh_prefixes=("FX_CO_Gladiator.Meshes.",),
    )


# The hunter's objects TPS keeps in its shared Startup.upk that the streaming package needs and BL2 lacks (2026-10-18:
# the Startup references, minus what BL2 has, minus sounds/materials/textures/particles/movies, TPS-only classes and, for now, voice: dialog)
STARTUP_RECIPE = "athena_startup"
# TPS-only packages her carried skills use, followed too (dev/startup_closure.py): the bleed Rend puts on enemies and
# You've Got Red On You asks about (BL2 has no bleed).
STARTUP_FOLLOW = ("GD_Bleed",)
STARTUP_OBJECTS = (
    "GD_DefaultCustoms_MainGame.Gladiator.Head_Default",
    "GD_DefaultCustoms_MainGame.Gladiator.Skin_Default",
    "GD_Gladiator_Skills.ActionSkill.Cooldown_Shield",
    "GD_Gladiator_Skills.SkillGradeModifiers.HoldTheLine",
    "GD_Gladiator_Skills.SkillGradeModifiers.Unrelenting",
    "GD_Gladiator_Skills.Xiphos.Bladesurge_Cooldown",
    "GD_Gladiator_Skills.Xiphos.Bloodlust",
    "GD_Gladiator_Skills.Xiphos.FuryOfTheArena",
    "GD_Gladiator_Skills.Xiphos.Rend",
    "GD_Gladiator_Skills.Xiphos.YouveGotRedonYou",
)

# What his skills name in packages BL2 has too, carried exactly (character.startup_targets `exact`): Rend's and You've Got Red On You's AI flags and gib immunity, Smite's
# airborne (TPS's physics resolver becomes a constant there: never airborne), Maelstrom's and Blade Surge's not-in-a-vehicle
# constraint, her legendary class mod's skill.
STARTUP_EXACT = (
    "GD_AI_Flags.Misc.Flag_IsPlayer",
    "GD_AI_Flags.Misc.Flag_IsMechanical",
    "D_Attributes.AI.ImmuneToYouveGotRedOnYouGibbing",
    "D_Attributes.Movement.IsAirborne",
    "GD_PlayerShared.SkillConstraints.SkillConstraint_NotInVehicle",
    "GD_Cork_ClassMods_SMJ.Misc.Skill_LegendaryGladiator",
)


# His default head and skin (core/looks.py): the packages his default customizations name, converted from TPS.
LOOKS = ("CD_Gladiator_Head_Default_SF.upk", "CD_Gladiator_Skin_Default_SF.upk")

# TPS's shared sounds his files name besides every hunter's (core/converter/hunteraudio.py SHARED_SOUNDS):
# merged into his effects bank, their AkEvents made before his package loads (measured 2026-10-18,
# dev/missing_imports.py).
SOUNDS = (
    "Ake_Cork_FX_Player_Gladiator.Ak_Play_Cork_FX_Gladiator_Bladesurge_CD_End",
    "Ake_Cork_Wep_Melee.Ak_Play_Cork_Wep_Gladiator_Melee",
    "Ake_Cork_Wep_Melee.Ak_Play_Cork_Wep_Gladiator_Throw_Grenade",
)

# His UI art from TPS (character.ui_targets; core/roster.py puts the movies on his name id), and his skill pictures, which TPS keeps in its Startup.upk (core/skillicons.py).
UI_RECIPE = "athena_ui"
UI_OBJECTS = (
    "UI_CharacterPortraits.Athena",
    "UI_CharacterPortraits.Athena_I1",
    "UI_CharacterIcons.AthenaIcon",
    "UI_CharacterIcons.AthenaIcon_I1",
    "UI_HUD_CharacterIcons.Coop-athena-icon",
    "UI_HUD_CharacterIcons.Coop-athena-icon_I1",
    "UI_HUD_AAIcons.AA-Athena",
    "UI_HUD_AAIcons.AA-Athena_I1",
    "SharedSkillIcons_Athena.",
)

# Her melee's sword (her body class's melee mesh), carried apart and drawn by the mod (character.mesh_targets).
MESHES = ("Weap_Co_AthenaSword.Mesh.athena_sword",
          # The Aspis's holographic shield, TPS's particle meshes (her first-person one, others' one): aspis.py
          # draws them, the particle system itself isn't carried.
          "FX_CO_Gladiator.Meshes.AthenaShield_Outer", "FX_CO_Gladiator.Meshes.KineticShield_3rd")

targets = character.combined(character.streaming_targets(STREAMING, RECIPE, profile),
                             character.mesh_targets("athena", MESHES, RECIPE, profile, STREAMING),
                             character.startup_targets("athena", STARTUP_OBJECTS, STARTUP_RECIPE, profile,
                                                       follow=STARTUP_FOLLOW,
                                                       streaming=STREAMING, exact=STARTUP_EXACT),
                             character.natives_targets("athena", STREAMING, RECIPE, profile,
                                                       startup_objects=STARTUP_OBJECTS, follow=STARTUP_FOLLOW),
                             character.meter_targets("athena", "athena_action", profile),
                             character.ui_targets("athena", UI_OBJECTS, UI_RECIPE, profile, streaming=Path("WillowGame/CookedPCConsole") / STREAMING),
                             character.look_targets(LOOKS, RECIPE, profile),
                             character.text_targets(character.TEXTS_BASE, ("GD_Gladiator_Skills",)))
