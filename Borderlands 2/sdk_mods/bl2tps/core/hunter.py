"""What every from-scratch vault hunter needs in place before a save is read (the Baroness's lessons, generalised).

A save names a hunter's skills by path, and his skills live only in his streaming package: read before that package
is loaded, every skill resolves to None and the next save drops his spent points (the Baroness, 2026-09-30). So each
hunter's module puts `streaming_step(config)` in its setup: his package is loaded before any save is read, through
the game's own pawn-data manager when there is one (the way it loads a character, which also makes his Wwise banks
from audio mapped at that moment), else with a plain SDK load, and his tree and body template are rooted for the
session (the tree keeps his skills resident; the template is what another player's game is sent his body as).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import get_pc
from unrealsdk.unreal import UObject

from . import actionskill, converter, explosionfx, hudslots, installer, kernel, looks, roster
from .converter import character
from .modules import Module, register_module
from .setup import Step

_RF_ROOTSET = 0x4000
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] hunter: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> None:
    flags = int(obj.ObjectFlags)
    if not flags & _RF_ROOTSET:
        obj.ObjectFlags = flags | _RF_ROOTSET


def _through_manager(package: str) -> bool:
    pc = get_pc(possibly_loading=True)
    manager = next((o for o in unrealsdk.find_all("WillowPlayerPawnDataManager", exact=False)
                    if not o.Name.startswith("Default__")), None)
    return pc is not None and manager is not None and bool(manager.LoadDataPackage(package, pc))


def _load_startup(config: roster.RosterConfig) -> None:
    """His objects from TPS's Startup.upk (converter/character.startup_targets), loaded BEFORE his streaming package:
    its imports of them resolve only to objects already in memory, and are None for good otherwise."""
    from .converter.character import (  # noqa: PLC0415
        dialog_file, looks_file, meshes_file, meter_file, startup_file, ui_file)

    cls = config.customization_outers[0].split(".")[-1] if config.customization_outers else ""
    names = (ui_file(config.key), meter_file(config.key), meshes_file(config.key), startup_file(config.key),
             dialog_file(config.key),
             *((looks_file(cls),) if cls else ()))                                       # every head and skin of his
    for name in names:
        if (Path.cwd().parents[1] / converter.COOKED / name).is_file():
            unrealsdk.load_package(name.removesuffix(".upk"))
            _log(f"{config.key}: loaded {name}")
    if cls:
        from . import looks  # noqa: PLC0415 - his look items TPS gives by mission, kept for the world drop
        looks.keep_look_items()


def _load_classmods(config: roster.RosterConfig) -> None:
    """His own class mods (core/classmods.py), after his skills: they name his skill attributes."""
    from . import classmods  # noqa: PLC0415

    try:
        if classmods.load(config.key):
            classmods.attach(config.key, roster.class_id_of(config))
    except Exception as ex:  # noqa: BLE001 - his class mods are an extra: never stop his load
        _log(f"{config.key}: his class mods aren't in ({type(ex).__name__}: {ex})")


def ensure_streaming(config: roster.RosterConfig, sounds: tuple[str, ...] = ()) -> bool:
    """His streaming package loaded (TPS's shared sounds he names made first, make_sounds), his tree and body
    template rooted. True when the tree is resident."""
    tree = _find("SkillTreeDefinition", config.skill_tree_path)
    if tree is None:
        made, tags = make_sounds(sounds), make_dialog(config.key)
        if made or tags:
            _log(f"{config.key}: made {made} of TPS's shared sounds and {tags} dialog tags")
        _load_startup(config)
        package = config.pawn_path.split(".")[0]
        how = "pawn-data manager" if _through_manager(package) else ""
        if _find("SkillTreeDefinition", config.skill_tree_path) is None:
            how = "SDK"
            unrealsdk.load_package(package + "_SF")
        tree = _find("SkillTreeDefinition", config.skill_tree_path)
        _log(f"{config.key}: loaded {package} ({how}): tree {'resident' if tree is not None else 'MISSING'}")
        if tree is not None:
            _load_classmods(config)
            filled = fill_borrowed()
            if filled:
                _log(f"{config.key}: {filled} of BL2's sounds his files borrow put in")
    if tree is None:
        return False
    _root(tree)
    pawn = _find("WillowPlayerPawn", config.pawn_path)
    if pawn is not None:
        _root(pawn)
    elif config.key not in _said:
        _said.add(config.key)
        _log(f"{config.key}: {config.pawn_path} isn't resident: other players' games won't be able to make his body")
    return True


def keep_resident(paths: tuple[str, ...]) -> list[str]:
    """Root objects of his package that only TPS-native properties referenced (BL2's classes drop those properties, so
    nothing holds them and the garbage collector takes them: Athena's shield projectile and special moves were gone
    by the time her action skill ran, 2026-10-18). Done right after his package loads; never by loading it again (a
    package loaded again while its objects are in use crashed the game). A path written `Class'path'` names the
    object of that class where two share a path (a movie and its picture). Returns the paths not found."""
    missing = []
    for path in paths:
        cls, _, rest = path.partition("'")
        try:
            _root(unrealsdk.find_object(cls, rest.rstrip("'")) if rest else unrealsdk.find_object("Object", path))
        except ValueError:
            missing.append(path)
    return missing


def streaming_step(config: roster.RosterConfig, check: Callable[[], bool] | None = None,
                   keep: tuple[str, ...] = (), sounds: tuple[str, ...] = ()) -> Step:
    """The setup step that loads his package before a save is read (packages phase; needed, so the setup waits for
    it), then roots `keep`. `check` (his module ticked and built) skips it otherwise."""
    def run() -> bool:
        if check is not None and not check():
            return True
        if not ensure_streaming(config, sounds):
            return False
        missing = keep_resident(keep)
        if missing:
            _log(f"{config.key}: not in the package, so not kept: {missing}")
        return True
    return Step("packages", f"{config.display_name}'s skills", run, guarded=True, needed=True)


def sounds_of(build: Any) -> tuple[str, ...]:
    """TPS's shared sounds his files name: every hunter's (converter/hunteraudio.py) and his build's own `SOUNDS`."""
    from .converter import hunteraudio  # noqa: PLC0415

    borrowed = getattr(build, "BORROWED_SOUNDS", {})
    _borrowed.update(borrowed)
    return (hunteraudio.SHARED_SOUNDS + tuple(getattr(build, "SOUNDS", ()))
            + tuple(f"{BORROWED_PACKAGE}.{name}" for name in dict.fromkeys(borrowed.values())))


# Sounds of BL2's own his files name (animations TPS took from BL2's hunters, whose notifies post BL2's events, and a
# body class's grenade throw):
# their AkEvents live in BL2's packages for those hunters (Axton's swings in his streaming package), so they are
# None in a game without that hunter, and the swing was silent. TPS's Startup_SFX has the same Wwise events: merged
# into his bank like his shared sounds, their AkEvents made in a package of ours (never in BL2's: its own load of
# them would meet ours), and put where they are empty (`fill_borrowed`). A build's BORROWED_SOUNDS maps (class, object
# path, property) to the event's object name.
BORROWED_PACKAGE = "BL2TPS_Sounds"
_borrowed: dict[tuple[str, str, str], str] = {}


def fill_borrowed() -> int:
    """The empty properties of `_borrowed` pointed at our AkEvents; how many were set."""
    filled = 0
    for (cls, path, prop), name in _borrowed.items():
        holder = _find(cls, path)
        event = _find("AkEvent", f"{BORROWED_PACKAGE}.{name}")
        if holder is not None and event is not None and getattr(holder, prop) is None:
            setattr(holder, prop, event)
            filled += 1
    return filled


def make_sounds(paths: tuple[str, ...]) -> int:
    """The AkEvents of TPS's shared sounds, made in memory under their TPS paths before his package loads: its imports
    of them resolve only to objects already in memory (as his Startup objects do), and BL2 has none of them. Their
    Wwise events are in his effects bank (the build merged them in); core/audio.py binds them to it. Returns how many
    were made."""
    made = 0
    for path in paths:
        if _find("AkEvent", path) is not None:
            continue
        outer_path, _, name = path.rpartition(".")
        event = unrealsdk.construct_object("AkEvent", _outer(outer_path), name)
        short = 2166136261
        for byte in name.removeprefix("Ak_").lower().encode("ascii"):      # Wwise's id: FNV-1 of the event's name
            short = ((short * 16777619) & 0xFFFFFFFF) ^ byte
        event.ShortId = short if short < 0x80000000 else short - 0x100000000
        _root(event)
        made += 1
    return made


def _outer(path: str) -> UObject | None:
    """The packages above an object at this path, found or made (rooted)."""
    outer, so_far = None, ""
    for part in path.split("."):
        so_far = f"{so_far}.{part}" if so_far else part
        found = _find("Package", so_far)
        outer = found if found is not None else unrealsdk.construct_object("Package", outer, part)
        _root(outer)
    return outer


def make_dialog(key: str) -> int:
    """The dialog tags his package names that aren't loaded, made under their TPS paths before it loads, with TPS's
    settings (his build wrote them: converter/natives_data.dialog_tags): his name tag, which his body class and his
    dialog group name him by, and the event tags his group answers. BL2 keeps its own tags in each class's package
    and TPS's aren't BL2's, so they were None (Wilhelm, Nisha and Athena had no name tag, 2026-10-18). A class package
    that loads later uses the ones already loaded, as cooked copies do (the Baroness's dialog.py). Returns how many
    were made."""
    import json  # noqa: PLC0415

    from .converter.character import natives_file  # noqa: PLC0415

    path = Path.cwd().parents[1] / converter.COOKED / natives_file(key)
    try:
        tags = json.loads(path.read_text(encoding="utf-8")).get("__dialog__", {})
    except (OSError, ValueError):
        return 0
    made = 0
    for tag_path, entry in tags.items():
        cls, values = entry.get("class"), entry.get("settings", {})
        if cls is None or _find(cls, tag_path) is not None:
            continue
        outer_path, _, name = tag_path.rpartition(".")
        tag = unrealsdk.construct_object(cls, _outer(outer_path), name)
        for field, value in values.items():
            if field == "Priority":
                tag.Priority = _find("GearboxDialogPriority", value) if value else None
            elif isinstance(value, (bool, int, float, str)) and field != "PortraitMovie":   # TPS's echo portrait UI
                try:
                    setattr(tag, field, value)
                except (AttributeError, TypeError, ValueError):
                    pass                                    # a field BL2's class lacks
        _root(tag)
        made += 1
    return made


def with_audio(config: roster.RosterConfig, build: Any) -> Callable[[Path, Path], list[Any]]:
    """His build targets, his sounds and voice (converter/hunteraudio.py): TPS's own packs, or, for a DLC hunter,
    `build.AUDIO_DLC` (his DLC's audio folder and its packs' suffix), and his own class mods (converter/classmods.py)."""
    from .converter import hunteraudio  # noqa: PLC0415

    source = getattr(build, "AUDIO_DLC", None)
    file = build.STREAMING.removesuffix(".upk")
    sounds = sounds_of(build)
    audio = (hunteraudio.dlc_targets(config.key, config.dlc_name, source[0], source[1], "audio", file, sounds)
             if source else hunteraudio.base_targets(config.key, config.dlc_name, file, "audio", sounds,
                                                     tuple(getattr(build, "VOICE_GROUPS", ()))))
    from .converter import classmods as classmod_build  # noqa: PLC0415 - his own class mods (core/classmods.py)

    converter.register_recipe_code(classmod_build.recipe_of(config.key), classmod_build.RECIPE_CODE)
    return character.combined(character.combined(build.targets, audio), classmod_build.targets(config.key))


def define(*, config: roster.RosterConfig, name: str, description: str, build: Any, hooks: tuple[Any, ...] = (),
           options: tuple[Any, ...] = (), steps: tuple[Step, ...] = (), keep: tuple[str, ...] = (),
           helpers: tuple[str, ...] = ()) -> Module:
    """A from-scratch vault hunter as a module: on the roster (core/roster.py), his action skill's class allowed
    (BL2's base ActionSkill is abstract), his streaming package in before any save is read, his build targets
    (`build.targets`, `build.PACK_MARKER`, `build.RECIPE`) and his sounds and voice (converter/hunteraudio.py; from
    `build.AUDIO_DLC`, a DLC folder and its pack suffix, for a DLC hunter), and his own hooks and steps. Off until
    ticked."""
    roster.add_character(config)
    kernel.add_helpers(helpers)              # his helpers' AI class prefixes: they get "Self" too (core/kernel.py)
    converter.register_recipe_code(build.RECIPE, ("tps2bl2", "upk", "staticmesh", "findexport", "props", "texdump",
                                                  "texcache", "upkextract"))     # his looks (character.look_targets)
    for recipe in (getattr(build, "STARTUP_RECIPE", None), getattr(build, "DIALOG_RECIPE", None),
                   getattr(build, "UI_RECIPE", None)):
        if recipe:
            converter.register_recipe_code(recipe, ("upkextract", "findexport", "upk", "staticmesh"))

    def files_in() -> bool:
        return config.key in installer.enabled_keys() and roster.installed(config, Path.cwd().parents[1])

    targets = with_audio(config, build)

    module = Module(
        key=config.key, name=name, description=description,
        pack_marker=build.PACK_MARKER, targets=targets, content=lambda: {},
        register=None, hooks=hooks, options=options,
        steps=(Step("objects", f"allow {config.display_name}'s action skill (un-abstract ActionSkill)",
                    actionskill.allow_base_class),
               streaming_step(config, files_in, keep, sounds_of(build)), *steps,
               Step("world", "his skills' HUD icons in BL2's places (core/hudslots.py)", hudslots.fit),
               Step("world", "his explosions' particles TPS's pack had (core/explosionfx.py)", explosionfx.fit),
               *((looks.step(config.display_name, config.usage, config.customization_outers,
                             lambda: roster.class_id_of(config)),) if config.usage else ())),
        kind="vault_hunter", default_on=True,        # every hunter on a fresh install (the user, 2026-10-21)
        joined=lambda: roster.has_tps_tree(config))
    register_module(module)
    return module
