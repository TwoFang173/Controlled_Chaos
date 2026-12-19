"""BL2TPS core: the in-game installer.

The one piece the player drives: a MODS-menu group with a toggle per content module (vault hunters, cryo, ...) and
the actions Build / update now, Remove unused files and Check BL2TPS. It builds,
from the player's own TPS, only what is ticked (`converter` registry), and only when the player asks.

What the 0.1.0 zip taught (the user's own game, 2026-10-21; core/health.py has the rest):
- **Nothing builds at start-up.** A launch that built held the boot up and then the game; now a start only finishes
  what an earlier session left (an uninstall, a file that waited for a restart, files to move aside) and, once the
  main menu is up, checks in the background what isn't built and says so in one notice.
- **A build is per character.** Files of another mod in one character's way stop that character, not the build.
- **A build shows its progress** on the left of the screen (`_progress`, drawn from the game's own thread each
  frame), and while it runs Python hands the game its turn sooner (`sys.setswitchinterval`): the 0.1.0 build took
  the game down to about 20 FPS.
- **Ticking a character doesn't build it**: it says to press Build / update now (ticking several used to start a
  build each, and none finished).
- **Remove unused files removes the unticked characters' files**, not everything (it used to uninstall all).

Load sequence (before the game opens any built file): finish an uninstall left from last session, swap in files
that waited for a restart, move aside files an adopting build couldn't move, wire the enabled modules' targets.
Nothing of the player's is ever overwritten: another mod's file in the way is moved aside, and kept.
"""

from __future__ import annotations

import sys
import threading
import time
from argparse import Namespace
from collections.abc import Callable
from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import BoolOption, ButtonOption, GroupedOption, command, get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from . import converter, health, modules

TITLE = "BL2 TPS Vault Hunters"            # the mod's name as players see it (was BL2TPS, 0.1.x)
RETRY_AFTER = (10.0, 30.0)       # seconds: what failed to build is retried, twice, before the player is told
WHY_LENGTH = 300
# While a build runs, Python offers the game its turn every half millisecond (the default, 5 ms, kept the game's
# own hooks waiting behind the converter: about 20 FPS on the user's laptop, 2026-10-21).
BUILD_SWITCH_INTERVAL = 0.0005
PROGRESS_EVERY = 0.25            # seconds between redraws of the progress line
BAR = 20                         # the progress line's bar, in characters

_notices: list[tuple[str, str]] = []
_lock = threading.Lock()
_thread: threading.Thread | None = None
# The toggles' on_change also fires while build_mod restores the saved settings, before at_load. Reacting then
# started a build that skipped the launch check and queued a "turned off" notice whose TrainingBox opened over the
# splash screen and held the game there for good (2026-10-17, four boots). Toggles count only once at_load has run.
_state: dict[str, Any] = {"loaded": False, "menu": False, "checked": False}
_progress: dict[str, Any] = {"active": False, "done": 0, "total": 0, "label": "", "t0": 0.0, "drawn": 0.0,
                             "hide": False, "what": ""}


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] installer: {msg}")


def game_root() -> Path:
    return Path.cwd().parents[1]          # the game runs from Binaries/Win32


def notify(message: str, title: str = TITLE) -> None:
    with _lock:
        _notices.append((title, message))


# ---------------------------------------------------------------- enable toggles (persisted options)
_toggles: dict[str, BoolOption] = {}


def _toggle_for(module: modules.Module) -> BoolOption:
    if module.key not in _toggles:
        _toggles[module.key] = BoolOption(
            module.name, module.default_on,
            description=module.description or f"Install {module.name} from your Pre-Sequel.",
            on_change=lambda _opt, _val: _on_toggle(module.key))
    return _toggles[module.key]


def enabled_keys() -> set[str]:
    """Every ticked module, plus the modules those depend on (pulled in automatically)."""
    ticked = {key for key, opt in _toggles.items() if opt.value}
    return modules.resolve_enabled(ticked)


def _short(module: modules.Module) -> str:
    return module.name.split(" (")[0]


def _on_toggle(key: str) -> None:
    """A toggle changed: pull in dependencies and rewire the converter registry. Nothing is built until the player
    asks (Build / update now)."""
    if not _state["loaded"]:
        return                            # the saved value being restored at load, not the player's change
    module = modules.get(key)
    if module is None:
        return
    opt = _toggles.get(key)
    on = bool(opt and opt.value)
    if on:                                # a module turned on pulls its dependencies on too
        for dep in module.depends:
            dep_opt = _toggles.get(dep)
            if dep_opt is not None and not dep_opt.value:
                dep_opt.value = True
    _wire_targets()
    _log(f"{module.name} {'ticked' if on else 'unticked'}")


def joined(key: str) -> bool:
    """The module is in this game: its own check (a character registered on BL2TPS's files), or, without one,
    whenever it is ticked."""
    module = modules.get(key)
    if module is None or key not in enabled_keys() or health.leaves_out(key):
        return False
    try:
        return module.joined() if module.joined is not None else True
    except Exception:  # noqa: BLE001 - a check that can't answer: not in the game
        return False


# ---------------------------------------------------------------- the converter registry
def _wire_targets() -> None:
    """Register the enabled modules' build targets with the converter; the plan is then exactly the enabled set.
    Re-wired whenever the enabled set changes."""
    converter.reset_registry()
    for key in enabled_keys():
        module = modules.get(key)
        if module is None or module.targets is None:
            continue
        converter.register_targets(_guarded_targets(module))
    from . import roster  # noqa: PLC0415 - it imports nothing of ours that imports this
    from .converter import hunteraudio  # noqa: PLC0415

    if roster.enabled_configs():         # the hunters' sound folder's configs (core/audio.py), once for them all
        converter.register_targets(hunteraudio.folder_configs(
            lambda: [(c.package_id, 1) for c in roster.enabled_configs()], "configs"))


def _guarded_targets(module: modules.Module) -> Any:
    """A provider that yields the module's targets, each tagged with the module, only when its DLC pack is present;
    otherwise none, with a one-time notice naming the missing pack."""
    said: set[str] = set()

    def provider(bl2: Path, tps: Path) -> list[converter.Target]:
        if module.pack_marker is not None and not converter.has_pack(tps, module.pack_marker):
            if module.key not in said:
                said.add(module.key)
                notify(f"{_short(module)} needs a Pre-Sequel add-on that isn't installed. Install it in your "
                       "Pre-Sequel, then build again.")
            return []
        targets = module.targets(bl2, tps) if module.targets else []
        for target in targets:
            target.module = module.key
        return targets
    return provider


# ---------------------------------------------------------------- at load
def at_load(check: bool = True) -> None:
    """Before the game opens any built file. Cheap: file moves the last session left, and the registry."""
    root = game_root()
    _run_step("uninstall", converter.finish_uninstall, root)
    _run_step("swapped in", converter.apply_pending, root)
    _run_step("moved aside", converter.apply_adopt, root)
    _wire_targets()
    _state["loaded"] = True
    if not check:
        _log("the mod is switched off: files aren't checked")


def _run_step(label: str, step: Any, root: Path) -> list[str]:
    try:
        lines = step(root)
    except Exception as ex:  # noqa: BLE001 - never block the mod's load
        _log(f"{label} step failed: {type(ex).__name__}: {ex}")
        return []
    for line in lines:
        _log(f"{label}: {line}")
    return lines


def _launch_check() -> None:
    """Once the main menu is up, in the background: what is ticked and not built, and what is left out. One notice,
    and only when there's something to do."""
    root = game_root()
    try:
        t0 = time.monotonic()
        found, how, counts = converter.check(root)
        _log(f"launch check: {time.monotonic() - t0:.2f}s")
    except Exception as ex:  # noqa: BLE001 - a check never stops the game
        _log(f"launch check failed: {type(ex).__name__}: {ex}")
        return
    parts = []
    left_out = health.skipped()
    if found is None and enabled_keys():
        parts.append(f"{TITLE} is built from your own copy of Borderlands: The Pre-Sequel, and it wasn't found "
                     f"({how}).\n\nSet its folder in the console:  tpsvh tps <its folder>")
    to_build, in_way = [], []
    for key in sorted(enabled_keys()):
        module = modules.get(key)
        if module is None or key in left_out:
            continue
        c = counts.get(key, {})
        if c.get("foreign"):
            in_way.append(_short(module))
        elif c.get("missing") or c.get("outdated"):
            to_build.append(_short(module))
    if to_build:
        parts.append(f"Not built yet: {', '.join(to_build)}.\nMods > {TITLE} > Build / update now builds them.")
    if in_way:
        parts.append(f"Another mod left files where {', '.join(in_way)} go: Build / update now moves them aside "
                     "and builds.")
    for key, why in sorted(left_out.items()):
        module = modules.get(key)
        if module is not None and key in enabled_keys():
            parts.append(f"{_short(module)} is left out: {why}.")
    if parts:
        notify("\n\n".join(parts))


# ---------------------------------------------------------------- work in the background, with progress
def running() -> bool:
    return _thread is not None and _thread.is_alive()


def _run(what: str, work: Callable[[], None]) -> str:
    global _thread  # noqa: PLW0603
    if running():
        return f"{TITLE} is busy ({_progress['what'] or 'working'}); try again when it's done"
    _thread = threading.Thread(target=work, name=f"bl2tps-{what}", daemon=True)
    _thread.start()
    return f"{what} started"


def _set_progress(done: int, total: int, label: str) -> None:
    _progress.update(done=done, total=total, label=label)


def _line() -> str:
    done, total = _progress["done"], max(_progress["total"], 1)
    filled = int(BAR * done / total)
    text = f"{TITLE}: {_progress['what']} {done}/{_progress['total']}  [{'#' * filled}{'-' * (BAR - filled)}]"
    elapsed = time.monotonic() - _progress["t0"]
    if 0 < done < total:
        text += f"  about {max(1, round(elapsed / done * (total - done) / 60))} min left"
    label = Path(_progress["label"]).name
    return f"{text}\n{label}" if label else text


def start(tps: Path | None = None) -> str:
    """Build what is ticked and not built, in the background, with the progress line on screen. Files another mod
    left where a character's go are moved aside (kept in sdk_mods/settings/bl2tps_replaced) - the player who had the
    standalone Aurelia mod got a build that stopped, not a fix (the user, 2026-10-22) - unless a mod for that
    character is switched on (health.skipped: then he is left out). So are DLC folders such mods left behind."""
    return _run("building", lambda: _build(tps))


def _build(tps: Path | None) -> None:
    root = game_root()
    adopt = True
    left_out = health.skipped()
    old_interval = sys.getswitchinterval()
    _progress.update(active=True, done=0, total=0, label="", t0=time.monotonic(), what="building")
    try:
        if not enabled_keys():
            notify("Nothing is ticked to build.")
            return
        sys.setswitchinterval(BUILD_SWITCH_INTERVAL)
        folders = health.leftovers(root)
        moved, held = converter.adopt_paths(root, [folder for folder, _owner in folders])
        for line in moved:
            _log(f"moved aside: {line}")
        report = converter.build(root, tps, adopt=adopt, log=_log, skip=frozenset(left_out),
                                 progress=_set_progress)
        built, pending = report.built, report.pending
        for pause in RETRY_AFTER:
            if not report.failed:
                break
            _log(f"{len(report.failed)} file(s) failed; retrying in {pause:.0f}s")
            time.sleep(pause)
            retry = converter.build(root, tps, adopt=adopt, log=_log, skip=frozenset(left_out),
                                    progress=_set_progress)
            retry.skipped.update(report.skipped)
            retry.deferred += report.deferred
            built, pending, report = built + retry.built, pending + retry.pending, retry
        report.built, report.pending = built, pending
        report.deferred += held
        _tell(report, left_out, [f"{folder} (left by {owner})" for folder, owner in folders])
    except converter.ConverterMissing as ex:
        notify(f"The mod's converter is missing, so content can't be built: {ex}")
    except Exception as ex:  # noqa: BLE001 - report, never take the game down
        _log(f"build failed: {type(ex).__name__}: {ex}")
        notify(f"Building failed: {type(ex).__name__}: {ex}\n\nThe console log has the details.")
    finally:
        sys.setswitchinterval(old_interval)
        _progress.update(active=False, hide=True)


def _tell(report: converter.Report, left_out: dict[str, str], folders: list[str] | None = None) -> None:
    if report.blocked and not report.built and not report.pending and not report.skipped:
        notify(f"Nothing was built: {report.blocked[0]}")            # The Pre-Sequel wasn't found
        return
    parts = []
    if report.built + report.pending > report.texts:
        count = report.built + report.pending
        files, them = ("file", "it") if count == 1 else ("files", "them")
        parts.append(f"Built from your Pre-Sequel: {count} {files}. Restart Borderlands 2 to play {them}.")
    elif not report.failed and not report.skipped:
        parts.append("Everything ticked is built already.")
    for key, why in sorted({**report.skipped, **left_out}.items()):
        module = modules.get(key)
        if module is not None and key in enabled_keys():
            parts.append(f"{_short(module)} wasn't built: {why}.")
    moved_files = sum(line.startswith("moved aside") for line in report.lines)
    if moved_files or folders:
        what = [f"{moved_files} file(s) another mod left where this mod's go"] if moved_files else []
        what += folders or []
        parts.append(f"Moved aside: {', '.join(what)}. They are kept in sdk_mods/settings/bl2tps_replaced.")
    if report.deferred:
        parts.append(f"{len(report.deferred)} of them are in use by the game: they are moved when it starts again. "
                     "Restart, then press Build / update now once more.")
    if report.failed:
        names = sorted({Path(out).name for out in report.failed})
        why = next(iter(report.errors.values()), "")
        parts.append(f"{len(report.failed)} file(s) could not be built: {', '.join(names[:3])}"
                     f"{' ...' if len(names) > 3 else ''}." + (f"\n\n{why[:WHY_LENGTH]}" if why else ""))
    if report.warnings and report.built:
        parts.append(f"{len(report.warnings)} of your TPS files differ from the tested version; if something "
                     "looks wrong, verify The Pre-Sequel's files in its launcher.")
    if parts:
        notify("\n\n".join(parts))


# ---------------------------------------------------------------- removing, checking
def remove_unused() -> str:
    """Remove the built files of what isn't ticked (all of them when nothing is), in the background."""
    return _run("removing", _remove)


def _remove() -> None:
    root = game_root()
    _progress.update(active=True, done=0, total=1, label="", t0=time.monotonic(), what="removing")
    try:
        keep: set[str] | None = None
        if enabled_keys():
            found, _how = converter.find_tps(near=root)
            manifest = converter.load_manifest(root)
            if found is None:                 # without TPS the plan can't be read: keep every ticked or untagged file
                keep = {rel for rel, record in manifest["files"].items()
                        if not record.get("module") or record.get("module") in enabled_keys()}
            else:
                keep = {target.out for target in converter.plan(root, found)}
        lines = converter.uninstall(root, keep)
        for line in lines:
            _log(f"remove: {line}")
        removed = sum(line.startswith("removed ") and "folder" not in line for line in lines)
        held = sum(line.startswith("in use") for line in lines)
        notify(f"{removed} built file(s) of unticked content removed"
               + (f"; {held} in use, removed at the next start" if held else "")
               + ". Your saves are untouched.")
    except Exception as ex:  # noqa: BLE001
        _log(f"remove failed: {type(ex).__name__}: {ex}")
        notify(f"Removing failed: {type(ex).__name__}: {ex}")
    finally:
        _progress.update(active=False, hide=True)


def check_now() -> str:
    """The health check (core/health.py), in the background; its answer comes as a notice."""
    def work() -> None:
        notify("\n".join(health.report(game_root())), title=f"{TITLE}: check")
    return _run("checking", work)


# ---------------------------------------------------------------- menu
_build_button = ButtonOption(
    "Build / update now", on_press=lambda _b: _log(start()),
    description="Builds what is ticked from your Pre-Sequel, here in the game; its progress shows on the left. "
                "Restart afterwards.")
_remove_button = ButtonOption(
    "Remove unused files", on_press=lambda _b: _log(remove_unused()),
    description="Removes the built files of what isn't ticked (untick everything to remove all). Saves are "
                "untouched.")
_check_button = ButtonOption(
    "Check the mod", on_press=lambda _b: _log(check_now()),
    description="Says, for each character, whether it is built and in this game, and what is in its way.")


def options() -> tuple[Any, ...]:
    """The installer's MODS-menu group: a toggle per module (grouped by kind) + the actions, plus every module's
    own options. Call after all modules are registered."""
    groups = {"vault_hunter": "Vault hunters", "element": "Elements", "weapons": "Weapons", "system": "Other"}
    children: list[Any] = []
    for kind, label in groups.items():
        toggles = [_toggle_for(m) for m in modules.modules() if m.kind == kind]
        if toggles:
            children.append(GroupedOption(label, toggles))
    actions = GroupedOption("Install", (_build_button, _remove_button, _check_button))
    module_options = [o for m in modules.modules() for o in m.options]
    return (GroupedOption(TITLE, [*children, actions]), *module_options)


def _split_console(line: str) -> list[str]:
    """The `bl2tps` console line: its first word, then the rest as one folder, quotes taken off. The SDK's own splitter
    is POSIX shlex, which eats a typed Windows path's backslashes (Aurelia's `_split_console`, 0.7.x)."""
    words = line.split(None, 1)
    if len(words) == 2:
        words[1] = words[1].strip().strip("\"'")
    return words


def _console_run(args: Namespace) -> None:
    if args.action == "tps":
        if not args.folder:
            _log("give your Pre-Sequel folder:  tpsvh tps <its folder>")
            return
        folder = Path(args.folder)
        if not folder.is_dir():
            _log(f"no folder {folder}: give the one with Binaries and WillowGame in it")
            return
        _log(start(tps=folder))     # the build records the folder: later starts use it on their own
    elif args.action == "check":
        for line in health.report(game_root()):
            _log(f"  {line}")
    else:
        _log(start())


def _command(name: str) -> Any:
    """`tpsvh` (and `bl2tps`, its name up to 0.1.2): build, check, or build from a Pre-Sequel folder."""
    cmd = command(name, _split_console, description=f"{TITLE}: build, check, or build from a Pre-Sequel folder.")(
        _console_run)
    cmd.add_argument("action", nargs="?", default="build", choices=("build", "check", "tps"),
                     help="build: build what is ticked. check: each character's state. tps: build from the "
                          "Pre-Sequel folder given after it.")
    cmd.add_argument("folder", nargs="?", default=None, help="with tps: your Pre-Sequel folder")
    return cmd


COMMANDS = (_command("tpsvh"), _command("bl2tps"))


def hooks() -> tuple[Any, ...]:
    """Every module's hooks, plus the installer's notice pump and progress line."""
    return (_menu_started, _show_notices, *(h for m in modules.modules() for h in m.hooks))


# ---------------------------------------------------------------- on screen
@hook("WillowGame.FrontendGFxMovie:Start", Type.POST)
def _menu_started(*_a: object) -> None:
    _state["menu"] = True
    if not _state["checked"] and _state["loaded"]:
        _state["checked"] = True                 # the first time the main menu is up: what needs building
        _run("checking", _launch_check)


@hook("WillowGame.WillowGameViewportClient:Tick")
def _show_notices(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _progress["active"] or _progress["hide"]:
        _draw_progress()
    # A TrainingBox is modal: never open one before the main menu is up (over the splash it held boot forever).
    if not _notices or not _state["menu"]:
        return
    pc = get_pc()
    if pc is None or pc.GFxUIManager is None:
        return
    with _lock:
        title, message = _notices.pop(0)
    try:
        from ui_utils import TrainingBox  # noqa: PLC0415 - the menu's own dependency
        TrainingBox(title=title, message=message).show()
    except Exception as ex:  # noqa: BLE001
        _log(f"notice not shown ({type(ex).__name__}: {ex})")
    _log(f"notice: {message}")


def _draw_progress() -> None:
    """The progress line on the left of the screen (the game's co-op message), from the game's own thread."""
    try:
        from ui_utils import hide_coop_message, show_coop_message  # noqa: PLC0415
        if _progress["hide"] and not _progress["active"]:
            _progress["hide"] = False
            hide_coop_message()
            return
        now = time.monotonic()
        if now - _progress["drawn"] < PROGRESS_EVERY or get_pc(possibly_loading=True) is None:
            return
        _progress["drawn"] = now
        show_coop_message(_line())
    except Exception as ex:  # noqa: BLE001 - looks only
        _progress.update(active=False, hide=False)
        _log(f"progress not shown ({type(ex).__name__}: {ex})")
