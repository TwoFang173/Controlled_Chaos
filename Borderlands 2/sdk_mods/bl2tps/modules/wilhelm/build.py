"""Build Wilhelm's game files from the player's own TPS (from-scratch, profile-driven converter).

Wilhelm is a BASE-game TPS character, so his packages are in TPS's own `WillowGame/CookedPCConsole` (no DLC).
His one streaming package `GD_Enforcer_Streaming_SF` holds his pawn, skill tree, skill branches and his action
skill (`ActionSkill_AirPower`, the Wolf & Saint drones). The converter (`core/converter/character.py`) cuts what
BL2 lacks and renames his action-skill class to BL2's base `ActionSkill` (reimplemented in Python), keeping his
behaviour graphs whole via no-op substitutions.

Measured 2026-10-17; the streaming package converts offline to 3389 of 10,300 exports kept. Output keeps the TPS
package name (`GD_Enforcer_Streaming_SF.upk`) - BL2 has no such file, so no clash. His startup (class mods) and
head/skin packages are added next; his action skill is a Python reimplementation in the module.
"""

from __future__ import annotations

from pathlib import Path

from ...core import converter
from ...core.converter import character

PACK_MARKER = None                               # base-game TPS: no DLC needed
STREAMING = "GD_Enforcer_Streaming_SF.upk"


def profile() -> character.CharacterProfile:
    """His per-character converter config (roots + class maps), reusing Aurelia's shared TPS->BL2 substitutions."""
    (tps2bl2,) = converter.engine("tps2bl2")
    his_oz_behaviors = dict.fromkeys((
        "WillowGame.OzBehavior_Freeze", "WillowGame.OzBehavior_TeleportDoppel",
        "WillowGame.OzBehavior_ForceSpreadStatusEffect", "WillowGame.OzBehavior_GetRandomEnemyInRange",
        "WillowGame.OzBehavior_HasPlayerFlag", "WillowGame.OzBehavior_SetPlayerFlag",
        "WillowGame.OzBehavior_SetPlayerVoiceFilter", "WillowGame.OzBehavior_ActorList",
        "WillowGame.OzBehavior_BroadcastCustomEventToList"), "WillowGame.Behavior_DebugMessage")
    return character.CharacterProfile(
        name="Wilhelm",
        pawn_roots=("GD_Enforcer_Streaming.Pawn_Enforcer",),
        skill_roots=("GD_Enforcer_Streaming.SkillTree.SkillTree_Enforcer",),
        action_skill_roots=("GD_Enforcer_Skills.ActionSkill.ActionSkill_AirPower",),
        tps_only_classes=frozenset({
            "WillowGame.OzVengeanceCannonWeaponTypeDefinition",
            "WillowGame.OzPlayerFlagDefinition", "WillowGame.OzShieldStateExpressionEvaluator",
            "WillowGame.OzInstanceDataExpressionEvaluator"}),
        disable_marker="WillowGame.OzVengeanceCannonWeaponTypeDefinition",
        # His action skill to BL2's base ActionSkill (its native part is drones.py), and Saint
        # (GD_SupportDrone.InteractiveObject.IO_SupportDrone) to BL2's base interactive object: TPS's class adds
        # only his follow settings (sockets, 100-800 radius, speed 800), which BL2 skips; his follow is saint.py.
        class_renames={"WillowGame.PersonalAssistActionSkill": "ActionSkill",
                       "WillowGame.OzSupportDroneDefinition": "InteractiveObjectDefinition"},
        class_substitutes=dict(tps2bl2.CLASS_SUBSTITUTES),
        behavior_substitutes={**tps2bl2.BEHAVIOR_SUBSTITUTES, **his_oz_behaviors},
        # Wolf's and Saint's own materials (cut, they were drawn flat blue: a play-tester's report, 2026-11-20)
        extra_roots=("Weap_Co_WilhelmDrone.Materials.Mati_Wilhelm_CombatDrone",
                     "Weap_Co_WilhelmDrone.Materials.Mati_Wilhelm_SupportDrone"),
        body_material_paths=("Char_Co_Enforcer.", "Common_Materials.Player.Master_Player", "Weap_Co_WilhelmDrone."),
        custom_material_paths=("CD_Heads_Enforcer_", "CD_Skins_Enforcer_"),   # his look packages' heads and skins
    )


RECIPE = "wilhelm_streaming"
# His converted packages. v1: the streaming package (pawn + skills + action-skill def). Startup/customs next.
# The hunter's objects TPS keeps in its shared Startup.upk that the streaming package needs and BL2 lacks (2026-10-18:
# the Startup references, minus what BL2 has, minus sounds/materials/textures/particles/movies, TPS-only classes and, for now, voice: dialog)
STARTUP_RECIPE = "wilhelm_startup"
STARTUP_OBJECTS = (
    "GD_DefaultCustoms_MainGame.Enforcer.Head_Default",
    "GD_DefaultCustoms_MainGame.Enforcer.Skin_Default",
    "GD_Enforcer.Flags.Flag_PowerFistActive",
    "GD_Enforcer_Skills.ActionSkill.Cooldown_Drone",
    "GD_Enforcer_Skills.Misc.Att_PowerFist_Cooldown",
    "GD_Enforcer_Skills.Misc.Flag_AirpowerActive",
    "GD_Enforcer_Skills.SkillGradeModifiers.AuxillaryTanks",
    "GD_Enforcer_Skills.SkillGradeModifiers.DeathFromAbove",
    "GD_Enforcer_Skills.SkillGradeModifiers.DivertPower",
    "GD_Enforcer_Skills.SkillGradeModifiers.EmergencyResponse",
    "GD_Enforcer_Skills.SkillGradeModifiers.FirsttoFight",
    "GD_Enforcer_Skills.SkillGradeModifiers.Fortify",
    "GD_Enforcer_Skills.SkillGradeModifiers.HyZ33TargetingScope",
    "GD_Enforcer_Skills.SkillGradeModifiers.LezerFighter",
    "GD_Enforcer_Skills.SkillGradeModifiers.ManandMachine",
    "GD_Enforcer_Skills.SkillGradeModifiers.ShockAbsorbers",
    "GD_Enforcer_Skills.SkillGradeModifiers.WelcomeToTheGunShow",
)

# His default head and skin (core/looks.py): the packages his default customizations name, converted from TPS.
LOOKS = ("CD_Enforcer_Head_Default_SF.upk", "CD_Enforcer_Skin_Default_SF.upk")

# TPS's shared sounds his files name besides every hunter's (core/converter/hunteraudio.py SHARED_SOUNDS):
# merged into his effects bank, their AkEvents made before his package loads (measured 2026-10-18,
# dev/missing_imports.py).
SOUNDS = (
    "Ake_Cork_Fs_Player.Enforcer.Ak_Play_Fs_Enforcer_Run",
    "Ake_Cork_Wep_Melee.Ak_Play_Cork_Wep_Enforcer_Melee",
    "Ake_Cork_Wep_Melee.Ak_Play_Cork_Wep_Enforcer_Throw_Grenade",
)

# BL2's sounds his animations borrow (core/hunter.py BORROWED_SOUNDS; found with dev/missing_imports.py, 2026-11-22):
# Axton's first-person melee swings, and Salvador's attack on his drones' throw.
BORROWED_SOUNDS = {
    ("AnimNotify_AkEvent", "Anim_Soldier.Soldier_1st:AnimSequence_3.AnimNotify_AkEvent_1", "AkEvent"): "Ak_Play_wep_melee_Axton_swing",
    ("AnimNotify_AkEvent", "Anim_Soldier.Soldier_1st:Melee_Var2.AnimNotify_AkEvent_0", "AkEvent"): "Ak_Play_wep_melee_Axton_swing",
    ("AnimNotify_AkEvent", "Anim_Co_Enforcer.Anim_Enforcer_Skills:Throw_Drones.AnimNotify_AkEvent_0", "AkEvent"): "Ak_Play_wep_melee_Merc_attack",
}

# His UI art from TPS (character.ui_targets; core/roster.py puts the movies on his name id).
UI_RECIPE = "wilhelm_ui"
UI_OBJECTS = (
    "UI_CharacterPortraits.Wilhelm",
    "UI_CharacterPortraits.Wilhelm_I1",
    "UI_CharacterIcons.WilhelmIcon",
    "UI_CharacterIcons.WilhelmIcon_I1",
    "UI_HUD_CharacterIcons.Coop-wilhelm-icon",
    "UI_HUD_CharacterIcons.Coop-wilhelm-icon_I1",
    "UI_HUD_AAIcons.AA-Wilhelm",
    "UI_HUD_AAIcons.AA-Wilhelm_I1",
)

targets = character.combined(character.streaming_targets(STREAMING, RECIPE, profile),
                             character.startup_targets("wilhelm", STARTUP_OBJECTS, STARTUP_RECIPE, profile,
                                                       streaming=STREAMING),
                             character.natives_targets("wilhelm", STREAMING, RECIPE, profile,
                                                       startup_objects=STARTUP_OBJECTS),
                             character.meter_targets("wilhelm", "wilhelm_action", profile),
                             character.ui_targets("wilhelm", UI_OBJECTS, UI_RECIPE, profile, streaming=Path("WillowGame/CookedPCConsole") / STREAMING),
                             character.look_targets(LOOKS, RECIPE, profile),
                             character.text_targets(character.TEXTS_BASE, ("GD_Enforcer_Skills", "GD_Enforcer_Skills_Pb", "GD_Enforcer_Streaming", "GD_SupportDrone")))
