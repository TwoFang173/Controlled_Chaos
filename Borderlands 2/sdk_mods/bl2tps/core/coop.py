"""Co-op: the mod's packages named for other players' games (the Baroness's GUID cache, generalised).

A client that joins a game is sent the host's list of loaded packages and looks each one up, by name, in the GUID
caches it has loaded (the main game's and one per installed DLC). A name none of them knows is a package to download,
and the connection ends there ("Downloading package ... failed"). Every TPS hunter's packages are loaded at the start
of every game with the mod (core/hunter.py), whoever is played, so without a cache of the mod's own nobody could join
anyone running it. So the setup makes `GuidCache_bl2tps.upk` in the mod's settings folder from the build's package
files and the files of blank objects (the hunters' rosters, core/roster.py), and loads it, in every game: host and
guests alike. A cache is made again whenever one of its files is newer than it or its list of files changed.

The roster files are written here before they are first loaded (core/netobjects.write_file), so the very first
session's cache names their packages too.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import unrealsdk
from mods_base import SETTINGS_DIR

from . import converter, netobjects, roster

GUIDS = "GuidCache_bl2tps"              # as each of the game's own DLCs names its cache: GuidCache_<name>
_RF_ROOTSET = 0x4000
# A module's own files of blank objects (Aurelia's roster, modules/baroness): each a function giving them, written
# if need be. The cache is made before those files are loaded, so netobjects.files() alone doesn't name them.
FILE_SOURCES: list[Callable[[], list[Path]]] = []


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] co-op: {msg}")


def cache_file() -> Path:
    return SETTINGS_DIR / f"{GUIDS}.upk"


def roster_files() -> list[Path]:
    """Every enabled hunter's roster files of blank objects, written if need be (not loaded)."""
    out = []
    for config in roster.enabled_configs():
        for stem, names in roster.files(config):
            try:
                out.append(netobjects.write_file(stem, config.package_name, roster.specs(config), names))
            except Exception as ex:  # noqa: BLE001 - without it he plays alone
                _log(f"{config.key}: {stem}.upk can't be made ({type(ex).__name__}: {ex})")
    for source in FILE_SOURCES:
        try:
            out.extend(source())
        except Exception as ex:  # noqa: BLE001 - without them that module's hunter plays alone
            _log(f"{getattr(source, '__module__', source)}: its files can't be made ({type(ex).__name__}: {ex})")
    return out


def _later_files() -> list[Path]:
    """Files of the mod's that load after the cache, as they are on disk from an earlier session (the places file:
    its GUIDs come from its list alone, so last session's names are this one's unless the list changed; cover()
    makes up for a change)."""
    places = netobjects.file_of(netobjects.PLACES_FILE)
    return [places] if places.is_file() else []


def _package_files(root: Path) -> list[Path]:
    manifest = converter.load_manifest(root)
    return sorted(root / rel for rel in manifest.get("files", {}) if rel.endswith(".upk") and (root / rel).is_file())


def _make(root: Path, target: Path, files: list[Path]) -> str:
    """The packages' names and GUIDs in these files, without the names the game's own caches have."""
    (guidcache,) = converter.engine("guidcache")
    cooked = root / converter.COOKED
    stock = [cooked / "GuidCache.upk", cooked / "GuidCache_maingamerefs.upk",
             *sorted((root / "DLC").glob("*/Compat/Content/GuidCache_*.upk"))]
    known = {key[0].lower() for path in stock if path.is_file() for key in guidcache.read(path)}
    entries: dict[Any, bytes] = {}
    for path in files:
        try:
            for key, guid in guidcache.packages_of(path).items():
                if key[0].lower() not in known:
                    entries.setdefault(key, guid)
        except Exception as ex:  # noqa: BLE001 - one unreadable file leaves only its names out
            _log(f"{path.name}: its packages can't be read ({type(ex).__name__}: {ex})")
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(guidcache.build(entries, GUIDS))
    tmp.replace(target)
    return f"{len(entries)} names from {len(files)} files"


def loaded() -> bool:
    try:
        return unrealsdk.find_object("GuidCache", f"{GUIDS}.GuidCache") is not None
    except ValueError:
        return False


def load_cache() -> bool:
    """A setup step: the mod's GUID cache made (when the build or a roster file is newer, or it isn't there) and
    loaded, in every game. True once it is in the game (or nothing is built)."""
    root, target = Path.cwd().parents[1], cache_file()
    manifest = root / converter.MANIFEST
    if not manifest.is_file():
        return True                              # nothing is built: nothing of the mod's is loaded either
    try:
        # the files themselves, not the manifest: the converter writes that at every start
        files = sorted(set(_package_files(root) + roster_files() + netobjects.files() + _later_files()))
        # made again when a file is newer than it, or the list of files isn't the one it was made from (a file
        # added that is older than the cache: Aurelia's roster, 2026-10-19)
        listed = target.with_suffix(".txt")
        names = "|".join(p.name for p in files)
        if not target.is_file() or not listed.is_file() or listed.read_text(encoding="utf-8") != names or any(
                p.is_file() and p.stat().st_mtime_ns > target.stat().st_mtime_ns for p in files):
            try:
                _log(f"{target.name} made: {_make(root, target, files)}")
                listed.write_text(names, encoding="utf-8")
            except OSError as ex:
                if not target.is_file():
                    raise
                # another game of this folder has it open (two dev seats): the one there is loaded
                _log(f"{target.name} not made again ({type(ex).__name__}: {ex}): the one there is loaded")
        if not loaded():
            unrealsdk.load_package(str(target))
            cache = unrealsdk.find_object("GuidCache", f"{GUIDS}.GuidCache")
            for obj in (cache, cache.Outer):     # kept: nothing else holds it
                obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET
            _log(f"{target.name} loaded: other players' games can be joined, and this one by players with the mod")
    except Exception as ex:  # noqa: BLE001 - co-op is what is lost, never the game
        _log(f"the GUID cache can't be had ({type(ex).__name__}: {ex}): nobody can join, nor be joined")
    return True


def cover(path: Path) -> None:
    """A file of the mod's loaded after the cache (netobjects' places file, written new this session): the names it
    holds that no loaded cache has go into one more cache, `GuidCache_bl2tps_<stem>`, loaded now (a joining game asks
    every cache in memory when it joins, so one loaded late counts)."""
    if not loaded():
        return
    try:
        (guidcache,) = converter.engine("guidcache")
        known = {key[0].lower() for key in guidcache.read(cache_file())}
        left = {key: guid for key, guid in guidcache.packages_of(path).items() if key[0].lower() not in known}
        if not left:
            return
        name = f"{GUIDS}_{path.stem}"
        target = SETTINGS_DIR / f"{name}.upk"
        try:
            unrealsdk.find_object("GuidCache", f"{name}.GuidCache")
            _log(f"{path.name} changed after its own cache was loaded: other players can join from the next start")
            return
        except ValueError:
            pass
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(guidcache.build(left, name))
        tmp.replace(target)
        unrealsdk.load_package(str(target))
        cache = unrealsdk.find_object("GuidCache", f"{name}.GuidCache")
        for obj in (cache, cache.Outer):
            obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET
        _log(f"{target.name} made and loaded: {len(left)} names of {path.name}, new this session")
    except Exception as ex:  # noqa: BLE001 - co-op is what is lost, never the game
        _log(f"{path.name}'s names can't be cached ({type(ex).__name__}: {ex}): nobody can join until the next start")


netobjects.on_new_file.append(cover)


def status() -> list[str]:
    lines = [f"{GUIDS}: {'loaded' if loaded() else 'not loaded'} ({cache_file()})"]
    for config in roster.enabled_configs():
        lines.append(f"{config.key}: class objects {'have places' if roster.named(config) else 'have NO places'}")
    return lines + netobjects.status()
