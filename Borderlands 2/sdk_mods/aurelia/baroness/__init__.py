"""Aurelia, the Baroness: the character (RESEARCH.md §6.4, §6.14-§6.17).

She stands on `core` and on `cryo` (her skills deal cryo damage and react to freezes); neither imports anything of
hers.

- `roster`, `boost`: her registration as a DLC character, and her level-30 entry.
- `actionskill`, `behaviours`, `skillpatches`, `skilldamage`, `attributes`, `skillicons`: her skills in BL2's engine.
- `customloads`, `contract`, `signing`, `slam`: Custom Loads, the Contract (and the scroll an enemy signs it by),
  and TPS's slam.
- `frigidtouch`: Frigid Touch's healing, for every cryo hit (BL2 raises a skill's damage event too seldom).
- `fragmentrain`: Fragment Rain's volley of fragments on the shard's hits (BL2 lost the graph's trigger).
- `nevermiss`: I Never Miss's lost stacks, for a shot that missed and not for one stray pellet of a shot that hit.
- `classmods`, `legendaries`, `artificer`: her class mods and cosmetics, her new legendaries, and the nine
  Artificers every other class has an alignment set for (Dragon Keep's).
- `dialog`, `audio`: her voice and her sounds.
- `fx`, `emitters`, `vehicles`: her effects' materials, her particle systems, her seats in BL2's vehicles.
"""

from collections.abc import Callable
from typing import Any

from ..core.setup import Step
from . import (actionskill, artificer, attributes, audio, behaviours, boost, classmods, contract, customloads, dialog,
               emitters, fragmentrain, frigidtouch, fx, legendaries, markswoman, nevermiss, roster, signing,
               skillcards, skilldamage, skillicons, skillpatches, slam, vehicles)


def _on_her_tree(call: Callable[[], Any]) -> Callable[[], Any]:
    """`call`, run only when the class uses her converted pawn and skill tree (see roster.has_tps_tree)."""
    return lambda: call() if roster.has_tps_tree() else None


HOOKS = (*roster.HOOKS, *skillicons.HOOKS, *dialog.HOOKS, *actionskill.HOOKS, *audio.HOOKS, *behaviours.HOOKS,
         *customloads.HOOKS, *contract.HOOKS, *fx.HOOKS, *slam.HOOKS, *classmods.HOOKS, *vehicles.HOOKS,
         *legendaries.HOOKS, *frigidtouch.HOOKS, *fragmentrain.HOOKS, *nevermiss.HOOKS, *markswoman.HOOKS,
         *skillcards.HOOKS)
# What the options menu lists under "Aurelia", and under "Slam" (anyone may slam: a section of its own).
OPTIONS = (*actionskill.OPTIONS, *customloads.OPTIONS, *behaviours.OPTIONS, *nevermiss.OPTIONS, *frigidtouch.OPTIONS,
           *contract.OPTIONS, *classmods.OPTIONS)
SLAM_OPTIONS = slam.OPTIONS
STEPS = (
    # Objects her package imports that BL2 lacks, built before it loads so its imports resolve to them.
    Step("objects", "skill damage curves", skilldamage.ensure_curves),
    Step("objects", "her TPS-only attributes", attributes.ensure_attributes),
    Step("objects", "dialog event tags", dialog.ensure_tags),
    # Her streaming package, before any save is read (a save's skill names can't be loaded on their own), and what is
    # patched on it at once. A failed load is raised: the setup is retried.
    Step("packages", "her streaming package", _on_her_tree(roster.ensure_her_skills), guarded=False),
    Step("packages", "skill patches", _on_her_tree(skillpatches.apply)),
    Step("packages", "I Never Miss's missed shots", _on_her_tree(nevermiss.prepare)),    # before any skill starts
    Step("packages", "the Contract's Master side", _on_her_tree(contract.prepare)),      # before any skill starts
    Step("packages", "Custom Loads textures", _on_her_tree(customloads.keep_textures)),   # kept before the next GC
    Step("packages", "her effect meshes' materials", _on_her_tree(fx.apply)),             # the Diadem
    # Saveable, so before any save is read too; her drop tables go on her class id, her UI art on her name id.
    Step("items", "class mods", lambda: classmods.register(roster.built(roster.CLASS_ID))),
    Step("items", "her UI art", roster.apply_ui),         # the movies came with the startup package just loaded
    Step("items", "legendaries", lambda: legendaries.build(roster.built(roster.CLASS_ID))),
)

__all__ = ["HOOKS", "OPTIONS", "SLAM_OPTIONS", "STEPS", "actionskill", "artificer", "attributes", "audio", "behaviours", "boost", "classmods",
           "contract", "customloads", "dialog", "emitters", "fragmentrain", "frigidtouch", "fx", "legendaries", "markswoman",
           "nevermiss", "roster", "signing", "skillcards", "skilldamage", "skillicons", "skillpatches", "slam", "vehicles"]
