"""Build Jack the Doppelganger's game files from the player's own TPS (the Handsome Jack Doppelganger Pack, "Quince").

Measured 2026-10-18 with dev/measure_hunter.py (class `Quince_Doppel.Character.charclass_doppelganger`, in the DLC's
own Quince_Startup_SF.upk): his pawn `Quince_Doppel_Streaming.Pawn_Doppelganger`, his tree `.SkillTree.
SkillTree_Doppelganger`, his action skill `ActionSkill_SummonDigiJack` (Expendable Assets; TPS-only
`OzDoppelgangingActionSkill`, renamed to BL2's base ActionSkill). Closure 4479 of 8838; it takes in the Digi-Jack
himself (`GD_Quince_JackClone`: his pawn, class, brain and balance). BL2 lacks six behaviours in it (substituted with
BL2's do-nothing behaviour) and seven resolver/evaluator/tether classes (cut).
"""

from __future__ import annotations

from pathlib import Path

from ...core import converter
from ...core.converter import character

QUINCE = Path("DLC/Quince/Compat/Content")
STREAMING = "Quince_Doppel_Streaming_SF.upk"
PACK_MARKER = (QUINCE / STREAMING).as_posix()          # proves the Doppelganger pack
RECIPE = "jack_streaming"
NOTHING = "WillowGame.Behavior_DebugMessage"


def profile() -> character.CharacterProfile:
    (tps2bl2,) = converter.engine("tps2bl2")
    his = dict.fromkeys((
        "WillowGame.Behavior_ShowSubroutineLoadedMessage", "WillowGame.Behavior_Trace",
        "WillowGame.OzBehavior_GiveEquipmentToAI", "WillowGame.OzBehavior_GiveGrenades",
        "WillowGame.OzBehavior_NotifyInstinctSkillAction", "WillowGame.OzBehavior_SetAITarget",
    ), NOTHING)
    return character.CharacterProfile(
        name="Jack",
        pawn_roots=("Quince_Doppel_Streaming.Pawn_Doppelganger",),
        skill_roots=("Quince_Doppel_Streaming.SkillTree.SkillTree_Doppelganger",),
        action_skill_roots=("Quince_Doppel_Skills.ActionSkill.ActionSkill_SummonDigiJack",),
        tps_only_classes=frozenset({
            "WillowGame.EquippedManufacturerAttributeValueResolver", "WillowGame.OzFlagAttributeValueResolver",
            "WillowGame.OzInstanceDataExpressionEvaluator", "WillowGame.OzObjectFunctionAccessorFlagValueResolver",
            "WillowGame.OzTargetShieldStateExpressionEvaluator", "WillowGame.OzWillowTether",
            "WillowGame.OzWillowTetherBeamDefinition"}),
        disable_marker=None,                             # the first of those his package imports
        class_renames={"WillowGame.OzDoppelgangingActionSkill": "ActionSkill"},
        class_substitutes=dict(tps2bl2.CLASS_SUBSTITUTES),
        behavior_substitutes={**tps2bl2.BEHAVIOR_SUBSTITUTES, **his},
        body_material_paths=("Char_Quince_Doppel.", "Common_Materials.Player.Master_Player"),
        custom_material_paths=("CD_Heads_Doppel_", "CD_Skins_Doppel_"),   # his look packages' heads and skins
    )


# His default head and skin (core/looks.py): the packages his default customizations name, converted from TPS.
LOOKS = ("CD_Doppel_Head_Default_SF.upk", "CD_Doppel_Skin_Default_SF.upk")

# His sounds and voice: his DLC's own packs, every one his (core/converter/hunteraudio.py).
AUDIO_DLC = (Path("DLC/Quince/Compat/Audio"), "quince")

# TPS's shared sounds his files name besides every hunter's (core/converter/hunteraudio.py SHARED_SOUNDS):
# merged into his effects bank, their AkEvents made before his package loads (measured 2026-10-18,
# dev/missing_imports.py).
SOUNDS = (
    "Ake_Cork_Exp_Elemental.Cork_Exp_Ice.Ak_Play_Cork_Exp_Elemental_Ice_LG",
    "Ake_Cork_Wep_Lasers.Ak_Play_Cork_Wep_Laser_Common_Impact",
    "Ake_Cork_Wep_Lasers.Ak_Play_Cork_Wep_Laser_Dahl_Shot_Long",
    "Ake_Cork_Wep_Lasers.Ak_Play_Cork_Wep_Laser_Dahl_Shot_Short",
    "Ake_Cork_Wep_Lasers.Ak_Play_Cork_Wep_Laser_Maliwan_End",
    "Ake_Cork_Wep_Lasers.Ak_Play_Cork_Wep_Laser_Maliwan_Start",
)

# BL2's sounds his files borrow (core/hunter.py BORROWED_SOUNDS; found with dev/missing_imports.py, 2026-11-22):
# his body's grenade throw is Salvador's attack.
BORROWED_SOUNDS = {
    ("BodyClassDefinition", "Quince_Doppel_Streaming.BodyClass_Doppelganger", "ThrowGrenadeAkEvent"):
        "Ak_Play_wep_melee_Merc_attack",
}

# His UI art from TPS (character.ui_targets; core/roster.py puts the movies on his name id).
UI_RECIPE = "jack_ui"
UI_OBJECTS = (
    "UI_QU_CharacterPortraits.Jack",
    "UI_QU_CharacterPortraits.Jack_I1",
    "UI_CharacterIcons.Handsomejack_Icon",
    "UI_CharacterIcons.Handsomejack_Icon_I1",
    "UI_HUD_CharacterIcons.Coop-handsomejack-icon",
    "UI_HUD_CharacterIcons.Coop-handsomejack-icon_I1",
    "UI_HUD_Qu_AAIcons.AA-HandsomeJack",
    "UI_HUD_Qu_AAIcons.AA-HandsomeJack_I1",
    "UI_HUD_Qu_JackAAMeter.UI_HUD_Qu_JackAAMeter",
    "UI_HUD_Qu_JackAAMeter.UI_HUD_Qu_JackAAMeter_I1",
    "UI_HUD_Qu_JackAAMeter.",
)

# His texts in the game's other languages: his DLC's own files (character.text_targets).
TEXTS = Path("DLC/Quince/Compat/Localization")
TEXT_NAMES = ("Quince_Doppel_FreeEnterprise", "Quince_Doppel_GreaterGood", "Quince_Doppel_Hero", "Quince_Doppel_Skills",
              "Quince_Doppel_Streaming", "GD_Quince_JackClone")

targets = character.combined(character.streaming_targets(STREAMING, RECIPE, profile, folder=QUINCE),
                             character.natives_targets("jack", STREAMING, RECIPE, profile, folder=QUINCE),
                             character.ui_targets("jack", UI_OBJECTS, UI_RECIPE, profile, source=QUINCE / "Quince_Startup_SF.upk", streaming=QUINCE / STREAMING),
                             character.look_targets(LOOKS, RECIPE, profile, folder=QUINCE),
                             character.text_targets(TEXTS, TEXT_NAMES))
