"""BL2TPS module: Wilhelm the Enforcer (TPS codename Enforcer) - FROM SCRATCH.

Unlike the Baroness (folded from Aurelia's complete mod), Wilhelm has no existing BL2 code. He is built from the
player's own base-game TPS via the profile-driven converter (`core/converter/character.py`): his streaming
package (pawn + skill trees + action-skill def) converts, his action-skill class is renamed to BL2's base
`ActionSkill`, his TPS-only drone/cannon/flag classes are cut.

Status (2026-10-17): his **extraction is proven** - `build.py`'s profile converts his streaming package offline
(3389/10300 exports kept, valid UE3). REMAINING for "Wilhelm fully" (the user's goal, validated like baroness):
- his **startup** (class mods) + **head/skin** packages (more build targets);
- his **roster** registration (register `CharClass_Enforcer`/`Wilhelm` as a DLC character - the baroness roster
  pattern, parameterised for him);
- his **action skill** Wolf & Saint (the two drones) reimplemented in Python on Gaige's Deathtrap slot;
- in-engine validation in `bl2tps-test` (builds, loads, plays, skills + action skill).

Depends only on `core`. Not cryo (he's a laser character; lasers are a later element module).
"""

from __future__ import annotations

from pathlib import Path

from ...core import actionskill, converter, hunter, installer, kernel, looks, roster
from ...core.modules import Module, register_module
from ...core.setup import Step
from . import drones, saint
from . import build as _build

KEY = "wilhelm"
NAME = "Wilhelm (the Enforcer)"
DESCRIPTION = "The Pre-Sequel's Enforcer: Wolf & Saint combat drones, Cyber Commando / Hunter-Killer / Dreadnought."

# His package-conversion recipe stamps the engine modules it runs (so a converter edit rebuilds his packages).
converter.register_recipe_code("wilhelm_ui", ("upkextract", "findexport", "upk", "staticmesh", "texdump"))
converter.register_recipe_code("wilhelm_streaming",
                               ("tps2bl2", "upk", "staticmesh", "findexport", "props", "texdump"))

# Register him on the generic roster: the roster's trigger hooks (core.roster.HOOKS, wired by the bootstrap)
# clone him from BL2 Gaige's DLC-character shape and list him in WillowGlobals + the DLC manager when the game
# reads the character list, and the license hooks spoof his DLC ownership.
ROSTER = roster.RosterConfig(
    key=KEY,
    package_name="GD_WilhelmPackageDef",
    dlc_name="Wilhelm",
    class_name="Enforcer",
    class_title="Enforcer",
    display_name="Wilhelm",
    description="A corporate soldier rebuilt with cybernetics, fighting beside his combat drones Wolf and Saint.",
    action_skill_name="Wolf & Saint",
    package_id=50,                        # a unique made-up DLC id (Aurelia is 31); the license hooks own it
    content_id=1,
    pawn_path="GD_Enforcer_Streaming.Pawn_Enforcer",
    skill_tree_path="GD_Enforcer_Streaming.SkillTree.SkillTree_Enforcer",
    essential_files=(f"{converter.COOKED.as_posix()}/{_build.STREAMING}",),
    ui_sort_order=8,
    cooldown=42.0,                        # TPS: Cooldown_Drone, the max of ActiveSkillCooldownPool_Enforcer
    usage="CustomizationUsage_ExtraPlayerJ",                 # his heads' and skins' slot, his alone (core/looks.py)
    customization_outers=("GD_DefaultCustoms_MainGame.Enforcer",),
    ui_movies=(("StatusMenuGFxPortrait", "UI_CharacterPortraits.Wilhelm"), ("CharacterIconSwfMovie", "UI_CharacterIcons.WilhelmIcon"), ("CoopCharacterIconSwfMovie", "UI_HUD_CharacterIcons.Coop-wilhelm-icon"), ("GFxActionSkillPortrait", "UI_HUD_AAIcons.AA-Wilhelm")),
)
roster.add_character(ROSTER)


def _his_files_in() -> bool:
    return KEY in installer.enabled_keys() and roster.installed(ROSTER, Path.cwd().parents[1])


STEPS = (
    # Before his streaming package loads (which builds ActionSkill_AirPower, renamed to BL2's base ActionSkill):
    # un-abstract the base ActionSkill, or the load fatally errors - exactly as the Baroness needs for Cold as Ice.
    Step("objects", "allow his action skill (un-abstract ActionSkill)", actionskill.allow_base_class),
    # His package before any save is read, so a save's skill names resolve (core/hunter.py).
    hunter.streaming_step(ROSTER, _his_files_in, sounds=hunter.sounds_of(_build)),
    looks.step(ROSTER.display_name, ROSTER.usage, ROSTER.customization_outers),   # his heads and skins (core/looks.py)
    Step("materials", "Wolf's and Saint's materials on BL2's player master (core/looks.fit_orphans)",
         lambda: looks.fit_orphans(drones.MATERIALS)),
)


def content() -> dict[int, list[str]]:
    """His saveable asset names per library (class mods etc.), for the layout manifest. Filled with his startup."""
    return {}


MODULE = Module(
    key=KEY, name=NAME, description=DESCRIPTION,
    pack_marker=_build.PACK_MARKER,       # base-game TPS, no DLC
    targets=hunter.with_audio(ROSTER, _build), content=content,   # his packages, sounds and voice
    register=None,                        # roster registration is the roster's trigger hooks; setup via STEPS
    steps=STEPS,
    hooks=(*drones.HOOKS, *saint.HOOKS),
    kind="vault_hunter", default_on=True,    # every hunter on a fresh install (the user, 2026-10-21)
    joined=lambda: roster.has_tps_tree(ROSTER),
)
register_module(MODULE)
kernel.add_helpers(("GD_Cork_PersonalAssistant",))   # Wolf's and Saint's AI classes get "Self" (core/kernel.py)
