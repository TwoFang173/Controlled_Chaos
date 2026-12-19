"""BL2TPS module: Claptrap the Fragtrap (TPS class Prototype), from scratch.

Built from the player's own base-game TPS by the profile converter (build.py). On the roster as his own DLC
character (core/roster.py), with TPS's 40 s VaultHunter.EXE cooldown. The action package draw and start that TPS's
native `FragtrapActionSkill` did is vaulthunter.py (folded from bl2-claptrap, our Fragtrap port).
"""

from __future__ import annotations

from ...core import converter, hunter, roster
from ...core.setup import Step
from . import build, emitters, exeevents, exescreen, meleehold, vaulthunter  # noqa: F401 - emitters: his particles' looks

KEY = "fragtrap"
ROSTER = roster.RosterConfig(
    key=KEY,
    package_name="GD_FragtrapPackageDef",
    dlc_name="Claptrap",
    class_name="Prototype",
    class_title="Fragtrap",
    display_name="Claptrap",
    description="Hyperion's Fragtrap, rebooted as a vault hunter; VaultHunter.EXE runs whatever it feels like.",
    action_skill_name="VaultHunter.EXE",
    package_id=53,
    content_id=1,
    pawn_path="GD_Prototype_Streaming.Pawn_Prototype",
    skill_tree_path="GD_Prototype_Streaming.SkillTree.SkillTree_Prototype",
    essential_files=(f"{converter.COOKED.as_posix()}/{build.STREAMING}",),
    ui_sort_order=11,
    cooldown=40.0,                        # TPS: Cooldown_QCS, the max of ActiveSkillCooldownPool_Prototype
    usage="CustomizationUsage_ExtraPlayerM",                 # his heads' and skins' slot, his alone (core/looks.py)
    customization_outers=("GD_DefaultCustoms_MainGame.Prototype",),
    ui_movies=(("StatusMenuGFxPortrait", "UI_CharacterPortraits.Fragtrap"), ("CharacterIconSwfMovie", "UI_CharacterIcons.ClaptrapIcon"), ("CoopCharacterIconSwfMovie", "UI_HUD_CharacterIcons.Coop-claptrap-icon"), ("GFxActionSkillPortrait", "UI_HUD_AAIcons.AA-Claptrap")),
)

MODULE = hunter.define(
    config=ROSTER, name="Claptrap (the Fragtrap)", build=build,
    description="The Pre-Sequel's Fragtrap: VaultHunter.EXE, Boom.Sys / Fragmented / Little Big Trap.",
    hooks=(*vaulthunter.HOOKS, *exescreen.HOOKS, *meleehold.HOOKS),
    keep=(*vaulthunter.KEEP, *emitters.TEXTURES),
    steps=(Step("world", "his particles whose BL2 material isn't loaded, off", emitters.dress),
           Step("world", "VaultHunter.EXE's own sequence of his player-events graph, the rest kept from starting", exeevents.prepare)),
    helpers=("GD_Prototype",),            # his minions' and helpers' AI classes
)
