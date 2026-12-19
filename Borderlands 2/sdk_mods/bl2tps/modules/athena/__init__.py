"""BL2TPS module: Athena the Gladiator (TPS class Gladiator), from scratch.

Built from the player's own base-game TPS by the profile converter (build.py). On the roster as her own DLC
character (core/roster.py), with TPS's 16 s Kinetic Aspis cooldown. Kinetic Aspis runs its own graph (11 s); what
TPS's native `GladiatorActionSkill` did - the absorb from the front, the throw and its damage - is aspis.py.
"""

from __future__ import annotations

from ...core import behaviours, converter, hunter, roster
from ...core.setup import Step
from . import airborne, aspis, bleeds, bloodrush, build, emitters, tether  # noqa: F401 - bloodrush and tether register their TPS behaviours; emitters her particles' looks

KEY = "athena"
ROSTER = roster.RosterConfig(
    key=KEY,
    package_name="GD_AthenaPackageDef",
    dlc_name="Athena",
    class_name="Gladiator",
    class_title="Gladiator",
    display_name="Athena",
    description="A former Crimson Lance assassin whose Kinetic Aspis soaks up fire and throws it back.",
    action_skill_name="Kinetic Aspis",
    package_id=52,
    content_id=1,
    pawn_path="GD_Gladiator_Streaming.Pawn_Gladiator",
    skill_tree_path="GD_Gladiator_Streaming.SkillTree.SkillTree_Gladiator",
    essential_files=(f"{converter.COOKED.as_posix()}/{build.STREAMING}",),
    ui_sort_order=10,
    cooldown=16.0,                        # TPS: Cooldown_Shield, the max of ActiveSkillCooldownPool_Gladiator
    usage="CustomizationUsage_ExtraPlayerL",                 # his heads' and skins' slot, his alone (core/looks.py)
    customization_outers=("GD_DefaultCustoms_MainGame.Gladiator",),
    ui_movies=(("StatusMenuGFxPortrait", "UI_CharacterPortraits.Athena"), ("CharacterIconSwfMovie", "UI_CharacterIcons.AthenaIcon"), ("CoopCharacterIconSwfMovie", "UI_HUD_CharacterIcons.Coop-athena-icon"), ("GFxActionSkillPortrait", "UI_HUD_AAIcons.AA-Athena")),
)

MODULE = hunter.define(
    config=ROSTER, name="Athena (the Gladiator)", build=build,
    description="The Pre-Sequel's Gladiator: Kinetic Aspis, Xiphos / Phalanx / Ceraunic Storm.",
    hooks=(*aspis.HOOKS, *tether.HOOKS, *bleeds.HOOKS),
    steps=(Step("world", "her count of bleeding enemies (Bloodlust, Fury of the Arena)", bleeds.carry),
           Step("world", "Smite's airborne check (the pawn's OnGround)", airborne.patch),
           Step("world", "her particles drawn with BL2 instances of TPS's", emitters.dress)),
    keep=(*aspis.KEEP, *emitters.TEXTURES, *behaviours.PLAIN_MELEE_KEEP),
)
