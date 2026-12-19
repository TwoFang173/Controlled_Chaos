"""BL2TPS module: Cryo - The Pre-Sequel's element in Borderlands 2.

The shared element every cryo-using vault hunter stands on, folded from Aurelia's `cryo/` package onto BL2TPS
core. It stands on `core` alone and never imports another module; vault hunters use it through the names
re-exported below (their skills deal cryo damage and react to freezes).

- `element`: the damage types, the status and its skill; freezing, the frozen bonuses, shattering.
- `rules`, `freeze`: which enemy freezes, slows or shrugs it off, and how an enemy is held frozen.
- `attributes`, `explosions`: TPS's ice attributes and ice explosions, built at TPS's paths.
- `guns`, `gear`: cryo guns; cryo grenades, shields and relics (registered for saving through `core.items`).
- `noelement`, `switches`: cryo as an element for BL2 skills/projectiles that key off one.
- `frozenfx`, `frostlayer`, `cardicons`, `proxies`: the frozen look and the cryo card icon.
- `shotfx`, `tracers`: TPS's cryo shot effects on cryo guns.

Build side (the Module the installer sees): `targets()` builds the FX package `GD_BL2TPS_IceFX_SF.upk` from
TPS's own base-game packages via the shared `icefx` converter - no DLC needed. The cryo SLAM burst (character-
package only) is folded in by the Baroness module. Depends only on `core`.
"""

from __future__ import annotations

from pathlib import Path

from ...core import converter
from ...core.converter import character
from ...core.modules import Module, register_module
from ...core.setup import Step
from . import (attributes, cardicons, element, explosions, hudicons, freeze, frostlayer, frozenfx, gear, guns, noelement,
               proxies, rules, shotfx, switches)
from .element import (AFTER_DAMAGE, BONUS_CAP, FROZEN_CRIT_BONUS, FROZEN_EXPLOSIVE, FROZEN_MELEE, IMMUNE, IMPACT,
                      IMPACT_NO_FREEZE, LOOK, ON_FREEZE, ON_FROZEN_KILL, ON_PLAYER_FROZEN, ON_SHATTER, ON_THAW,
                      SKILL, SLOW_FACTOR, STATUS, STATUS_DAMAGE, Hit, apply_status, cap_option, chill,
                      ensure_objects, hit, is_cryo_damage, is_frozen, recent_cryo_kill, state, thaw)

KEY = "cryo"
NAME = "Cryo"
DESCRIPTION = "The Pre-Sequel's cryo element: freeze enemies, shatter them, cryo guns and gear."

# Hooks on the same game function run in the order listed; this is the order they had in Aurelia.
HOOKS = (*freeze.HOOKS, *element.HOOKS, *guns.HOOKS, *shotfx.HOOKS, *gear.HOOKS, *frozenfx.HOOKS, *cardicons.HOOKS,
         *noelement.HOOKS, *proxies.HOOKS)
OPTIONS = (guns.drops_option, *element.OPTIONS, guns.enemy_option)
STEPS = (
    # at TPS's paths, before any converted package loads: its imports resolve to them
    Step("objects", "cryo objects", element.ensure_objects),
    Step("objects", "ice attributes", attributes.ensure_attributes),
    Step("objects", "ice explosions", explosions.ensure_effects),
    # TPS's own effects, when the build carries them (looks only)
    Step("looks", "TPS's frozen-enemy effects", frozenfx.load),
    Step("looks", "TPS's ice explosion particles", explosions.dress),
    Step("world", "TPS's ice explosion sounds", explosions.sound),
    Step("looks", "cryo in BL2's element switches", switches.apply),
    Step("looks", "cryo icon on item cards", cardicons.apply),
    Step("looks", "cryo Nova and Spike icons on the HUD", hudicons.apply),   # before a map reads the HUD movie
    # saved cryo guns and gear need their parts registered before the save is read
    Step("items", "cryo guns", guns.register, guarded=False),
    Step("items", "cryo gear", gear.register, guarded=False),
)


def targets(bl2: Path, tps: Path) -> list[converter.Target]:
    """The converter output for cryo: the ice-FX package, from TPS's own base-game packages, and the cryo slam's
    burst from the Baroness Pack's package when TPS has it (TPS keeps that one only there; without the pack the cryo
    slam keeps its stand-in, as before)."""
    (icefx,) = converter.engine("icefx")
    startup = tps / icefx.SOURCE
    game = tps / icefx.ICON_SOURCE
    hers = tps / icefx.SLAM_SOURCE
    out = f"{converter.COOKED.as_posix()}/{icefx.PACKAGE}"
    sources = [startup, game] + ([hers] if hers.is_file() else [])

    def make(tmp: Path) -> str:
        return icefx.build(startup, tmp, game, hers if hers.is_file() else None)

    targets = [converter.Target(out, "icefx", sources, make)]
    # cryo's texts in the game's other languages (card lines, the damage type), picked out of TPS's base text files
    # into one file of the mod's own a language (the Aurelia mod's 0.6.1; core/texts.py reads them)
    (cryotexts,) = converter.engine("cryotexts")
    for language in character.TEXT_LANGUAGES:
        sources = cryotexts.sources(tps, language)
        if sources and (bl2 / character.TEXTS_BASE / language).is_dir():
            targets.append(converter.Target(f"{character.TEXTS_BASE.as_posix()}/{language}/{cryotexts.NAME}.{language}",
                                            "cryotexts", sources, _texts(cryotexts, tps, language), optional=True))
    return targets


def _texts(cryotexts: object, tps: Path, language: str) -> object:
    return lambda tmp: cryotexts.build(tps, language, tmp)


def content() -> dict[int, list[str]]:
    """Cryo's saveable asset names per library (for the consolidation manifest; the active v1 save model uses
    per-feature sublibraries, so this is for the future migration). Filled when wired to the manifest."""
    return {}


MODULE = Module(
    key=KEY, name=NAME, description=DESCRIPTION,
    pack_marker=None,                 # base-game TPS
    targets=targets, content=content,
    register=None,                    # registration is a setup Step (guns.register / gear.register), run by setup
    hooks=HOOKS, options=OPTIONS, steps=STEPS,
    kind="element", default_on=True,      # headline v1 content: on by default
)
register_module(MODULE)

__all__ = ["AFTER_DAMAGE", "BONUS_CAP", "DESCRIPTION", "FROZEN_CRIT_BONUS", "FROZEN_EXPLOSIVE", "FROZEN_MELEE",
           "HOOKS", "Hit", "IMMUNE", "IMPACT", "IMPACT_NO_FREEZE", "KEY", "LOOK", "MODULE", "NAME", "ON_FREEZE",
           "ON_FROZEN_KILL", "ON_PLAYER_FROZEN", "ON_SHATTER", "ON_THAW", "OPTIONS", "SKILL", "SLOW_FACTOR",
           "STATUS", "STATUS_DAMAGE", "STEPS", "apply_status", "attributes", "cap_option", "cardicons", "chill",
           "content", "element", "ensure_objects", "explosions", "freeze", "frostlayer", "frozenfx", "gear",
           "guns", "hit", "is_cryo_damage", "is_frozen", "noelement", "proxies", "recent_cryo_kill", "rules",
           "shotfx", "state", "switches", "targets", "thaw"]
