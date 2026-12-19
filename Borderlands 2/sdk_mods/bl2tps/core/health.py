"""BL2TPS's health check: other mods that clash with a character, and where each character's files stand.

Two players' reports of 2026-10-21 (the 0.1.0 zip on the user's own game) came down to other mods' files: the
standalone Aurelia mod's and a standalone Claptrap mod's built files were still in the game folder after those mods
were taken out, under the names BL2TPS writes. The build stopped whole on them (so no character was built), and
Aurelia and Claptrap registered on those other mods' files (Claptrap without his own UI file: Gaige's icon).

So, per character:
- **another mod for the same character, switched on** (by its name in the SDK's mod list): the character is
  skipped - not built, not registered - and the player is told which mod to switch off;
- **files of somebody else's where the character's go**: the character is skipped by a build, which names them;
  "Build now (adopt)" moves them aside (core/converter `adopt`);
- a character registers only on files BL2TPS's own build wrote (`converter.owned`), never on another mod's.

`report()` is the "Check the mod" button's text: each ticked character's files, whether it is in this game, and
anything in its way.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import converter, modules

# A character's own mods (their names in the SDK's mod list): ours exactly, other authors' by a word in the name.
# Read 2026-10-21 from each mod's pyproject (ours) and their folders' names (others').
EXACT = {"baroness": ("Aurelia",), "fragtrap": ("Fragtrap",)}
WORDS = {"baroness": ("baroness",), "fragtrap": ("claptrap", "fragtrap"), "jack": ("doppelganger", "handsome jack"),
         "wilhelm": ("enforcer", "wilhelm"), "athena": ("athena", "gladiator"), "nisha": ("nisha", "lawbringer")}
IGNORED_WORDS = ("bl2tps", "tps vault hunters", "dev bridge")         # ourselves, and the developers' bridge
# Folders other character mods put in the game's DLC folders. Left behind when such a mod is taken out, Borderlands 2
# calls them corrupt at every start (the dev copy's DLC/Doppelganger did, 2026-10-21; the user's game had the
# standalone Aurelia's and Fragtrap's). The check names them; it never moves them (the mod may still be in use).
# Not DLC/Aurelia: BL2TPS's Aurelia keeps her sounds there too (the standalone mod's folder, under the same name).
LEFTOVER_DLC = {"DLC/Fragtrap": ("fragtrap", "a standalone Claptrap (Fragtrap) mod"),
                "DLC/Doppelganger": ("jack", "the Doppelganger mod"), "DLC/Athena": ("athena", "the Athena mod"),
                "DLC_Custom/NishaMod": ("nisha", "the Nisha mod")}

_skipped: dict[str, str] = {}                    # this session: character -> why it is left out
_state = {"checked": False}


def _mod_list() -> list[Any]:
    try:
        from mods_base.mod_list import mod_list  # noqa: PLC0415 - the SDK's own registry
    except ImportError:
        return []
    return list(mod_list)


def other_mod(key: str, switched_on: bool = True) -> str:
    """The name of another mod for character `key` (switched on, or with `switched_on` False, installed at all), or
    ""."""
    exact = EXACT.get(key, ())
    words = WORDS.get(key, ())
    for mod in _mod_list():
        name = str(getattr(mod, "name", ""))
        low = name.lower()
        if (switched_on and not getattr(mod, "is_enabled", False)) or any(w in low for w in IGNORED_WORDS):
            continue
        if name in exact or any(w in low for w in words):
            return name
    return ""


def leftovers(root: Path) -> list[tuple[str, str]]:
    """DLC folders another character mod left behind, that mod no longer installed: (folder, whose). Borderlands 2
    calls each corrupt at every start ("Some of your downloadable content is corrupt": the user's DLC/Fragtrap,
    2026-10-22), and BL2TPS moves them aside when it builds."""
    return [(folder, owner) for folder, (key, owner) in LEFTOVER_DLC.items()
            if (root / folder).is_dir() and not other_mod(key, switched_on=False)]


def skipped() -> dict[str, str]:
    """The characters left out this session, and why. Decided once, the first time it's asked (all mods are in the
    SDK's list by then: characters register at the game's DLC install, after every mod has loaded)."""
    if not _state["checked"]:
        _state["checked"] = True
        for module in modules.modules():
            name = other_mod(module.key)
            if name:
                _skipped[module.key] = (f"the mod \"{name}\" is switched on and adds {module.name.split(' (')[0]} "
                                        "too: switch it off in the Mods menu (or remove it) and restart")
    return dict(_skipped)


def leaves_out(key: str) -> bool:
    return key in skipped()


def report(root: Path) -> list[str]:
    """A line or two a character: ticked or not, its files, in this game or not, and what is in its way."""
    from . import installer  # noqa: PLC0415 - the installer imports this module
    enabled = installer.enabled_keys()
    out: list[str] = []
    try:
        found, how, counts = converter.check(root)
    except Exception as ex:  # noqa: BLE001 - a check never stops the game
        return [f"The check couldn't read your files: {type(ex).__name__}: {ex}"]
    out.append(f"The Pre-Sequel: {found}" if found else f"The Pre-Sequel: not found ({how}).")
    left_out = skipped()
    for module in modules.modules():
        name = module.name.split(" (")[0]
        if module.key not in enabled:
            out.append(f"{name}: not ticked.")
            continue
        if module.key in left_out:
            out.append(f"{name}: left out - {left_out[module.key]}.")
            continue
        c = counts.get(module.key, {})
        total = sum(c.values())
        if not total:
            out.append(f"{name}: {'in this game.' if installer.joined(module.key) else 'nothing to build.'}")
            continue
        ready = c.get("up to date", 0)
        parts = [f"{ready} of {total} files built"]
        if c.get("missing") or c.get("outdated"):
            parts.append(f"{c.get('missing', 0) + c.get('outdated', 0)} to build")
        if c.get("foreign"):
            parts.append(f"{c['foreign']} of another mod in the way (Build now (adopt) moves them aside)")
        if c.get("pending"):
            parts.append(f"{c['pending']} wait for a restart")
        state = "in this game" if installer.joined(module.key) else "not in this game yet"
        out.append(f"{name}: {', '.join(parts)}; {state}.")
    for folder, owner in leftovers(root):
        out.append(f"{folder} was left by {owner}, which isn't installed: Borderlands 2 calls it corrupt at every "
                   "start. Build / update now moves it aside.")
    return out
