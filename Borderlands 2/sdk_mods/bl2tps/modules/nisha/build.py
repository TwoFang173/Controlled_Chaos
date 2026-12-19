"""Build Nisha the Lawbringer's game files from the player's own TPS (base game, no DLC).

Measured 2026-10-18 with dev/measure_hunter.py Lawbringer: her class (Startup.upk `GD_Lawbringer.Character.
CharClass_Lawbringer`) points at `GD_Lawbringer_Streaming.Pawn_Lawbringer` and `.SkillTree.SkillTree_Lawbringer`;
her action skill is `Skill_Showdown` -> `ActionSkill_Showdown` (TPS-only `LawbringerActionSkill`, renamed to BL2's
base ActionSkill). Her closure is 3119 of 6526 exports; what BL2 lacks in it is eleven behaviours (dual wield, skill
targets, tethers, gibs: substituted with BL2's do-nothing behaviour so the graphs stay whole) and two other classes.
"""

from __future__ import annotations

from pathlib import Path

from ...core import converter
from ...core.converter import character

PACK_MARKER = None                                   # base-game TPS
STREAMING = "GD_Lawbringer_Streaming_SF.upk"
RECIPE = "nisha_streaming"
NOTHING = "WillowGame.Behavior_DebugMessage"


def profile() -> character.CharacterProfile:
    (tps2bl2,) = converter.engine("tps2bl2")
    hers = dict.fromkeys((
        "WillowGame.OZBehavior_AddSkillTarget", "WillowGame.OZBehavior_CloneMainhandWeaponToOffhand",
        "WillowGame.OZBehavior_DestroyOffhandWeapon", "WillowGame.OZBehavior_GetSkillTarget",
        "WillowGame.OZBehavior_RemoveSkillTarget", "WillowGame.OZBehavior_SetParticlePlayerOwner",
        "WillowGame.OZPlayerBehavior_PlayAnimationOnMeleeWeaponMesh", "WillowGame.OzBehavior_ActivateSkillWithGradeOf",
        "WillowGame.OzBehavior_Gib", "WillowGame.OzBehavior_SetForceDualWieldBlendState", "WillowGame.OzBehavior_Tether",
        # BL2 has a class of this name, without TPS's override-mesh switch: run as TPS's (core/meleemeshes.py), or
        # every whip swing would show her detonator
        "WillowGame.PlayerBehavior_ToggleMeleeWeapon",
    ), NOTHING)
    return character.CharacterProfile(
        name="Nisha",
        pawn_roots=("GD_Lawbringer_Streaming.Pawn_Lawbringer",),
        skill_roots=("GD_Lawbringer_Streaming.SkillTree.SkillTree_Lawbringer",),
        action_skill_roots=("GD_Lawbringer_Skills.ActionSkill.ActionSkill_Showdown",),
        # her whip's material and textures (whip.py draws the whip her melee asks for; TPS's body class named it)
        extra_roots=("Weap_Co_NishaWhip.Material.Mati_NishaWhip", "Prop_Co_Detonator.Materials.Detonator_M"),
        tps_only_classes=frozenset({"Engine.OzParticleModuleLocationLine", "WillowGame.OzSkillGradeExpressionEvaluator"}),
        disable_marker="WillowGame.OzWillowDmgSource_Slam",
        class_renames={"WillowGame.LawbringerActionSkill": "ActionSkill"},
        class_substitutes=dict(tps2bl2.CLASS_SUBSTITUTES),
        behavior_substitutes={**tps2bl2.BEHAVIOR_SUBSTITUTES, **hers},
        body_material_paths=("Char_Co_Lawbringer.", "Common_Materials.Player.Master_Player", "Weap_Co_NishaWhip.", "Prop_Co_Detonator."),
        custom_material_paths=("CD_Heads_Lawbringer_", "CD_Skins_Lawbringer_"),   # his look packages' heads and skins
    )


# The hunter's objects TPS keeps in its shared Startup.upk that the streaming package needs and BL2 lacks (2026-10-18:
# the Startup references, minus what BL2 has, minus sounds/materials/textures/particles/movies, TPS-only classes and, for now, voice: dialog)
STARTUP_RECIPE = "nisha_startup"
STARTUP_OBJECTS = (
    "GD_DefaultCustoms_MainGame.Lawbringer.Head_Default",
    "GD_DefaultCustoms_MainGame.Lawbringer.Skin_Default",
    "GD_Lawbringer_Skills.Misc.Att_Showdown_Duration",
    "GD_Lawbringer_Skills.Misc.Cooldown_Gunslinger",
    "GD_Lawbringer_Skills.SkillGradeModifiers.CrackShot",
    "GD_Lawbringer_Skills.SkillGradeModifiers.MagnificentSix",
)

# His default head and skin (core/looks.py): the packages his default customizations name, converted from TPS.
LOOKS = ("CD_Lawbringer_Head_Default_SF.upk", "CD_Lawbringer_Skin_Default_SF.upk")

# TPS's shared sounds his files name besides every hunter's (core/converter/hunteraudio.py SHARED_SOUNDS):
# merged into his effects bank, their AkEvents made before his package loads (measured 2026-10-18,
# dev/missing_imports.py).
SOUNDS = (
    "Ake_Cork_Wep_Melee.Ak_Play_Cork_Wep_Lawbringer_Melee",
    "Ake_Cork_Wep_Melee.Ak_Play_Cork_Wep_Lawbringer_Throw_Grenade",
)

# His UI art from TPS (character.ui_targets; core/roster.py puts the movies on his name id).
UI_RECIPE = "nisha_ui"
UI_OBJECTS = (
    "UI_CharacterPortraits.Nisha",
    "UI_CharacterPortraits.Nisha_I1",
    "UI_CharacterIcons.NishaIcon",
    "UI_CharacterIcons.NishaIcon_I1",
    "UI_HUD_CharacterIcons.Coop-nisha-icon",
    "UI_HUD_CharacterIcons.Coop-nisha-icon_I1",
    "UI_HUD_AAIcons.AA-Nisha",
    "UI_HUD_AAIcons.AA-Nisha_I1",
)

# The Unforgiven's detonator (her body class's melee mesh), carried apart and drawn by the mod (character.mesh_targets).
MESHES = ("Prop_Co_Detonator.Meshes.Prop_Co_Detonator",)

targets = character.combined(character.streaming_targets(STREAMING, RECIPE, profile),
                             character.mesh_targets("nisha", MESHES, RECIPE, profile, STREAMING),
                             character.startup_targets("nisha", STARTUP_OBJECTS, STARTUP_RECIPE, profile,
                                                       streaming=STREAMING),
                             character.natives_targets("nisha", STREAMING, RECIPE, profile,
                                                       startup_objects=STARTUP_OBJECTS),
                             character.meter_targets("nisha", "nisha_action", profile),
                             character.ui_targets("nisha", UI_OBJECTS, UI_RECIPE, profile, streaming=Path("WillowGame/CookedPCConsole") / STREAMING),
                             character.look_targets(LOOKS, RECIPE, profile),
                             character.text_targets(character.TEXTS_BASE, ("GD_Lawbringer", "GD_Lawbringer_Skills")))
