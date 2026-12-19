"""BL2TPS module: Aurelia the Baroness (TPS codename Crocus).

Folds the standalone Aurelia mod in as a vault-hunter module on the shared core + the cryo module. She stands on
`core` and on `cryo` (her skills deal cryo damage and react to freezes); neither imports anything of hers.

- `roster`, `boost`: her registration as a DLC character, and her level-30 entry.
- `actionskill`, `behaviours`, `skillpatches`, `skilldamage`, `attributes`, `skillicons`: her skills.
- `customloads`, `contract`, `signing`, `slam`: Custom Loads, the Contract (and its scroll), TPS's slam.
- `frigidtouch`, `fragmentrain`, `nevermiss`: the skills BL2's engine needs helped along.
- `classmods`, `legendaries`, `artificer`: her class mods/cosmetics, her legendaries, the Artificer COMs.
- `dialog`, `audio`: her voice and sounds. `fx`, `emitters`, `vehicles`: her effects and vehicle seats.

The Module the installer sees: `targets()` builds her packages/textures/audio from the player's own TPS (the
`_her_targets` port, `build.py`); `steps`/`hooks`/`options` are her gameplay. Depends on `cryo`, via `core`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...core import converter, coop, net
from ...core.modules import Module, register_module
from ...core.setup import Step
from . import (actionskill, artificer, attributes, audio, behaviours, boost, classmods, contract, customloads,
               dialog, emitters, fragmentrain, frigidtouch, fx, legendaries, markswoman, nevermiss, roster,
               signing, skillcards, skilldamage, skillicons, skillpatches, slam, vehicles)
from . import build as _build

# her roster's files named in the mod's GUID cache: a player who joins with her has a class the host can name
coop.FILE_SOURCES.append(roster.net_files)
# the Contract's messages (a joined Aurelia's key and crosshair, the host's settings) and the slam's (a joined
# player's slam, told to the host; its effects, to everyone)
net.add(*contract.NETWORK, *slam.NETWORK)

KEY = "baroness"
NAME = "Aurelia (the Baroness)"
DESCRIPTION = "The Pre-Sequel's Baroness: cryo sniper, Cold as Ice, the Contract, her class mods and cosmetics."


def _on_her_tree(call: Callable[[], Any]) -> Callable[[], Any]:
    """`call`, run only when the class uses her converted pawn and skill tree (roster.has_tps_tree). For a needed
    step: while her files are installed and her class isn't built yet, not ready, so the setup stops and is run again.
    The mod runs the setup before each load, and the first can come before her class is built (roster.register): her
    steps were passed by for good then, her skill patches among them, and EndTheContract's own graph, left on,
    stood the host still the moment a Servant left (2026-10-19)."""
    def step() -> bool:
        if roster.has_tps_tree():
            call()
            return True
        return not roster.installed() or roster.class_built()
    return step


HOOKS = (*roster.HOOKS, *skillicons.HOOKS, *dialog.HOOKS, *actionskill.HOOKS, *audio.HOOKS, *behaviours.HOOKS,
         *customloads.HOOKS, *contract.HOOKS, *fx.HOOKS, *slam.HOOKS, *classmods.HOOKS, *vehicles.HOOKS,
         *legendaries.HOOKS, *frigidtouch.HOOKS, *fragmentrain.HOOKS, *nevermiss.HOOKS, *markswoman.HOOKS,
         *skillcards.HOOKS)
OPTIONS = (*actionskill.OPTIONS, *customloads.OPTIONS, *behaviours.OPTIONS, *nevermiss.OPTIONS,
           *frigidtouch.OPTIONS, *contract.OPTIONS, *classmods.OPTIONS)
SLAM_OPTIONS = slam.OPTIONS
STEPS = (
    # Un-abstract BL2's base ActionSkill EARLY and unconditionally, so her Cold as Ice archetype can be built
    # whenever the engine reaches it - including when a save load resolves her skills before her streaming
    # package's own (gated) load runs. Without this the native save load fatally errors "class ActionSkill is
    # abstract" (found in-engine 2026-10-17). Harmless for everyone else (they use their own ActionSkill subs).
    Step("objects", "allow the Cold as Ice action skill", actionskill.allow_base_class),
    Step("objects", "her TPS-only attributes", attributes.ensure_attributes),
    Step("objects", "dialog event tags", dialog.ensure_tags),
    Step("packages", "her streaming package", _on_her_tree(roster.ensure_her_skills), guarded=False, needed=True),
    Step("packages", "skill patches", _on_her_tree(skillpatches.apply), needed=True),
    Step("packages", "I Never Miss's missed shots", _on_her_tree(nevermiss.prepare), needed=True),
    Step("packages", "the Contract's Master side", _on_her_tree(contract.prepare), needed=True),
    Step("packages", "Custom Loads textures", _on_her_tree(customloads.keep_textures), needed=True),
    Step("packages", "her effect meshes' materials", _on_her_tree(fx.apply), needed=True),
    Step("items", "class mods", lambda: classmods.register(roster.built(roster.CLASS_ID))),
    Step("items", "her UI art", roster.apply_ui),
    Step("items", "legendaries", lambda: legendaries.build(roster.built(roster.CLASS_ID))),
)

MODULE = Module(
    key=KEY, name=NAME, description=DESCRIPTION,
    pack_marker=_build.PACK_MARKER,       # the Lady Hammerlock (Baroness) pack in TPS
    targets=_build.targets, content=lambda: {},
    register=None,                        # her registration is in the setup Steps above
    hooks=HOOKS, options=(*OPTIONS, *SLAM_OPTIONS), steps=STEPS,
    depends=("cryo",),
    kind="vault_hunter", default_on=True,      # the first playable character: on by default
    joined=roster.has_tps_tree,
)
register_module(MODULE)

__all__ = ["DESCRIPTION", "HOOKS", "KEY", "MODULE", "NAME", "OPTIONS", "SLAM_OPTIONS", "STEPS", "actionskill",
           "artificer", "attributes", "audio", "behaviours", "boost", "classmods", "contract", "customloads",
           "dialog", "emitters", "fragmentrain", "frigidtouch", "fx", "legendaries", "markswoman", "nevermiss",
           "roster", "signing", "skillcards", "skilldamage", "skillicons", "skillpatches", "slam", "vehicles"]
