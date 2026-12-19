"""The TPS hunters' voices and sound effects: their packs in our DLC folder, opened by the game (the Baroness's
modules/baroness/audio.py, generalised to every hunter in one folder).

Each hunter's banks keep their TPS names (`<his pawn-data file>_SFX`, `_Voice`) and live in `DLC/BL2TPS/Compat/Audio`
as `Audio_Banks_<DLCName>.pck` and `Audio_Streaming_<DLCName>.pck`, plain and per language (built from the player's
TPS by converter/hunteraudio.py). What the Baroness measured, and this keeps to:
- a DLC folder's packs are mapped (their paths recorded) when the folder's bundle is installed; our bundle is added
  to the enumerator's list in the InstallAllDLC PRE hook, made from Gaige's (`tulip`) with our name and files;
- mapped isn't opened: the game opens audio packs once, when that startup install finishes, for every DLC package
  definition in memory then (`Audio_Banks_<DLCName>.pck`). So each hunter's package definition is made in that PRE
  hook (roster.ensure_package_def), before the install;
- a character package's banks are loaded by name when the engine loads it as the player's pawn data, and its AkEvents
  bound to them (`AkEvent.RequiredBank`); bind() keeps them so for events loaded or reset since;
- the startup scan flags a DLC folder the game doesn't know as corrupt: our entry is made clean before the install and
  kept out of the rejected list (the "Corrupt File" dialog).
"""

from __future__ import annotations

import copy
import re
import struct
import time
from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from . import maps, roster

DLC_NAME = "bl2tps"            # the bundle's content name (contver.bin's)
FOLDER = "BL2TPS"
FRIENDLY_NAME = "BL2TPS"
TEMPLATE = "tulip"             # Gaige's compatibility bundle: the version stamps and content types we copy
LICENSE_MASK = roster.LICENSE_MASK
BANK_SUFFIXES = ("SFX", "Voice")
RESULTS = ("Success", "InvalidNameInfo", "InvalidEngineVersion", "CookedGuidMismatch", "CorruptContent",
           "UnknownFailure", "CannotInstallCompatibility", "CompatibilityContentNotInstalled",
           "UnlicensedNamedContent")
HIRC_EVENT = 4

_start = time.monotonic()
_installed_via: str | None = None
_pending = False
_early_banks: list[str] = []
_event_banks: dict[str, dict[int, str]] = {}      # hunter key -> event id -> "SFX"/"Voice"
_event_paths: dict[str, list[str]] = {}
_warned: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] audio ({time.monotonic() - _start:6.1f}s): {msg}")


def _log_once(key: str, msg: str) -> None:
    if key not in _warned:
        _warned.add(key)
        _log(msg)


def compat_dir() -> Path:
    return Path.cwd().parents[1] / "DLC" / FOLDER / "Compat"


def character_file(config: roster.RosterConfig) -> str:
    """His pawn-data file, which his banks are named after."""
    return config.pawn_path.split(".")[0] + "_SF"


def has_audio(config: roster.RosterConfig) -> bool:
    return (compat_dir() / "Audio" / f"Audio_Banks_{config.dlc_name}.pck").is_file()


def hunters() -> list[roster.RosterConfig]:
    """The ticked hunters whose packs are built."""
    return [c for c in roster.enabled_configs() if has_audio(c)]


def present() -> bool:
    return bool(hunters())


def installed() -> bool:
    return _installed_via is not None


def _result_name(value: Any) -> str:
    n = int(value)
    return RESULTS[n] if 0 <= n < len(RESULTS) else str(n)


def _live(cls: str) -> UObject | None:
    for obj in unrealsdk.find_all(cls, exact=False):
        if not obj.Name.startswith("Default__"):
            return obj
    return None


# ---------------------------------------------------------------- the bundle
def _content_name(entry: Any) -> str:
    try:
        return str(entry.NameInfo.ContentName).lower()
    except AttributeError:
        return str(getattr(entry, "ContentName", "")).lower()


def _find(entries: Any, name: str) -> tuple[int, Any] | tuple[None, None]:
    for i, entry in enumerate(entries):
        if _content_name(entry) == name:
            return i, entry
    return None, None


def _bundle_type() -> Any:
    func = unrealsdk.find_object("Function", "Engine.DownloadableContentManager:InstallNamedDLC")
    return func._find_prop("NamedDLCBundle").Struct


def _our_path(template: Any) -> tuple[str, str]:
    path = str(template.ContentPath) if template is not None else ""
    ours = re.sub(rf"(?i)([\\/]){TEMPLATE}([\\/])", rf"\g<1>{FOLDER}\g<2>", path, count=1)
    if not path or ours == path:
        return f"../../DLC/{FOLDER}\\Compat", "\\"
    sep = "\\"
    for f in template.ContentFiles:
        f = str(f)
        if f.startswith(path) and len(f) > len(path):
            sep = f[len(path)]
            break
    return ours, sep


def _files() -> list[str]:
    root = compat_dir()
    return sorted(str(p.relative_to(root)).replace("/", "\\") for p in root.rglob("*") if p.is_file())


def make_bundle(template: Any, scanned: Any = None) -> WrappedStruct:
    """Our bundle: the template's stamps and types, our name, path and files, no packages."""
    bundle = WrappedStruct(_bundle_type())
    source = template if template is not None else scanned
    if source is None:
        raise RuntimeError(f"no '{TEMPLATE}' bundle to copy the version stamps from")
    info = copy.copy(source.NameInfo)
    info.ContentName = DLC_NAME
    bundle.NameInfo = info
    for field in ("NamedContentType", "ContentType", "UserIndex", "DeviceID"):
        setattr(bundle, field, getattr(source, field))
    bundle.LicenseMask = LICENSE_MASK
    bundle.bIsCorrupt = False
    bundle.FriendlyName = FRIENDLY_NAME
    if scanned is not None and str(scanned.ContentPath):
        path, sep = str(scanned.ContentPath), "\\"
        for f in scanned.ContentFiles:
            f = str(f)
            if f.startswith(path) and len(f) > len(path):
                sep = f[len(path)]
                break
    else:
        path, sep = _our_path(template)
    bundle.ContentPath = path
    bundle.ContentFiles = [f"{path}{sep}{rel}" for rel in _files()]
    bundle.ContentPackages = []
    return bundle


def _describe(entry: Any) -> str:
    try:
        files = [str(f) for f in entry.ContentFiles]
        return (f"name={_content_name(entry)!r} corrupt={bool(entry.bIsCorrupt)} licence={int(entry.LicenseMask)} "
                f"path={str(entry.ContentPath)!r} files={len(files)}")
    except Exception as ex:  # noqa: BLE001 - diagnostics only
        return f"<unreadable: {ex}>"


# ---------------------------------------------------------------- installing
def _record() -> str:
    manager = _live("DownloadableContentManager")
    if manager is None:
        return "no DLC manager"
    _, entry = _find(manager.InstalledContent, DLC_NAME)
    if entry is not None:
        return "installed"
    for entry in manager.RejectedContent:
        if _content_name(entry) == DLC_NAME:
            return f"rejected ({_result_name(entry.Result)})"
    return "none"


def _forget_rejection() -> None:
    """Keep our folder out of the rejected list (written anew from copies: the SDK's delete frees a live entry's
    strings, the Baroness's RESEARCH 6.57)."""
    manager = _live("DownloadableContentManager")
    if manager is None:
        return
    rejected = manager.RejectedContent
    ours = [_result_name(entry.Result) for entry in rejected if _content_name(entry) == DLC_NAME]
    if not ours:
        return
    manager.RejectedContent = [copy.copy(entry) for entry in rejected if _content_name(entry) != DLC_NAME]
    for why in ours:
        _log(f"removed our folder from the rejected content ({why})")


def _installed_now(via: str) -> None:
    global _installed_via  # noqa: PLW0603
    _installed_via = via
    _early_banks.clear()
    _early_banks.extend(name for c in hunters() for name in (_bank(c, s) for s in BANK_SUFFIXES) if name is not None)
    if _early_banks:
        _log(f"installed via {via}, but these banks were made before it: {_early_banks}; they stay empty until the "
             "game restarts")
    else:
        _log(f"installed via {via}")


def install_now(why: str) -> bool:
    """Hand our bundle straight to the DLC manager (when InstallAllDLC hasn't run, or failed us). Logged, not shown."""
    if installed() or not present():
        return installed()
    manager = _live("DownloadableContentManager")
    if manager is None:
        _log_once("no manager", f"no DLC manager yet ({why}); not installing")
        return False
    enumerator = _live("DownloadableContentEnumerator")
    template = None
    if enumerator is not None:
        _, template = _find(enumerator.NamedDLCCompatibilityBundles, TEMPLATE)
        template = copy.copy(template) if template is not None else None
    try:
        for route in ("InstallNamedDLC", "InstallCompatibilityDLC"):
            result = getattr(manager, route)(make_bundle(template))
            _log(f"{route} ({why}) -> {_result_name(result)}")
            if int(result) == 0:
                _installed_now(route)
                _log("the hunters' packs are mapped but the game opens packs only at its startup install: their "
                     "sounds stay silent until the game restarts")
                break
    except Exception as ex:  # noqa: BLE001 - never break the load that asked for it
        _log(f"install failed ({why}): {type(ex).__name__}: {ex}")
    _forget_rejection()
    return installed()


def _check_record(via: str) -> bool:
    if _record() == "installed":
        _installed_now(via)
        return True
    return False


def ensure_installed(why: str) -> None:
    """Called right before a hunter's package loads: the packs must be mapped first."""
    if present() and not installed() and not _check_record("InstallAllDLC"):
        install_now(why)


def _hunter_of(name: Any) -> roster.RosterConfig | None:
    stem = str(name).split(".")[0]
    for config in hunters():
        if stem in (character_file(config), character_file(config).removesuffix("_SF")):
            return config
    return None


@hook("Engine.DownloadableContentEnumerator:InstallAllDLC", Type.PRE)
@hook("WillowGame.DevelopmentDownloadableContentEnumerator:InstallAllDLC", Type.PRE)
def _before_install_all(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    global _pending  # noqa: PLW0603
    if not present():
        return
    try:
        bundles = obj.NamedDLCCompatibilityBundles
        index, scanned = _find(bundles, DLC_NAME)
        if scanned is not None:
            _log(f"the startup scan lists our folder: {_describe(scanned)}")
        if installed():
            if index is not None:
                obj.NamedDLCCompatibilityBundles = [copy.copy(b) for i, b in enumerate(bundles) if i != index]
                _log("dropped the scan's entry for our folder (already installed)")
            return
        _, template = _find(bundles, TEMPLATE)
        bundle = make_bundle(template, scanned)
        if index is not None:
            bundles[index] = bundle
        else:
            bundles.append(bundle)
        _pending = True
        _log(f"our bundle is in the install list ({len(bundles)} compatibility bundles): {_describe(bundle)}")
    except Exception as ex:  # noqa: BLE001 - the game's own DLC must install regardless
        _log(f"could not add our bundle before InstallAllDLC: {type(ex).__name__}: {ex}")
    for config in hunters():
        try:
            package_def = roster.ensure_package_def(config)
            _log(f"{config.key}: package definition ready for the install (DLCName {package_def.DLCName})")
        except Exception as ex:  # noqa: BLE001 - the game's own DLC must install regardless
            _log(f"{config.key}: could not make his package definition before InstallAllDLC: {type(ex).__name__}: {ex}")


@hook("Engine.DownloadableContentEnumerator:InstallAllDLC", Type.POST)
@hook("WillowGame.DevelopmentDownloadableContentEnumerator:InstallAllDLC", Type.POST)
def _after_install_all(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    global _pending  # noqa: PLW0603
    if not _pending:
        return
    _pending = False
    if _check_record("InstallAllDLC"):
        return
    record = _record()
    _log(f"InstallAllDLC left our folder {record}")
    if record.startswith("rejected"):
        install_now("after InstallAllDLC")


@hook("WillowGame.WillowPlayerPawnDataManager:LoadDataPackage", Type.PRE)
def _before_data(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _hunter_of(args.PackageName) is not None:
        ensure_installed("LoadDataPackage")


@hook("WillowGame.WillowPlayerPawnDataManager:LoadDataPackageAsync", Type.PRE)
@hook("WillowGame.WillowPlayerPawnDataManager:LoadDataPackageAsyncNoCallback", Type.PRE)
def _before_data_async(_obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> None:
    if _hunter_of(args.PawnDataPath) is not None:
        ensure_installed(func.func.Name)


@hook("WillowGame.WillowPlayerPawnDataManager:LoadDataPackage", Type.POST)
def _after_data(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    config = _hunter_of(args.PackageName)
    if installed() and config is not None:
        bind(config)


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_level_start(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if installed():
        for config in hunters():
            bind(config, quiet=True)


# ---------------------------------------------------------------- banks and events
def _fnv1(name: str) -> int:
    h = 2166136261
    for b in name.lower().encode("utf-8"):
        h = (h * 16777619) & 0xFFFFFFFF
        h ^= b
    return h


def _read_bank(pck: Path, bank_id: int) -> bytes | None:
    """One bank's bytes from an AKPK file (our packs are small: a hunter's own banks)."""
    data = pck.read_bytes()
    if data[:4] != b"AKPK":
        return None
    table = 28 + struct.unpack_from("<I", data, 12)[0]
    for i in range(struct.unpack_from("<I", data, table)[0]):
        fid, block, size, start, _lang = struct.unpack_from("<5I", data, table + 4 + 20 * i)
        if fid == bank_id:
            return data[start * block:start * block + size]
    return None


def _hirc_ids(bank: bytes, kind: int) -> set[int]:
    p = 0
    while p + 8 <= len(bank):
        size = struct.unpack_from("<I", bank, p + 4)[0]
        if bank[p:p + 4] == b"HIRC":
            q, out = p + 12, set()
            for _ in range(struct.unpack_from("<I", bank, p + 8)[0]):
                body = struct.unpack_from("<I", bank, q + 1)[0]
                if bank[q] == kind:
                    out.add(struct.unpack_from("<I", bank, q + 5)[0])
                q += 5 + body
            return out
        p += 8 + size
    return set()


def event_banks(config: roster.RosterConfig) -> dict[int, str]:
    """Wwise event id -> the bank of his that defines it ("SFX" or "Voice"), read from our packs."""
    if config.key not in _event_banks:
        audio = compat_dir() / "Audio"
        name = f"Audio_Banks_{config.dlc_name}.pck"
        voice = next(iter(sorted(audio.glob(f"*/{name}"))), None)
        found: dict[int, str] = {}
        for suffix, pck in (("SFX", audio / name), ("Voice", voice)):
            try:
                bank = _read_bank(pck, _fnv1(f"{character_file(config)}_{suffix}")) if pck is not None else None
            except OSError as ex:
                _log(f"could not read {pck}: {ex}")
                bank = None
            for event_id in _hirc_ids(bank, HIRC_EVENT) if bank else ():
                found.setdefault(event_id, suffix)
        _event_banks[config.key] = found
    return _event_banks[config.key]


def _bank_object(config: roster.RosterConfig, suffix: str) -> UObject | None:
    name = f"{character_file(config)}_{suffix}"
    try:
        return unrealsdk.find_object("AkBank", f"Transient.{name}")
    except ValueError:
        pass
    for bank in unrealsdk.find_all("AkBank", exact=False):
        if bank.Name == name:
            return bank
    return None


def _bank(config: roster.RosterConfig, suffix: str) -> str | None:
    bank = _bank_object(config, suffix)
    return bank._path_name() if bank is not None else None


def _his_events(config: roster.RosterConfig, full: bool) -> list[UObject]:
    ids = event_banks(config)
    if full or not _event_paths.get(config.key):          # a sweep that found none (before his package) is no answer
        events = [e for e in unrealsdk.find_all("AkEvent", exact=False) if (int(e.ShortId) & 0xFFFFFFFF) in ids]
        _event_paths[config.key] = [e._path_name() for e in events]
        return events
    events = []
    for path in _event_paths[config.key]:
        try:
            events.append(unrealsdk.find_object("AkEvent", path))
        except ValueError:
            pass
    return events


def bind(config: roster.RosterConfig, quiet: bool = False, full: bool = False) -> dict[str, int]:
    """Point each of his AkEvents' RequiredBank at the engine's bank object."""
    counts = {"bound": 0, "kept": 0, "no bank yet": 0}
    ids = event_banks(config)
    if not ids:
        return counts
    banks = {suffix: _bank_object(config, suffix) for suffix in BANK_SUFFIXES}
    for event in _his_events(config, full):
        bank = banks.get(ids.get(int(event.ShortId) & 0xFFFFFFFF, ""))
        if bank is None:
            counts["no bank yet"] += 1
        elif event.RequiredBank is not None and event.RequiredBank._path_name() == bank._path_name():
            counts["kept"] += 1
        else:
            event.RequiredBank = bank
            counts["bound"] += 1
    if not quiet or counts["bound"]:
        _log(f"{config.key}: events {counts}")
    return counts


# ---------------------------------------------------------------- diagnostics
def status() -> list[str]:
    lines = [f"folder: {compat_dir()} ({'present' if present() else 'absent'}); hunters: "
             f"{[c.key for c in hunters()]}"]
    if not present():
        return lines
    lines.append(f"installed via: {_installed_via or 'not installed'}; manager record: {_record()}")
    if _early_banks:
        lines.append(f"banks made before the install (empty this session): {_early_banks}")
    for config in hunters():
        ids = event_banks(config)
        banks = {s: _bank_object(config, s) for s in BANK_SUFFIXES}
        per_bank: dict[str, int] = {}
        for event in _his_events(config, full=True):
            key = event.RequiredBank.Name if event.RequiredBank is not None else "None"
            per_bank[key] = per_bank.get(key, 0) + 1
        lines.append(f"{config.key}: {sum(v == 'SFX' for v in ids.values())} SFX + "
                     f"{sum(v == 'Voice' for v in ids.values())} Voice events; banks "
                     f"{ {s: (b.Name if b else None) for s, b in banks.items()} }; in memory by bank {per_bank}")
    return lines


HOOKS = (_before_install_all, _after_install_all, _before_data, _before_data_async, _after_data, _on_level_start)
