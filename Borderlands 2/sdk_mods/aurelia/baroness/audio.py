"""Her voice and sound effects (M6; RESEARCH.md §6.17).

Her Wwise banks keep their TPS names and live in our own DLC folder, `DLC/Aurelia/Compat/Audio`, as
`Audio_*_aurelia.pck` (built from the player's TPS files by tools/audiobuild.py). How the engine gets to them
(RESEARCH.md §4.5, §6.17):
- a DLC folder's pck files are mapped (their paths recorded) when the folder's bundle is installed. The
  enumerator's InstallAllDLC hands its bundle lists to the DLC manager; a bundle can also go straight to
  InstallNamedDLC;
- **mapped isn't opened.** The game opens audio packs once, when that startup install finishes: for every DLC
  package definition in memory at that moment (it lists them with an object iterator) it opens
  `Audio_Banks_<DLCName>.pck` and `Audio_Streaming_<DLCName>.pck`, plain and localized (BL2's exe, read
  2026-10-03: the manager's InstallDLCs, then its completion at 0xf86170 -> 0xf7c5c0; RESEARCH.md §6.35). Our
  package definition used to be built at the main menu, after that: her packs were mapped and never opened, her
  banks were made empty, and every sound and line of hers was silent: the sound engine gave each of her events
  playing id 0 (measured; releases 0.1.0 to 0.3.2). So the definition is made in the InstallAllDLC PRE hook
  below, before the install (roster.ensure_package_def);
- a character package's banks are loaded by name, `<file>_SFX` and `<file>_Voice`, when the engine loads the
  package as the player's pawn data, and the package's AkEvents are bound to them (`AkEvent.RequiredBank`).
  A bank made while its pck isn't open stays empty for the session;
- the startup scan lists every folder in DLC/ and flags one the game doesn't know as corrupt
  (INSTALLDLC_RES_CorruptContent, which shows a "Corrupt File" dialog; measured in S1).

So, while the folder exists: our entry in the enumerator's compatibility list is made complete and clean before
InstallAllDLC runs, and our package definition exists by then; if her package is about to load before any
install, the bundle is installed right then (which maps her packs but can't open them: she is silent until a
restart, and the log says so); our folder is kept out of the rejected-content list; and her AkEvents are kept
bound to her banks. The bundle lists no packages: ours are loaded by the mod, and an install that lists resident
packages links them a second time.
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

from ..core import maps
from ..diagnostics import AUDIO_BYPASS_OPTION, log_debug

DLC_NAME = "aurelia"           # the bundle's content name, and the suffix of her pck files
FOLDER = "Aurelia"
FRIENDLY_NAME = "Aurelia"
TEMPLATE = "tulip"             # Gaige's compatibility bundle: the version stamps and content types we copy
LICENSE_MASK = 1               # the licence bit her content definitions ask for (roster.py: LicenseMask 1)
CHARACTER_FILE = "Crocus_Baroness_Streaming_SF"      # her pawn-data file; the engine names her banks after it
CHARACTER_PACKAGE = CHARACTER_FILE.removesuffix("_SF")
BANK_SUFFIXES = ("SFX", "Voice")
AUDIO_PACKAGE = f"Audio_Banks_{DLC_NAME}"
RESULTS = ("Success", "InvalidNameInfo", "InvalidEngineVersion", "CookedGuidMismatch", "CorruptContent",
           "UnknownFailure", "CannotInstallCompatibility", "CompatibilityContentNotInstalled",
           "UnlicensedNamedContent")
HIRC_EVENT = 4

_start = time.monotonic()
_installed_via: str | None = None       # how the bundle got installed, once it has
_pending = False                        # our entry is in the lists InstallAllDLC is installing
_early_banks: list[str] = []            # her bank objects that existed before the install (empty for the session)
_event_banks: dict[int, str] | None = None
_event_paths: list[str] | None = None   # her AkEvents found by the last full sweep
_warned: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] audio ({time.monotonic() - _start:6.1f}s): {msg}")


def _log_once(key: str, msg: str) -> None:
    if key not in _warned:
        _warned.add(key)
        _log(msg)


def compat_dir() -> Path:
    return Path.cwd().parents[1] / "DLC" / FOLDER / "Compat"


def present() -> bool:
    """Her audio is installed on disk (tools/audiobuild.py output copied into our DLC folder)."""
    return (compat_dir() / "Audio" / f"{AUDIO_PACKAGE}.pck").is_file()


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
    """Our ContentPath and the separator before file names, in the template's own spelling."""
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
    """Our bundle: the template's stamps and types, our name, path and files, no packages.

    If the startup scan listed our folder, its path spelling is kept; its flags and stamps are not (it flagged
    the folder corrupt)."""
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
                f"type={int(entry.NamedContentType)} engine={int(entry.NameInfo.EngineVersion)} "
                f"path={str(entry.ContentPath)!r} packages={len(entry.ContentPackages)} files={len(files)} "
                f"{files[:3]}{' ...' if len(files) > 3 else ''}")
    except Exception as ex:  # noqa: BLE001 - diagnostics only
        return f"<unreadable: {ex}>"


# ---------------------------------------------------------------- installing
def _record() -> str:
    """What the DLC manager has on file for our folder: installed, rejected (why), or nothing."""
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
    """Keep our folder out of the rejected list, which drives the "Corrupt File" dialog."""
    manager = _live("DownloadableContentManager")
    if manager is None:
        return
    rejected = manager.RejectedContent
    ours = [_result_name(entry.Result) for entry in rejected if _content_name(entry) == DLC_NAME]
    if not ours:
        return
    # The list is written anew from copies, not `del rejected[i]`: the SDK's delete (1.10.0) moves the later entries
    # down and then destroys the slot past the new end, a byte copy of the entry that is last now, and that entry's
    # strings are freed with it (RESEARCH.md §6.57).
    manager.RejectedContent = [copy.copy(entry) for entry in rejected if _content_name(entry) != DLC_NAME]
    for why in ours:
        _log(f"removed our folder from the rejected content ({why})")


def _installed_now(via: str) -> None:
    global _installed_via  # noqa: PLW0603
    _installed_via = via
    _early_banks.clear()
    _early_banks.extend(name for name in (_bank(s) for s in BANK_SUFFIXES) if name is not None)
    if _early_banks:
        _log(f"installed via {via}, but her banks were made before it: {_early_banks}; they stay empty "
             "until the game restarts")
    else:
        _log(f"installed via {via}")


def install_now(why: str) -> bool:
    """Hand our bundle straight to the DLC manager (the route for when InstallAllDLC hasn't run, or failed us).
    A failure is logged, not shown: the "Corrupt File" dialog would name our folder at every start while she
    still plays (silently)."""
    if AUDIO_BYPASS_OPTION.value:
        log_debug(f"audio integration bypass: InstallNow skipped ({why})")
        return False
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
        template = copy.copy(template) if template is not None else None      # ours: read again after an install call
    try:
        for route in ("InstallNamedDLC", "InstallCompatibilityDLC"):
            result = getattr(manager, route)(make_bundle(template))
            _log(f"{route} ({why}) -> {_result_name(result)}")
            if int(result) == 0:
                _installed_now(route)
                _log("her audio packs are mapped but the game opens packs only at its startup install: her sounds "
                     "stay silent until the game restarts")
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
    """Called right before her package loads: the pck files must be mapped first."""
    if AUDIO_BYPASS_OPTION.value:
        log_debug(f"audio integration bypass: bundle install skipped ({why})")
        return
    if present() and not installed() and not _check_record("InstallAllDLC"):
        install_now(why)


def _is_her(name: str) -> bool:
    return str(name).split(".")[0] in (CHARACTER_PACKAGE, CHARACTER_FILE)


@hook("Engine.DownloadableContentEnumerator:InstallAllDLC", Type.PRE)
@hook("WillowGame.DevelopmentDownloadableContentEnumerator:InstallAllDLC", Type.PRE)
def _before_install_all(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    global _pending  # noqa: PLW0603
    if not present() and not AUDIO_BYPASS_OPTION.value:
        return
    if AUDIO_BYPASS_OPTION.value:
        try:
            bundles = obj.NamedDLCCompatibilityBundles
            index, _scanned = _find(bundles, DLC_NAME)
            if index is not None:
                obj.NamedDLCCompatibilityBundles = [
                    copy.copy(bundle) for i, bundle in enumerate(bundles) if i != index
                ]
            log_debug(
                f"audio integration bypass: excluded Aurelia's compatibility bundle "
                f"from InstallAllDLC (entry_removed={index is not None})"
            )
        except Exception as ex:  # noqa: BLE001 - the game's own DLC must install regardless
            _log(f"could not exclude the audio bundle in diagnostic bypass: {type(ex).__name__}: {ex}")
        try:
            from . import roster  # noqa: PLC0415 - it imports this module
            package_def = roster.ensure_package_def()
            _log(f"our package definition exists for the install: {package_def._path_name()} "
                 f"(DLCName {package_def.DLCName})")
        except Exception as ex:  # noqa: BLE001 - the game's own DLC must install regardless
            _log(f"could not make our package definition before InstallAllDLC: {type(ex).__name__}: {ex}")
        return
    try:
        bundles = obj.NamedDLCCompatibilityBundles
        index, scanned = _find(bundles, DLC_NAME)
        if scanned is not None:
            _log(f"the startup scan lists our folder: {_describe(scanned)}")
        if installed():
            if index is not None:
                # written anew from copies, not `del bundles[index]` (see _forget_rejection)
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
    try:
        from . import roster  # noqa: PLC0415 - it imports this module
        package_def = roster.ensure_package_def()
        _log(f"our package definition exists for the install: {package_def._path_name()} (DLCName {package_def.DLCName})")
    except Exception as ex:  # noqa: BLE001 - the game's own DLC must install regardless
        _log(f"could not make our package definition before InstallAllDLC: {type(ex).__name__}: {ex}")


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
    # "none": the install may still be running (the manager can install asynchronously); the record is checked
    # again before her package loads.


@hook("WillowGame.WillowPlayerPawnDataManager:LoadDataPackage", Type.PRE)
def _before_her_data(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _is_her(args.PackageName):
        _log(f"LoadDataPackage({args.PackageName})")
        ensure_installed("LoadDataPackage")


@hook("WillowGame.WillowPlayerPawnDataManager:LoadDataPackageAsync", Type.PRE)
@hook("WillowGame.WillowPlayerPawnDataManager:LoadDataPackageAsyncNoCallback", Type.PRE)
def _before_her_data_async(_obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> None:
    if _is_her(args.PawnDataPath):
        _log(f"{func.func.Name}({args.PawnDataPath})")
        ensure_installed(func.func.Name)


@hook("WillowGame.WillowPlayerPawnDataManager:LoadDataPackage", Type.POST)
def _after_her_data(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if installed() and _is_her(args.PackageName):
        bind()


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_level_start(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if installed():
        bind(quiet=True)


# ---------------------------------------------------------------- her banks and events
def _fnv1(name: str) -> int:
    """Wwise's ShortID: FNV-1, 32-bit, of the lower-cased name."""
    h = 2166136261
    for b in name.lower().encode("utf-8"):
        h = (h * 16777619) & 0xFFFFFFFF
        h ^= b
    return h


def _read_bank(pck: Path, bank_id: int) -> bytes | None:
    """One bank's bytes from an AKPK file (header, language map, then the bank table)."""
    data = pck.read_bytes()
    if data[:4] != b"AKPK":
        return None
    lang_size = struct.unpack_from("<I", data, 12)[0]
    table = 28 + lang_size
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


def event_banks() -> dict[int, str]:
    """Wwise event id -> the bank of hers that defines it ("SFX" or "Voice"), read from our pck files."""
    global _event_banks  # noqa: PLW0603
    if _event_banks is None:
        audio = compat_dir() / "Audio"
        voice = next(iter(sorted(audio.glob(f"*/{AUDIO_PACKAGE}.pck"))), None)
        found: dict[int, str] = {}
        for suffix, pck in (("SFX", audio / f"{AUDIO_PACKAGE}.pck"), ("Voice", voice)):
            try:
                bank = _read_bank(pck, _fnv1(f"{CHARACTER_FILE}_{suffix}")) if pck is not None else None
            except OSError as ex:
                _log(f"could not read {pck}: {ex}")
                bank = None
            for event_id in _hirc_ids(bank, HIRC_EVENT) if bank else ():
                found.setdefault(event_id, suffix)
        _event_banks = found
    return _event_banks


def _bank_object(suffix: str) -> UObject | None:
    name = f"{CHARACTER_FILE}_{suffix}"
    try:
        return unrealsdk.find_object("AkBank", f"Transient.{name}")
    except ValueError:
        pass
    for bank in unrealsdk.find_all("AkBank", exact=False):
        if bank.Name == name:
            return bank
    return None


def _bank(suffix: str) -> str | None:
    bank = _bank_object(suffix)
    return bank._path_name() if bank is not None else None


def _her_events(full: bool) -> list[UObject]:
    """Her AkEvents in memory: a sweep of every AkEvent the first time, then just the ones it found."""
    global _event_paths  # noqa: PLW0603
    ids = event_banks()
    if full or _event_paths is None:
        events = [e for e in unrealsdk.find_all("AkEvent", exact=False) if (int(e.ShortId) & 0xFFFFFFFF) in ids]
        _event_paths = [e._path_name() for e in events]
        return events
    events = []
    for path in _event_paths:
        try:
            events.append(unrealsdk.find_object("AkEvent", path))
        except ValueError:
            pass
    return events


def bind(quiet: bool = False, full: bool = False) -> dict[str, int]:
    """Point each of her AkEvents' RequiredBank at the engine's bank object (the engine does this itself when
    it loads her package as pawn data; this keeps it so for events loaded or reset since)."""
    counts = {"bound": 0, "kept": 0, "no bank yet": 0}
    if AUDIO_BYPASS_OPTION.value:
        log_debug("audio integration bypass: event-to-bank binding skipped")
        return counts
    ids = event_banks()
    if not ids:
        return counts
    banks = {suffix: _bank_object(suffix) for suffix in BANK_SUFFIXES}
    for event in _her_events(full):
        bank = banks.get(ids.get(int(event.ShortId) & 0xFFFFFFFF, ""))
        if bank is None:
            counts["no bank yet"] += 1
        elif event.RequiredBank is not None and event.RequiredBank._path_name() == bank._path_name():
            counts["kept"] += 1
        else:
            event.RequiredBank = bank
            counts["bound"] += 1
    if not quiet or counts["bound"]:
        _log(f"events: {counts}")
    return counts


# ---------------------------------------------------------------- diagnostics (`aurelia audio`)
def status() -> list[str]:
    lines = [f"folder: {compat_dir()} ({'present' if present() else 'absent'})"]
    if not present():
        return lines
    lines.append(f"installed via: {_installed_via or 'not installed'}; manager record: {_record()}")
    manager = _live("DownloadableContentManager")
    if manager is not None:
        try:
            lines.append(f"GetDLCAudioPackageBasePath({AUDIO_PACKAGE}): {manager.GetDLCAudioPackageBasePath(AUDIO_PACKAGE, '')}")
        except Exception as ex:  # noqa: BLE001 - diagnostics only
            lines.append(f"GetDLCAudioPackageBasePath: {type(ex).__name__}: {ex}")
    if _early_banks:
        lines.append(f"banks made before the install (empty this session): {_early_banks}")
    ids = event_banks()
    lines.append(f"event ids in her banks: {sum(v == 'SFX' for v in ids.values())} SFX, "
                 f"{sum(v == 'Voice' for v in ids.values())} Voice")
    for suffix in BANK_SUFFIXES:
        bank = _bank_object(suffix)
        lines.append(f"bank {suffix}: {bank._path_name() if bank else None}"
                     + (f" ShortId={int(bank.ShortId) & 0xFFFFFFFF:#x}" if bank else ""))
    per_bank: dict[str, int] = {}
    for event in _her_events(full=True):
        key = event.RequiredBank._path_name() if event.RequiredBank is not None else "None"
        per_bank[key] = per_bank.get(key, 0) + 1
    lines.append(f"her events in memory by RequiredBank: {per_bank}")
    return lines


HOOKS = (_before_install_all, _after_install_all, _before_her_data, _before_her_data_async, _after_her_data,
         _on_level_start)
