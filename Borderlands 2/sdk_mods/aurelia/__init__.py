"""Aurelia, the Baroness (Borderlands: The Pre-Sequel), as a playable Borderlands 2 character.

Her files are built on the player's machine from their own TPS install (install.py, builder.py); the roster
(baroness/roster.py) registers her as her own DLC character once they exist. See RESEARCH.md for the plan and the
findings.

The mod is put together here from three packages, each importing only the ones before it:
- `core`: what the features stand on (the one-time setup, saveable items and the layout keeper, runtime materials);
- `cryo`: The Pre-Sequel's element (damage, freezing, guns and gear, the frozen look);
- `baroness`: the character (her roster entry, skills, class mods, voice).
This module and install.py and builder.py beside it are the mod itself: its menu entry, its console command, and
building its files from the player's TPS install.
"""

import json
from argparse import Namespace
from collections.abc import Callable
from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import SETTINGS_DIR, GroupedOption, build_mod, command, get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

# In this order: a feature's modules register with the ones before it as they are imported (listeners on cryo's
# events, the particle systems to dress, what goes into the save editor's data), and that is the order they then run in.
from . import diagnostics  # isort: skip
from . import core  # isort: skip
from . import cryo  # isort: skip
from . import baroness  # isort: skip
from . import builder, install
from .baroness import audio, contract, roster
from .core import layout, saveedit, setup
from .commands import au as au_command

# Injected by build_mod() from pyproject.toml.
__version__: str
__version_info__: tuple[int, ...]


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] {msg}")


@hook("WillowGame.FrontendGFxMovie:Start", Type.POST)
def on_main_menu(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # FrontendGFxMovie is both the main menu and the in-game pause menu.
    diagnostics.log_debug("main-menu/pause-menu hook entered")
    _log(f"v{__version__} loaded and hooked (main or pause menu opened).")


def _split_console(line: str) -> list[str]:
    """Split the `aurelia` console line. The SDK's default splitter is POSIX `shlex`, which treats backslashes as
    escapes and so mangles a typed Windows path - the Pre-Sequel folder of `build run <folder>`: an unquoted
    `D:\\Games\\...` loses its separators, and a trailing `\\"` makes shlex raise on an unclosed quote so the command
    quietly does nothing. The folder is always the last argument, so the first two words are taken plainly and the
    rest is kept as one path, with any surrounding quotes removed. Forward slashes, backslashes and spaces all
    survive."""
    words = line.split(None, 2)
    if len(words) == 3:
        words[2] = words[2].strip().strip("\"'")
    return words


@command("aurelia", _split_console, description="Aurelia development commands.")
def aurelia(args: Namespace) -> None:
    if args.action == "status":
        _status()
    elif args.action == "roster":
        for line in roster.status():
            _log(f"  {line}")
    elif args.action == "layout":
        for lib, names in layout.current_layout().items():
            _log(f"  library {lib}: {names}")
    elif args.action == "cryo":
        for line in cryo.state() or ["no enemy is frozen or slowed"]:
            _log(f"  {line}")
    elif args.action == "audio":
        if args.what == "install":
            audio.install_now("console")
        elif args.what == "bind":
            audio.bind(full=True)
        for line in audio.status():
            _log(f"  {line}")
    elif args.action == "saveedit":
        _log(f"  {saveedit.export('console')}")
    elif args.action == "build":
        tps = Path(args.folder) if args.folder else None
        if args.what in ("run", "adopt"):
            _log(install.start(adopt=args.what == "adopt", tps=tps))
        elif args.what == "uninstall":
            _log(install.uninstall())
        else:
            for line in builder.status(install.game_root(), tps):
                _log(f"  {line}")


aurelia.add_argument(
    "action",
    nargs="?",
    default="status",
    choices=("status", "roster", "layout", "cryo", "audio", "build", "saveedit"),
    help="status: print mod, player and game state (the default). roster: the placeholder registration. "
         "layout: the appended asset sublibraries, in order. cryo: frozen and slowed enemies. "
         "audio: her DLC audio bundle, banks and events. build: her files built from your TPS install. "
         "saveedit: write the save editor's data for modded items now.",
)
aurelia.add_argument(
    "what",
    nargs="?",
    default="status",
    choices=("status", "install", "bind", "run", "adopt", "uninstall"),
    help="with audio: install the bundle now, or re-bind her events to her banks, before reporting. "
         "with build: run builds what is missing or outdated (a restart then picks up new files); adopt first "
         "moves aside files the build didn't write; uninstall removes what it built.",
)
aurelia.add_argument("folder", nargs="?", default=None,
                     help="with build: your Pre-Sequel folder, when it isn't found on its own")


def _try(label: str, getter: Callable[[], Any]) -> None:
    try:
        _log(f"  {label}: {getter()}")
    except Exception as ex:  # noqa: BLE001 - diagnostics only, report and move on
        _log(f"  {label}: n/a ({type(ex).__name__}: {ex})")


def _status() -> None:
    _log(f"status - mod v{__version__}")
    pc = get_pc(possibly_loading=True)
    if pc is None:
        _log("  no player controller (loading screen?)")
        return
    _try("player", lambda: pc.PlayerReplicationInfo.PlayerName)
    _try("pawn", lambda: str(pc.Pawn))
    _try("playthrough", lambda: pc.GetCurrentPlaythrough())
    _try("map", lambda: pc.WorldInfo.GetMapName(False))


def _switched_off() -> bool:
    """Switched off in the MODS menu when the game last ran. The settings file says so; the SDK reads it only when
    the mod is built, further down, and her files are looked at before that."""
    try:
        return json.loads((SETTINGS_DIR / f"{__name__}.json").read_text(encoding="utf-8")).get("enabled") is False
    except (OSError, ValueError, AttributeError):
        return False


# Before the game opens her files: the rest of an uninstall, the files that waited for a restart, then a check (and
# a build when something is missing or outdated) on a background thread. Switched off, the mod checks and builds
# nothing: off means that none of it runs.
install.at_load(check=not _switched_off())

# The one-time setup, from every feature's steps. Within a phase they run in this order (core/setup.py); for the
# items that is the order their sublibraries are appended in, so it stays as it is.
setup.use(*core.STEPS, *cryo.STEPS, *baroness.STEPS, *install.STEPS)

# Hooks on the same game function run in the order they are listed here (the SDK keeps the order they were added in).
# Two things lean on it: cryo comes before the Baroness (it changes a hit's damage first, and sees an enemy die
# first), and core comes last (the layout keeper arranges a save's sublibraries after the roster's setup has appended
# them all).
# The options menu: four titled sections on one page, then the two buttons for her files (0.4.2; up to 0.4.1 one
# flat list). A section keeps its options' values under its own name in the settings file.
SECTIONS = (
    GroupedOption("Aurelia", baroness.OPTIONS, description="Her skills, her Contract and her cosmetics."),
    GroupedOption("Cryo", cryo.OPTIONS, description="The Pre-Sequel's element in Borderlands 2."),
    GroupedOption("Slam", baroness.SLAM_OPTIONS, description="The Pre-Sequel's slam: crouch in mid-air."),
    GroupedOption("Diagnostics",
                  [diagnostics.DEBUG_OPTION, diagnostics.AUDIO_BYPASS_OPTION,
                   diagnostics.CRYO_GEAR_BYPASS_OPTION, diagnostics.CRYO_GUNS_BYPASS_OPTION],
                  description="Optional loading checkpoints and feature bypasses for troubleshooting."),
)


def _flat_settings() -> dict[str, Any] | None:
    """The options of a settings file from 0.4.1 or older, which keeps every option at the top (None: no file, or
    one in today's shape). Read before the mod is built: building it loads the file, finds no section in it, and
    writes it anew with every option at its default."""
    try:
        old = json.loads((SETTINGS_DIR / f"{__name__}.json").read_text(encoding="utf-8")).get("options")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(old, dict) or any(isinstance(old.get(section.identifier), dict) for section in SECTIONS):
        return None
    return old


def _older_contract() -> dict[str, Any] | None:
    """The Aurelia section of a settings file from 0.4.2 to 0.4.13, where the Contract's settings were kept beside her
    other options (None: no file, or none of them in it). Since 0.4.14 they have a menu of their own, and the
    section's reader passes over them. Read before the mod is built, for the same reason as `_flat_settings`."""
    try:
        options = json.loads((SETTINGS_DIR / f"{__name__}.json").read_text(encoding="utf-8")).get("options")
        section = options.get(SECTIONS[0].identifier) if isinstance(options, dict) else None
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(section, dict) or not any(key in section for key in contract.OLD_KEYS):
        return None
    return section


def adopt(old: dict[str, Any]) -> None:
    """Each value of an older settings file goes to the option that has its name now (an option reads an older
    release's value by its own rules: a renamed choice). The Contract's settings have other names and another shape
    now: its own reader takes those."""
    for section in SECTIONS:
        for option in section.children:
            if option.identifier in old:
                option._from_json(old[option.identifier])      # noqa: SLF001 - as the settings loader does
    contract.adopt(old)


def _on_disable() -> None:
    """Switched off in the MODS menu. The SDK has just turned off every listed hook, the console command and the
    options' callbacks; here goes what those hooks kept going, so that from now on nothing of the mod runs:
    - the ticks that are turned on by hand while there is work for them, and I Never Miss's watch on her shots (they
      are not in the list);
    - every enemy held frozen or slowed (the tick that thaws them is off now);
    - the Contract's scroll, if she is holding it up, and an enemy that serves her (it is an enemy again).
    What the mod built stays in the game until it is restarted: her class, cryo's objects, the lists they are in."""
    waiting = 0
    freed = 0
    for label, step in (("materials", core.particles.stop), ("queued looks", core.later.stop),
                        ("gun lists", cryo.guns.stop), ("the Contract's scroll", baroness.signing.stop),
                        ("I Never Miss's shots", baroness.nevermiss.stop)):
        try:
            step()
        except Exception as ex:  # noqa: BLE001 - each on its own: one's fault never keeps the others on
            _log(f"switching off, {label}: {type(ex).__name__}: {ex}")
    try:
        waiting = layout.stop()
    except Exception as ex:  # noqa: BLE001
        _log(f"switching off, save records: {type(ex).__name__}: {ex}")
    try:
        freed = cryo.element.release_all()
    except Exception as ex:  # noqa: BLE001
        _log(f"switching off, frozen enemies: {type(ex).__name__}: {ex}")
    _log("switched off: none of the mod's hooks run from now on"
         + (f"; {freed} frozen or slowed enemies let go" if freed else "")
         + (f"; {waiting} save(s) get no layout record" if waiting else "")
         + ". Restart the game to take out what it built.")


_older = _flat_settings()
_older_section = _older_contract()
mod = build_mod(
    options=[*SECTIONS, *install.OPTIONS],
    hooks=[on_main_menu, *install.HOOKS, *cryo.HOOKS, *baroness.HOOKS, *core.HOOKS],
    commands=[aurelia, au_command],     # the development one and the players' (commands.py)
    on_disable=_on_disable,
)
diagnostics.log_debug(f"mod registered; enabled={mod.is_enabled}")
# What the players' games say to each other (a joined Aurelia's Melee key, the host's Contract settings, a joined
# player's slam and every slam's effects): heard for as long as the mod is switched on. One call for all of them: the
# library takes a mod's list once.
try:
    from .baroness import slam as _slam

    if contract.networking is not None:
        contract.networking.add_network_functions(mod, [*contract.NETWORK, *_slam.NETWORK])
except Exception as ex:  # noqa: BLE001 - without it the mod is what it was up to 0.5.3
    _log(f"the players' games won't hear each other: {type(ex).__name__}: {ex}")
if _older is not None:
    try:
        adopt(_older)
        mod.save_settings()
        _log("settings of an older release read into the Aurelia, Cryo and Slam sections")
    except Exception as ex:  # noqa: BLE001 - a setting left at its default is no reason to stop the mod
        _log(f"older settings not read: {type(ex).__name__}: {ex}")
elif _older_section is not None:
    try:
        contract.adopt(_older_section)
        mod.save_settings()
        _log("the Contract's settings of an older release read into its own menu")
    except Exception as ex:  # noqa: BLE001
        _log(f"the Contract's older settings not read: {type(ex).__name__}: {ex}")

# mods_base only auto-enables a mod that was enabled last session, and a fresh install has no
# settings file yet, so enable it once here (the Doppelganger mod does the same). A player who
# disables it in the MODS menu stays disabled, because the settings file then exists.
if mod.settings_file is not None and not mod.settings_file.exists() and not mod.is_enabled:
    diagnostics.log_debug("auto-enabling on first run")
    mod.enable()
    diagnostics.log_debug("first-run auto-enable completed")
