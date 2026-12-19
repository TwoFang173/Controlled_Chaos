"""BL2TPS - The Pre-Sequel content in Borderlands 2, with an in-game installer.

Architecture: ../../DESIGN.md. Save strategy: ../../docs/save-library.md. Build plan: ../../BUILD.md.

A shared `core` + toggleable `modules`; the installer builds only what the player picks, from their own copy of
The Pre-Sequel. Save strategy is the cheap one: the native save + consolidation (BL2's own serializer does the
save/load; no sidecar).

Phase 0 skeleton: the mod loads and logs. The core (save-layout owner, converter, installer) lands in Phase 1,
and the first content modules (cryo, baroness, fragtrap) after that - see BUILD.md.
"""

from __future__ import annotations

import os
from pathlib import Path

# The in-game entry runs only when the SDK is present. Importing this package WITHOUT the SDK is deliberately
# supported: the converter (`core.converter`) is pure build tooling that must stay offline-runnable for dev,
# tests, and the packager - so a bare `import bl2tps.core.converter` outside the game must not drag in unrealsdk.
try:
    import unrealsdk
    from mods_base import build_mod
except ModuleNotFoundError:
    unrealsdk = None  # type: ignore[assignment]


def _bootstrap() -> object:
    """Put the mod together: core infrastructure + every registered content module + the installer.

    Importing a module registers its `Module` with core; the installer builds a MODS-menu toggle per module and
    builds only the ticked ones from the player's TPS. The one-time setup (core/setup.py) runs each enabled
    module's steps - its objects, packages and items - before any save is read.
    """
    from mods_base import hook  # noqa: PLC0415
    from unrealsdk.hooks import Type  # noqa: PLC0415

    from .core import actionskill, aster, audio, behaviours, coop, dicecrits, tpsattributes, tpsdamage, netobjects, skillicons, converter, installer, kernel, later, looks, modules, natives, particles, roster, setup, skilldamage, skillevents, timers  # noqa: PLC0415,E501,F401 - behaviours/skillevents register their handlers
    from .core.converter import character  # noqa: PLC0415
    from .core.setup import Step  # noqa: PLC0415
    from .modules import athena, baroness, cryo, fragtrap, jack, nisha, wilhelm  # noqa: PLC0415, F401 - registers them

    def _log(msg: str) -> None:
        unrealsdk.logging.info(f"[BL2TPS] {msg}")

    # Un-abstract BL2's base ActionSkill at mod load, before ANY character load (including the boot auto-load of
    # the last-played character, which a setup-step trigger doesn't reliably beat). Every renamed TPS action skill
    # (Cold as Ice, Wolf & Saint, ...) needs it; writing the flag once here is the robust guard. Idempotent.
    try:
        actionskill.allow_base_class()
    except Exception as ex:  # noqa: BLE001 - never block the mod's load over it
        _log(f"allow_base_class at load: {type(ex).__name__}: {ex}")

    # Co-op: the files of blank objects (core/netobjects.py) are written by the converter's blankpackage module.
    netobjects.tool = lambda: converter.engine("blankpackage")[0]

    # A from-scratch hunter is listed only while his module is ticked (his built files stay until removed).
    roster.set_enabled_check(lambda key: key in installer.enabled_keys())

    @hook("WillowGame.FrontendGFxMovie:Start", Type.POST)
    def _on_menu(*_a: object) -> None:
        _log(f"v{__version__} ready (main or pause menu).")

    # The one-time setup: core materials + every enabled module's steps (objects/packages/looks/items), run
    # before a save is read. A generic trigger runs it at the menu, before a load, and at a map start - so it
    # fires for whatever content is enabled, not only when the Baroness roster asks (as in standalone Aurelia).
    # The skill-damage curves before any package loads and again after (core/skilldamage.py: the first copy in
    # memory is every character's, so it must carry BL2's formula whichever package brought it).
    # Each enabled hunter's TPS-only behaviours (stand-ins in his files) are run by core/natives.py, with the settings
    # his build wrote next to his packages.
    def _natives_files() -> list[Path]:
        root = Path.cwd().parents[1]
        found = (root / converter.COOKED / character.natives_file(key) for key in sorted(installer.enabled_keys()))
        return [path for path in found if path.is_file()]

    natives.use_files(_natives_files)
    from .modules.baroness import slam  # noqa: PLC0415 - the slam tells the TPS hunters' skills of each hit
    if skillevents.slam_hit not in slam.HIT_LISTENERS:
        slam.HIT_LISTENERS.append(skillevents.slam_hit)

    setup.use(Step("objects", "skill damage curves", skilldamage.ensure_curves),
              Step("objects", "TPS-only skill attributes", tpsattributes.ensure),
              Step("materials", "particle materials", particles.start),
              *(step for module in modules.modules() for step in module.steps),
              Step("world", "skill damage curves, after the packages", skilldamage.ensure_curves),
              Step("world", "TPS behaviours wired", natives.prepare),
              Step("world", "TPS slam and laser damage events off the hunters' skills", skillevents.strip_unfiltered),
              Step("world", "the TPS hunters' skill icons", skillicons.prepare),
              # last of the items, every session in the same place: a save names an item by its place (core/aster.py)
              Step("records", "the hunters' Dragon Keep class mods", aster.build, needed=True),
              Step("records", "the mod's packages' names for other players' games", coop.load_cache))

    @hook("WillowGame.FrontendGFxMovie:Start")
    @hook("WillowGame.WillowSaveGameManager:BeginLoadGame")
    @hook("WillowGame.WillowPlayerController:StartupLoadLastSaveGame")
    @hook("WillowGame.WillowPlayerController:LoadGame")
    @hook("Engine.WorldInfo:NotifyMatchStarted")
    def _run_setup(*_a: object) -> None:
        # Runs BEFORE each load (PRE) so a module's objects-phase steps - e.g. un-abstracting ActionSkill for a
        # renamed action skill - are in place before the native load builds those objects. StartupLoadLastSaveGame
        # is the boot auto-load of the last-played character; without it the game fatally errored on Cold as Ice.
        setup.run()

    def _on_disable() -> None:
        for stop in (particles.stop, later.stop, timers.stop, cryo.guns.stop):   # timers: tether ticks, VaultHunter.EXE's start
            try:
                stop()
            except Exception as ex:  # noqa: BLE001 - each on its own
                _log(f"disable: {type(ex).__name__}: {ex}")
        try:
            cryo.element.release_all()
        except Exception:  # noqa: BLE001
            pass
        _log("switched off: restart the game to take out what it built.")

    from .core import commands  # noqa: PLC0415

    built = build_mod(
        options=installer.options(),
        hooks=[_on_menu, _run_setup, *roster.HOOKS, *skilldamage.HOOKS, *kernel.HOOKS, *timers.HOOKS, *natives.HOOKS,
               *skillevents.HOOKS, *dicecrits.HOOKS, *tpsdamage.HOOKS, *looks.HOOKS, *audio.HOOKS, *skillicons.HOOKS,
               *particles.HOOKS, *later.HOOKS, *behaviours.HOOKS,
               *installer.hooks()],
        commands=[*installer.COMMANDS, commands.vh],      # the installer's, and the players' (core/commands.py)
        on_disable=_on_disable,
    )
    from .core import net  # noqa: PLC0415
    net.listen(built)                   # the modules' messages between the players' games (core/net.py)
    # After build_mod the toggles hold their saved values. Build/register the enabled set from the player's TPS
    # (apply_pending/finish_uninstall happen here too, before the game opens built files).
    try:
        installer.at_load(check=built.is_enabled)
    except Exception as ex:  # noqa: BLE001 - a build problem must never block the mod from loading
        _log(f"at_load: {type(ex).__name__}: {ex}")
    # Enable once on a fresh install (no settings file yet), as Aurelia/Doppelganger do.
    if built.settings_file is not None and not built.settings_file.exists() and not built.is_enabled:
        built.enable()
    _log(f"v{__version__} loaded; {len(modules.modules())} modules registered "
         f"({', '.join(m.key for m in modules.modules())}).")
    return built


# BL2TPS_NO_BOOTSTRAP lets dev tooling import the package (and its submodules) without running the in-game
# bootstrap - importing a submodule runs this package __init__, and the offline import-check must not start a
# build. In the real game the var is unset, so the mod loads normally.
if unrealsdk is not None and not os.environ.get("BL2TPS_NO_BOOTSTRAP"):
    mod = _bootstrap()
