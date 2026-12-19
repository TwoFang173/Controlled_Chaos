"""Build Claptrap the Fragtrap's game files from the player's own TPS (base game, no DLC).

Measured 2026-10-18 with dev/measure_hunter.py Prototype: his class (Startup.upk `GD_Prototype.Character.
CharClass_Prototype`) points at `GD_Prototype_Streaming.Pawn_Prototype` and `.SkillTree.SkillTree_Prototype`; his
action skill is `Skill_VaultHunterEXE` -> `ActionSkill_VaultHunterEXE` (TPS-only `FragtrapActionSkill`, renamed to
BL2's base ActionSkill). Closure 5614 of 10917. What BL2 lacks in it is seven behaviours, substituted with BL2's
do-nothing behaviour.
"""

from __future__ import annotations

from pathlib import Path

from ...core import converter
from ...core.converter import character

PACK_MARKER = None
STREAMING = "GD_Prototype_Streaming_SF.upk"
RECIPE = "fragtrap_streaming"
NOTHING = "WillowGame.Behavior_DebugMessage"
PARTICLES = ("FX_CO_Prototype.Particles.", "FX_CO_Prototype_Px.Particles.")
# the textures his particles' runtime materials draw with that only his package has (emitters.py)
FX_TEXTURES = ("FX_CO_Prototype.Textures.T_FX_RainbowNova_E", "FX_CO_Prototype.Textures.T_FX_ThumbsUp_E", "FX_CO_Prototype.Textures.T_FX_1_0_C", "FX_CO_Prototype.Textures.T_FX_Discord_Sprite",
            "FX_CO_Prototype.Textures.T_FX_Narwal", "FX_CO_Prototype.Textures.T_Prototype_Rubber_D", "FX_Shared_Explosions.Textures.Tex_Roiling_Blast2_SubUV_1024",
            "FX_Shared_Metal.Textures.Tex_Coin", "FX_Shared_Muzzleflashes.Textures.AlienMuzzleFlash_Dif",
            "FX_Shared_Energy.Textures.EnergyShatter_Dif_Tex", "FX_Shared_Energy.Textures.EnergyOrbCenter2_Dif_Tex",
            "FX_Shared_Smoke.Textures.Tiling_Nebulous_Dif", "FX_CO_Env_Magic.Textures.ButtStallionImpact",
            "Prop_Co_FragtrapAttach.Textures.LrgBomb_Dif", "Prop_Co_FragtrapAttach.Textures.Pirateship_Dif", "Prop_Co_FragtrapAttach.Textures.BoxingGlove_Dif")
PROP_MATERIALS = tuple(f"Prop_Co_FragtrapAttach.Materials.{name}" for name in (
    "Mati_BeardMohawk", "Mati_BoxingGloves", "Mati_Commando", "Mati_DiscoBall", "Mati_LrgBomb", "Mati_Nurse",
    "Mati_Pirate", "Mati_WizardHead", "Sheriff_Attachments_Mati_Old"))


def profile() -> character.CharacterProfile:
    (tps2bl2,) = converter.engine("tps2bl2")
    his = dict.fromkeys((
        "WillowGame.Behavior_EnemyInRange", "WillowGame.Behavior_ShowSubroutineLoadedMessage",
        "WillowGame.Behavior_SpawnWeapon", "WillowGame.OZBehavior_CloneMainhandWeaponToOffhand",
        "WillowGame.OZBehavior_DestroyOffhandWeapon", "WillowGame.OzBehavior_BroadcastCustomEventToList",
        "WillowGame.PlayerBehavior_ToggleForceFire",
    ), NOTHING)
    return character.CharacterProfile(
        name="Claptrap",
        pawn_roots=("GD_Prototype_Streaming.Pawn_Prototype",),
        skill_roots=("GD_Prototype_Streaming.SkillTree.SkillTree_Prototype",),
        action_skill_roots=("GD_Prototype_Skills_GBX.ActionSkill.ActionSkill_VaultHunterEXE",),
        tps_only_classes=frozenset(),
        disable_marker="WillowGame.OzWillowDmgSource_Slam",
        class_renames={"WillowGame.FragtrapActionSkill": "ActionSkill"},
        class_substitutes=dict(tps2bl2.CLASS_SUBSTITUTES),
        behavior_substitutes={**tps2bl2.BEHAVIOR_SUBSTITUTES, **his},
        # his VaultHunter.EXE props' materials (the Clap-in-the-Box bomb, the pirate sail, the hats...): instances of
        # BL2's own Master_Player, kept with their textures
        body_material_paths=("Char_Co_Prototype.", "Common_Materials.Player.Master_Player", "Prop_Co_FragtrapAttach.Materials."),
        custom_material_paths=("CD_Heads_Prototype_", "CD_Skins_Prototype_"),   # his look packages' heads and skins
        # his TPS-only particle systems (Start with a Bang, the EXE screens, the rainbow nova...), each emitter drawn by
        # fragtrap/emitters.py; his copies of effects BL2 has under the same path stay cut (one object, two packages)
        particle_prefixes=PARTICLES,
        # the props the action packages put on him (cut before: the Clap-in-the-Box bomb was missing, a Nexus report)
        # and his effect meshes, converted to BL2's layout
        fx_mesh_prefixes=("Prop_Co_FragtrapAttach.", "FX_CO_Prototype.Mesh."),
        # what the props draw with: a mesh names its materials in its native data, which the closure doesn't read
        extra_roots=(*PROP_MATERIALS, *FX_TEXTURES),
        # VaultHunter.EXE's show lives in his player-events graph (fragtrap/exeevents.py)
        keep_player_events=True,
    )


# The hunter's objects TPS keeps in its shared Startup.upk that the streaming package needs and BL2 lacks (2026-10-18:
# the Startup references, minus what BL2 has, minus sounds/materials/textures/particles/movies, TPS-only classes and, for now, voice: dialog)
STARTUP_RECIPE = "fragtrap_startup"
STARTUP_OBJECTS = (
    "GD_DefaultCustoms_MainGame.Prototype.Head_Default",
    "GD_DefaultCustoms_MainGame.Prototype.Skin_Default",
    "GD_Prototype_Skills.Boomtrap.IAmRubberYouAreGlue",
    "GD_Prototype_Skills.Misc.Cooldown_QCS",
    "GD_Prototype_Skills.SkillGradeModifiers.Boomtrap.GangsterStyle",
    "GD_Prototype_Skills.SkillGradeModifiers.Boomtrap.IAmRubberYouAreGlue",
    "GD_Prototype_Skills.SkillGradeModifiers.Boomtrap.LoadNSplode",
    "GD_Prototype_Skills.SkillGradeModifiers.Boomtrap.StartWithABang",
    "GD_Prototype_Skills.SkillGradeModifiers.Fragmented.BlueShell",
    "GD_Prototype_Skills.SkillGradeModifiers.Fragmented.FloatLikeABee",
    "GD_Prototype_Skills.SkillGradeModifiers.Fragmented.FuzzyLogic",
    "GD_Prototype_Skills.SkillGradeModifiers.Fragmented.SurprisedStabalize",
    "GD_Prototype_Skills.SkillGradeModifiers.ILoveYouGuys.AllTheThingsAreAwesome",
    "GD_Prototype_Skills.SkillGradeModifiers.ILoveYouGuys.ManiacalLaughter",
    "GD_Prototype_Skills.SkillGradeModifiers.ILoveYouGuys.ThroughThickAndThin",
    "GD_Prototype_Skills_GBX.ActionSkill.QCS_Analyzer",
    "GD_Prototype_Skills_GBX.Misc.ActionPackages.Att_SinglePLayer",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_Blightbot",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_ClapInTheBox",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_Funzerker",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_GunWizard",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_LaserMode",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_MeatUnicyle",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_Mechromagician",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_MedBot",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_MinionTrap",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_OneShotWonder",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_PirateShipMode",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_RubberMode",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_Sacrifice",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_ShhhhhhhhTrap",
    "GD_Prototype_Skills_GBX.Misc.Weights.Att_Weight_TorgueFiesta",
    "GD_Prototype_Skills_GBX.WeightSkills.Weight_Subroutine",
)

# What his skills name in packages BL2 has too, carried exactly (character.startup_targets `exact`): Kill Bot's constraint.
STARTUP_EXACT = (
    "GD_Cork_MoonBoots.SkillConstraints.SkillConstraint_Healthy",
)


# His default head and skin (core/looks.py): the packages his default customizations name, converted from TPS.
LOOKS = ("CD_Prototype_Head_Default_SF.upk", "CD_Prototype_Skin_Default_SF.upk")

# TPS's shared sounds his files name besides every hunter's (core/converter/hunteraudio.py SHARED_SOUNDS):
# merged into his effects bank, their AkEvents made before his package loads (measured 2026-10-18,
# dev/missing_imports.py).
SOUNDS = (
    "Ake_Cork_Wep_Melee.Ak_Play_Cork_Wep_Fragtrap_Melee",
    "Ake_Cork_Wep_Melee.Ak_Play_Cork_Wep_Fragtrap_Throw_Grenade",
)

# BL2's sounds his animations borrow (core/hunter.py BORROWED_SOUNDS; found with dev/missing_imports.py, 2026-11-22):
# Axton's first-person melee swings.
BORROWED_SOUNDS = {
    ("AnimNotify_AkEvent", "Anim_Soldier.Soldier_1st:AnimSequence_3.AnimNotify_AkEvent_1", "AkEvent"): "Ak_Play_wep_melee_Axton_swing",
    ("AnimNotify_AkEvent", "Anim_Soldier.Soldier_1st:Melee_Var2.AnimNotify_AkEvent_0", "AkEvent"): "Ak_Play_wep_melee_Axton_swing",
}

# His own dialog, which TPS keeps in its Startup.upk (the other hunters' comes with their streaming packages): his dialog
# group with its own event tags and name tag, and the AkEvents of his lines (core/converter/character.dialog_targets).
# The lines themselves are in TPS's Startup_Voice bank: merged into his voice bank (core/converter/hunteraudio.py).
DIALOG_RECIPE = "fragtrap_dialog"
DIALOG_ROOTS = ("GD_Cork_Dialog_Player.VOBD_Player_Prototype.DialogGroup_PL_Prototype",)
DIALOG_WITHIN = ("GD_Cork_Dialog_Player.VOBD_Player_Prototype", "Ake_Cork_VOBD.Cork_VOBD_PL_Prototype")
VOICE_GROUPS = ("Ake_Cork_VOBD.Cork_VOBD_PL_Prototype",)

# His UI art from TPS (character.ui_targets; core/roster.py puts the movies on his name id), and his skill pictures, which TPS keeps in its Startup.upk (core/skillicons.py).
UI_RECIPE = "fragtrap_ui"
UI_OBJECTS = (
    "UI_CharacterPortraits.Fragtrap",
    "UI_CharacterPortraits.Fragtrap_I1",
    "UI_CharacterIcons.ClaptrapIcon",
    "UI_CharacterIcons.ClaptrapIcon_I1",
    "UI_HUD_CharacterIcons.Coop-claptrap-icon",
    "UI_HUD_CharacterIcons.Coop-claptrap-icon_I1",
    "UI_HUD_AAIcons.AA-Claptrap",
    "UI_HUD_AAIcons.AA-Claptrap_I1",
    "SharedSkillIcons_Fragtrap.",
)

targets = character.combined(character.streaming_targets(STREAMING, RECIPE, profile),
                             character.startup_targets("fragtrap", STARTUP_OBJECTS, STARTUP_RECIPE, profile,
                                                       streaming=STREAMING, exact=STARTUP_EXACT),
                             character.natives_targets("fragtrap", STREAMING, RECIPE, profile,
                                                       startup_objects=STARTUP_OBJECTS,
                                                       dialog=(DIALOG_ROOTS, DIALOG_WITHIN)),
                             character.dialog_targets("fragtrap", DIALOG_ROOTS, DIALOG_WITHIN, DIALOG_RECIPE, profile),
                             character.meter_targets("fragtrap", "fragtrap_action", profile),
                             character.ui_targets("fragtrap", UI_OBJECTS, UI_RECIPE, profile, streaming=Path("WillowGame/CookedPCConsole") / STREAMING),
                             character.look_targets(LOOKS, RECIPE, profile),
                             character.text_targets(character.TEXTS_BASE, ("GD_Prototype", "GD_Prototype_ActionSkill", "GD_Prototype_Skills", "GD_Prototype_Skills_GBX", "GD_Prototype_Dummy")))
