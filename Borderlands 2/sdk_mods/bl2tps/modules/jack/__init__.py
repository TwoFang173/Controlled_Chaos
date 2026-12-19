"""BL2TPS module: Jack the Doppelganger (TPS codename Quince), from scratch.

Built from the player's own TPS with the Handsome Jack Doppelganger Pack (build.py; offered only when the pack is
installed). On the roster as his own DLC character (core/roster.py), with TPS's 40 s Expendable Assets cooldown.
Expendable Assets summons through its own graph; what TPS's native `OzDoppelgangingActionSkill` supplied (each
Digi-Jack's master, his level, his despawn distance) is digijacks.py.
"""

from __future__ import annotations

from ...core import converter, hunter, roster
from ...core.setup import Step
from . import build, digijacks, digiskills, voice

KEY = "jack"
ROSTER = roster.RosterConfig(
    key=KEY,
    package_name="GD_JackPackageDef",
    dlc_name="Jack",
    class_name="Doppelganger",
    class_title="Doppelganger",
    display_name="Jack",
    description="A body double of Handsome Jack who summons Digi-Jacks with Expendable Assets.",
    action_skill_name="Expendable Assets",
    package_id=54,
    content_id=1,
    pawn_path="Quince_Doppel_Streaming.Pawn_Doppelganger",
    skill_tree_path="Quince_Doppel_Streaming.SkillTree.SkillTree_Doppelganger",
    essential_files=(f"{converter.COOKED.as_posix()}/{build.STREAMING}",),
    ui_sort_order=13,
    cooldown=40.0,                        # TPS: the max of D_Quince_Resourcepools...ActiveSkillCooldownPool_Doppel
    usage="CustomizationUsage_ExtraPlayerN",                 # his heads' and skins' slot, his alone (core/looks.py)
    customization_outers=("GD_DefaultCustoms_Quince.Doppel",),
    ui_movies=(("StatusMenuGFxPortrait", "UI_QU_CharacterPortraits.Jack"), ("CharacterIconSwfMovie", "UI_CharacterIcons.Handsomejack_Icon"), ("CoopCharacterIconSwfMovie", "UI_HUD_CharacterIcons.Coop-handsomejack-icon"), ("GFxActionSkillPortrait", "UI_HUD_Qu_AAIcons.AA-HandsomeJack"), ("GFxActionSkillStartExternalClip", "UI_HUD_Qu_JackAAMeter.UI_HUD_Qu_JackAAMeter")),
    ui_strings=(("GFxActionSkillBarPath", "activeAbility.placeholderTexture"),),   # TPS's meter: its bar at the root
)

MODULE = hunter.define(
    config=ROSTER, name="Jack (the Doppelganger)", build=build,
    description="The Pre-Sequel's Doppelganger (DLC): Expendable Assets, Greater Good / Free Enterprise / Hero of Pandora.",
    hooks=(*digijacks.HOOKS, *digiskills.HOOKS),
    steps=(Step("world", "Handsome Jack's lines said by his body", voice.own_lines),),
    helpers=("GD_Quince_JackClone",),         # the Digi-Jacks' AI classes
)
