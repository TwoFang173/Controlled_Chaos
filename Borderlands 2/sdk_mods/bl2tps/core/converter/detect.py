"""Find the player's own The Pre-Sequel install (BL2TPS core).

Lifted and generalised from Aurelia's `builder.find_tps`. The difference: Aurelia proved TPS by the *Baroness
Pack* (one DLC), because that is all it needed. BL2TPS pulls from many parts of TPS, so the **core** proves only
that this is a TPS install at all (its own program, `Binaries/Win32/BorderlandsPreSequel.exe`), and each content
module checks that *its* DLC pack is present (`has_pack`). Nothing of TPS ships with the mod — the converter
reads the player's own TPS on their machine.

The search order and the Proton/Steam-Deck handling are carried over verbatim (they are proven in the field,
RESEARCH/the Aurelia memory): the folder given, `BL2TPS_TPS`, Steam's libraries (including BL2's own, so no
Windows registry is needed under Proton), the Epic launcher's installs, GoG Galaxy's, the folders beside the
BL2 install, then a bounded scan of the common game folders on every fixed drive. Each given/library path is
also tried on Wine's `Z:` drive so native Linux paths resolve under Proton.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from pathlib import Path

TPS_APP_ID = "261640"
# Every TPS install has its own program and its base cooked content. Either one proves "this is TPS".
TPS_EXE = Path("Binaries/Win32/BorderlandsPreSequel.exe")
TPS_BASE_MARKER = Path("WillowGame/CookedPCConsole/Startup.upk")
ENV_VAR = "BL2TPS_TPS"
# The native Linux version of TPS (Aspyr's port, what Steam installs on a Steam Deck unless Proton is forced for TPS)
# keeps the game's data under `share/data` (its WillowGame there, and no Binaries/Win32): the folder a player gives, or
# Steam's, is that port's root, and its data folder is the TPS the build reads (a Steam Deck report, 2026-11-17: "kept
# asking for the folder with WillowGame and Binaries" with the folder given).
NATIVE_DATA = Path("share/data")


def _wine_forms(path: Path) -> list[Path]:
    """`path`, and - under Proton, where the mod runs on a Windows Python that reads Wine's drive map - the same
    path on `Z:` (Wine maps the Linux root there), so a native POSIX path ("/home/deck/...", "/run/media/...",
    which a Windows `Path` shows as "\\home\\deck\\...") still resolves. A real Windows path (a drive letter, or
    a UNC "\\\\server\\share") is returned unchanged."""
    s = str(path)
    if s[:1] in ("/", "\\") and not s.startswith("\\\\"):
        return [path, Path("Z:" + s)]
    return [path]


def _is(path: Path, kind: str) -> bool:
    try:
        return path.is_file() if kind == "file" else path.is_dir()
    except OSError:                       # a folder we may not look into
        return False


def is_tps(path: Path) -> bool:
    """`path` is a TPS install (its own program, or its base cooked content)."""
    return _is(path / TPS_EXE, "file") or _is(path / TPS_BASE_MARKER, "file")


def has_pack(tps: Path, marker: Path | str) -> bool:
    """A content module's DLC pack is present in this TPS (the module names a marker file under the TPS root,
    e.g. its own `DLC/<Codename>/Compat/Content/<pkg>.upk`)."""
    return _is(tps / marker, "file")


def _steam_libraries(near: Path | None = None) -> list[Path]:
    roots: list[Path] = []
    # BL2's own library, derived from where the game runs (<library>/steamapps/common/Borderlands 2): needs no
    # registry, so it works under Proton/Wine, where the native Linux Steam isn't in the prefix's registry and
    # the lookups below find nothing. Its libraryfolders.vdf still lists every library, so a TPS in another one
    # is found.
    if near is not None:
        try:
            here = near.resolve()
            if len(here.parents) >= 3 and here.parents[1].name.lower() == "steamapps":
                roots.append(here.parents[2])
        except OSError:
            pass
    try:
        import winreg  # noqa: PLC0415 - Windows only
        for hive, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    roots.append(Path(winreg.QueryValueEx(k, value)[0]))
            except OSError:
                pass
    except ImportError:
        pass
    # Each root, and each library its libraryfolders.vdf lists, in its Wine forms too: on the Steam Deck the vdf
    # stores Linux paths (the internal "/home/deck/.local/share/Steam", an SD card's "/run/media/..."), which
    # resolve only on Wine's Z: drive, so a TPS in a different library than BL2 (one on the SSD, one on the card,
    # the common Deck layout) is found as well as one beside it.
    libraries: list[Path] = []
    for root in roots:
        libraries += _wine_forms(root)
    for root in list(libraries):
        try:
            text = (root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in re.finditer(r'"path"\s+"([^"]+)"', text):
            libraries += _wine_forms(Path(m.group(1).replace("\\\\", "\\")))
    unique: dict[str, Path] = {}
    for lib in libraries:
        unique.setdefault(str(lib).lower().rstrip("\\/"), lib)
    return list(unique.values())


def _steam_candidates(near: Path | None = None) -> list[Path]:
    out = []
    for lib in _steam_libraries(near):
        installdir = "BorderlandsPreSequel"
        try:
            acf = (lib / "steamapps" / f"appmanifest_{TPS_APP_ID}.acf").read_text(encoding="utf-8", errors="replace")
            m = re.search(r'"installdir"\s+"([^"]+)"', acf)
            installdir = m.group(1) if m else installdir
        except OSError:
            pass
        out.append(lib / "steamapps" / "common" / installdir)
    return out


def _epic_candidates() -> list[Path]:
    """Every folder the Epic launcher installed a game into (its records: one `.item` per install). We look for
    TPS's own files in each, so nothing depends on what the store calls the game."""
    base = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Epic/EpicGamesLauncher/Data/Manifests"
    out: dict[str, Path] = {}
    try:
        items = sorted(base.glob("*.item"))
    except OSError:
        return []
    for item in items:
        try:
            where = json.loads(item.read_text(encoding="utf-8-sig")).get("InstallLocation")
        except (OSError, ValueError, AttributeError):
            continue
        if where and isinstance(where, str):
            out.setdefault(where.lower().rstrip("\\/"), Path(where))
    return list(out.values())


def _gog_candidates() -> list[Path]:
    """Every folder GoG Galaxy recorded a game in (its registry, `GOG.com\\Games\\<id>\\path`)."""
    out: dict[str, Path] = {}
    try:
        import winreg  # noqa: PLC0415 - Windows only
    except ImportError:
        return []
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\GOG.com\Games"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\GOG.com\Games"),
                      (winreg.HKEY_CURRENT_USER, r"SOFTWARE\GOG.com\Games")):
        try:
            root = winreg.OpenKey(hive, key)
        except OSError:
            continue
        with root:
            index = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, index)
                    index += 1
                except OSError:
                    break
                try:
                    with winreg.OpenKey(root, sub) as game:
                        where = winreg.QueryValueEx(game, "path")[0]
                except OSError:
                    continue
                if where and isinstance(where, str):
                    out.setdefault(where.lower().rstrip("\\/"), Path(where))
    return list(out.values())


def _neighbours(bl2: Path | None) -> list[Path]:
    """The folders beside the BL2 install: the two games usually share a library, whatever installed them (and
    this needs neither the registry nor a launcher's records)."""
    if bl2 is None:
        return []
    try:
        here = bl2.resolve()
        return sorted(p for p in here.parent.iterdir() if p != here and _is(p, "dir"))
    except OSError:
        return []


# A standalone copy, or one a launcher no longer records, is in none of the lists above. These are the folders a
# game install commonly lands in, on every fixed drive: each child of a library folder is tried (TPS's folder
# name differs by store, so it isn't assumed; TPS is proven by its own exe), as are a few direct paths.
_LIBRARY_SUBROOTS = ("Games", "Games/Epic Games", "Epic Games", "Program Files/Epic Games",
                     "Program Files (x86)/Epic Games", "GOG Games", "GOG Galaxy/Games",
                     "Program Files/GOG Galaxy/Games", "Program Files (x86)/GOG Galaxy/Games",
                     "SteamLibrary/steamapps/common", "Games/SteamLibrary/steamapps/common")
_DIRECT_SUBPATHS = ("BorderlandsPreSequel", "Games/BorderlandsPreSequel", "Borderlands The Pre-Sequel")


def _fixed_drives() -> list[Path]:
    """Every fixed drive's root (Windows only). Removable and CD drives are left out so a probe never wakes an
    empty card reader or optical drive; a drive whose kind can't be read is kept."""
    if os.name != "nt":
        return []
    try:
        letters = list(os.listdrives())             # 3.12+: the drive letters that exist
    except (AttributeError, OSError):
        letters = [f"{chr(c)}:\\" for c in range(ord("C"), ord("Z") + 1)]
    try:
        import ctypes  # noqa: PLC0415 - Windows only
        drive_type = ctypes.windll.kernel32.GetDriveTypeW
    except (ImportError, AttributeError, OSError):
        return [Path(root) for root in letters]
    removable_or_cd = (2, 5)                         # DRIVE_REMOVABLE, DRIVE_CDROM
    out = []
    for root in letters:
        try:
            kind = drive_type(root)
        except OSError:
            kind = 0
        if kind not in removable_or_cd:
            out.append(Path(root))
    return out


def _common_candidates() -> list[Path]:
    """Likely install folders for a standalone or launcher-less copy, across the fixed drives."""
    out: dict[str, Path] = {}
    for drive in _fixed_drives():
        for sub in _DIRECT_SUBPATHS:
            cand = drive / sub
            out.setdefault(str(cand).lower(), cand)
        for sub in _LIBRARY_SUBROOTS:
            try:
                children = sorted(p for p in (drive / sub).iterdir() if _is(p, "dir"))
            except OSError:
                continue
            for child in children:
                out.setdefault(str(child).lower(), child)
    return list(out.values())


def find_tps(explicit: Path | None = None, near: Path | None = None) -> tuple[Path | None, str]:
    """The player's TPS install folder, and how it was found (or why not). The sources are tried in turn and the
    first proven TPS wins; the slow standalone scan runs only when nothing quicker has it. In order: the folder
    given, `BL2TPS_TPS`, Steam's libraries (including BL2's own), the Epic launcher's installs, GoG Galaxy's, the
    folders beside `near` (the BL2 install), then the common game folders on every fixed drive. Each given folder
    is also tried on Wine's `Z:` drive, so finding TPS needs no Windows registry (it is empty under Proton)."""
    def given_env() -> list[tuple[Path, str]]:
        out = [(p, "given") for p in _wine_forms(explicit)] if explicit else []
        if os.environ.get(ENV_VAR):
            out += [(p, ENV_VAR) for p in _wine_forms(Path(os.environ[ENV_VAR]))]
        return out

    sources: tuple[Callable[[], list[tuple[Path, str]]], ...] = (
        given_env,
        lambda: [(p, "Steam") for p in _steam_candidates(near)],
        lambda: [(p, "Epic") for p in _epic_candidates()],
        lambda: [(p, "GoG") for p in _gog_candidates()],
        lambda: [(p, "beside Borderlands 2") for p in _neighbours(near)],
        lambda: [(p, "a common game folder") for p in _common_candidates()],
    )
    seen: set[str] = set()
    for source in sources:
        for found, how in source():
            for path in (found, found / NATIVE_DATA):
                key = str(path).lower().rstrip("\\/")
                if key in seen:
                    continue
                seen.add(key)
                if is_tps(path):
                    return path, how
    return None, ("The Pre-Sequel was not found (checked Steam, Epic, GoG, the folders beside Borderlands 2 and "
                  "the common game folders); point BL2TPS at it with the installer, or set BL2TPS_TPS - on Steam "
                  "Deck/Linux the path to your Pre-Sequel, e.g. /home/deck/.local/share/Steam/steamapps/common/"
                  "BorderlandsPreSequel (or the /run/media/... path if it is on an SD card)")
