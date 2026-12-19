"""BL2TPS module: Nisha the Lawbringer (TPS class Lawbringer), from scratch.

Built from the player's own base-game TPS by the profile converter (build.py). On the roster as her own DLC
character (core/roster.py), with TPS's 16 s Showdown cooldown. Showdown runs as TPS built it (6 s, its bonuses as
skill effects, once her objects from TPS's Startup.upk load first); its lock-on, which TPS's native
`LawbringerActionSkill` did, is showdown.py.
"""

from __future__ import annotations

from ...core import behaviours, converter, hunter, roster
from . import build, showdown, whip

behaviours.OVERRIDE_MELEE[whip.CLASS] = whip.toggle      # her whip: TPS's override melee mesh

KEY = "nisha"
ROSTER = roster.RosterConfig(
    key=KEY,
    package_name="GD_NishaPackageDef",
    dlc_name="Nisha",
    class_name="Lawbringer",
    class_title="Lawbringer",
    display_name="Nisha",
    description="A lawman of Elpis who settles things with a Showdown: her guns lock on and fire faster.",
    action_skill_name="Showdown",
    package_id=51,
    content_id=1,
    pawn_path="GD_Lawbringer_Streaming.Pawn_Lawbringer",
    skill_tree_path="GD_Lawbringer_Streaming.SkillTree.SkillTree_Lawbringer",
    essential_files=(f"{converter.COOKED.as_posix()}/{build.STREAMING}",),
    ui_sort_order=9,
    cooldown=16.0,                        # TPS: Cooldown_Gunslinger, the max of ActiveSkillCooldownPool_Lawbringer
    usage="CustomizationUsage_ExtraPlayerK",                 # his heads' and skins' slot, his alone (core/looks.py)
    customization_outers=("GD_DefaultCustoms_MainGame.Lawbringer",),
    ui_movies=(("StatusMenuGFxPortrait", "UI_CharacterPortraits.Nisha"), ("CharacterIconSwfMovie", "UI_CharacterIcons.NishaIcon"), ("CoopCharacterIconSwfMovie", "UI_HUD_CharacterIcons.Coop-nisha-icon"), ("GFxActionSkillPortrait", "UI_HUD_AAIcons.AA-Nisha")),
)

MODULE = hunter.define(
    config=ROSTER, name="Nisha (the Lawbringer)", build=build,
    description="The Pre-Sequel's Lawbringer: Showdown, Riflewoman / The Law / Fan the Hammer.",
    hooks=(*showdown.HOOKS, *whip.HOOKS),
    keep=(*whip.KEEP, *behaviours.PLAIN_MELEE_KEEP),
)
