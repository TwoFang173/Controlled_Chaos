"""Build her game files from the player's own TPS install (prep item 8, M11; RESEARCH.md §6.18).

Nothing of TPS ships with the mod: the converter runs on the player's machine, over their TPS files, and writes into
their BL2 install. What it writes, and from what (TPS side: `DLC/Crocus/Compat`, the Baroness Pack):

| Output (BL2 install) | From (TPS) | Recipe |
|---|---|---|
| `WillowGame/CookedPCConsole/Crocus_Baroness_Streaming_SF.upk` | `Content/`, same name | converter, `skills` |
| `WillowGame/CookedPCConsole/Crocus_Startup_SF.upk` | `Content/`, same name | converter, `startup` |
| `WillowGame/CookedPCConsole/CD_Baroness_*_SF.upk` (106) | `Content/`, same names | converter, `custom` |
| `WillowGame/CookedPCConsole/CharTextures_crocus.tfc`, `Textures_crocus.tfc` | `Textures/` | copied |
| `WillowGame/CookedPCConsole/CD_Baroness_*_Ma_*_SF.upk` (22), `Aurelia_Looks.tfc`, `Aurelia_Marigold_SF.upk` | the Claptastic Voyage's `DLC/Marigold` (only if the player has it) | `looks` (tools/herlooks.py) |
| `DLC/Aurelia/Compat/Audio/**/Audio_*_aurelia.pck` (14) | `Audio/**/Audio_*_crocus.pck`; for the slam's sounds TPS's own `WillowGame/CookedPCConsole/Audio/Audio_Banks.pck` | audio |
| `DLC/Aurelia/Compat/contver.bin`, `Config/WillowDlc.ini` | BL2's `DLC/Tulip/Compat/contver.bin` | configs |
| `WillowGame/CookedPCConsole/Crocus_IceFX_SF.upk` | TPS's `WillowGame/CookedPCConsole/Startup.upk` and `WillowGame.upk`; for the cryo slam her `Content/Crocus_Baroness_Streaming_SF.upk` | `icefx` |
| `WillowGame/Localization/<language>/<package>.<language>` (11 a language) | `Localization/<language>/`, same names | `texts`: copied |
| `WillowGame/Localization/<language>/GD_AureliaTexts.<language>` | TPS's own `WillowGame/Localization/<language>/` (ten files) | `cryotexts` |

The row before the last is cryo's (TPS's own ice effects, slam effects and cryo icon, from TPS's base game:
`_cryo_targets`); the others are the Baroness's (`_her_targets`). `plan()` is the two together.

Her texts (0.6.0; RESEARCH.md §6.82). The engine reads a package's texts in the game's language from a file named
after the package (`<package>.<language>`, in the game's `Localization/<language>` folder) when it loads the
package, and keeps the package's own English where there is none. Her packages keep TPS's names, and the Baroness
Pack has those files for German, Spanish, French, Italian, Japanese, Korean and Russian: copied as they are, for
each of those languages this BL2 has a folder of (`_text_targets`). They are extras (`Target.optional`): one that a
file of somebody else's is in the way of is left out, and stops nothing.

Cryo's texts (0.6.1; §6.83) are in TPS's base game's files, under the names of packages BL2 has too: what is cryo's
in them is picked out into one file of the mod's own for each language (`cryotexts.py`), an extra like her texts, and
the mod asks the engine for a line of it where it writes one (core/texts.py, `picked`).

Rules:
- The engine finds files by name only if they exist when it starts, so a first build needs one restart.
- The manifest (`sdk_mods/settings/aurelia_build.json`) records every file written: size, SHA-1, recipe, and the
  stamps of its sources and of the converter code it ran. A rebuild skips outputs whose record still matches.
- A file the manifest doesn't know is never overwritten (a manual install, another mod's file): the build stops and
  names it. `adopt=True` moves such files aside first, into `sdk_mods/settings/aurelia_replaced/<time>/`.
- Writes go to a temporary file, then replace the target. A target the running game holds open can't be replaced:
  the new file waits beside it (`<name>.aurelia-new`), and `apply_pending()` swaps it in at the next start, before
  the game opens it.
- An outdated output that comes out byte for byte as the file in place is left where it is: a converter change that
  doesn't touch it costs no restart (her sound packs are held by the running game).
- The build runs inside the running game, which holds its own files open, and other programs may hold one for a
  moment (a scan of a file just written): a rename or delete that Windows refuses is tried again, one output's
  failure doesn't stop the others, and what the build reads of BL2's own (its Init sound bank) has more than one
  place to come from (`audiobuild.bl2_init`).
- `uninstall()` removes the recorded files that still match their record, and the folders the build created, when
  empty. Anything changed since is left in place and reported. A file the running game holds open is removed at the
  next start (`finish_uninstall()`, before the game opens it). After an uninstall, launches stop building
  automatically until a build is asked for again.
- Every TPS source is checked against the SHA-1s of the tested install (`known_tps.json` beside the converter). A
  different TPS build gets a warning, not a stop: its files may convert wrongly.
- `decide()` is what a launch does: build what's missing or outdated, or say why not (no TPS, files in the way,
  automatic builds off).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TPS_APP_ID = "261640"
CROCUS = Path("DLC/Crocus/Compat")
TPS_MARKER = CROCUS / "Content/Crocus_Baroness_Streaming_SF.upk"
TPS_EXE = Path("Binaries/Win32/BorderlandsPreSequel.exe")
COOKED = Path("WillowGame/CookedPCConsole")
LOCALIZATION = Path("WillowGame/Localization")
# The languages the Baroness Pack has her texts in, beside English (which her packages carry themselves), and the
# packages of hers that have texts and that BL2 loads under TPS's names. The last is no package of hers in BL2: TPS's
# own roster entry for her, whose texts the mod asks the engine for when it makes hers (baroness/roster.py). (The
# pack's other text files: other characters', TPS's story dialog, two that add to packages BL2 has under the same
# names (WillowGame, Presence), and one for a package her build leaves out, Crocus_Baroness.)
TEXT_LANGUAGES = ("DEU", "ESN", "FRA", "ITA", "JPN", "KOR", "RUS")
HER_TEXTS = ("Crocus_Baroness_ActionSkill", "Crocus_Baroness_ColdMoney", "Crocus_Baroness_Huntress",
             "Crocus_Baroness_Servant", "Crocus_ClassMods", "GD_AllCustoms_crocus", "GD_Baroness_Items_crocus",
             "GD_Crocus_AttributePres", "GD_Crocus_Dialog_Player", "GD_DefaultCustoms_Crocus", "GD_CrocusPackageDef")
TEXT_RECIPES = ("texts", "cryotexts")     # outputs the game reads by itself when asked: no restart, no check
DLC_COMPAT = Path("DLC/Aurelia/Compat")
TULIP_CONTVER = Path("DLC/Tulip/Compat/contver.bin")
MANIFEST = Path("sdk_mods/settings/aurelia_build.json")
REPLACED = Path("sdk_mods/settings/aurelia_replaced")
PENDING = ".aurelia-new"
TEMP = ".aurelia-tmp"
STREAMING_PROFILE = "skills"
MANIFEST_VERSION = 1
KNOWN_TPS = "known_tps.json"          # beside the converter: the tested TPS install's source SHA-1s
AUTO = "auto"                         # manifest: False after an uninstall, until a build is asked for
UNINSTALL = "uninstall"               # manifest: files an uninstall couldn't remove yet (held open)

# The converter modules each recipe runs; their contents are part of the recipe's stamp, so a converter change
# rebuilds exactly the outputs it affects.
PACKAGE_CODE = ("tps2bl2.py", "upk.py", "texdump.py", "props.py", "staticmesh.py",   # texdump reads tags with props
                "findexport.py")    # reads TPS's fully compressed Startup.upk / WillowGame.upk (carried textures)
RECIPE_CODE = {
    "skills": PACKAGE_CODE, "character": PACKAGE_CODE, "startup": PACKAGE_CODE, "custom": PACKAGE_CODE,
    "copy": (), "texts": (), "cryotexts": ("cryotexts.py",), "audio": ("audiobuild.py", "wwise.py"),
    "configs": ("dlcfolder.py",),
    "icefx": ("icefx.py", "upkextract.py", "upk.py", "staticmesh.py", "findexport.py",
              "texdump.py", "props.py"),      # texdump reads the cryo icon's sheet
    "looks": (*PACKAGE_CODE, "herlooks.py", "texcache.py", "upkextract.py", "guidcache.py"),
}
# Converter options per recipe (part of the stamp too). Her streaming package keeps its body's default head and
# skin slots: the build installs the head and skin packages they load (as the in-game-verified dev build did).
RECIPE_OPTIONS = {"skills": {"keep_default_customizations": True},
                  "character": {"keep_default_customizations": True}}


# ---------------------------------------------------------------- the converter and TPS
class ConverterMissing(FileNotFoundError):
    """The mod's folder has no converter: an incomplete install (a copy of the repo's `src/aurelia`, or of only part
    of the release's `aurelia` folder). Nothing can be built or checked without it."""


def tools_dir() -> Path:
    """The converter: shipped inside the mod (`aurelia/convert`) or the repo's `tools/` (development)."""
    here = Path(__file__).resolve().parent
    for candidate in (here / "convert", here.parents[1] / "tools"):
        if (candidate / "tps2bl2.py").is_file():
            return candidate
    raise ConverterMissing(f"the mod's folder is incomplete: {here / 'convert'} (the converter) is missing; the release "
                           "zip has it inside its aurelia folder")


def _converter() -> tuple[Any, Any, Any, Any]:
    path = str(tools_dir())
    if path not in sys.path:
        sys.path.insert(0, path)
    import audiobuild  # noqa: PLC0415 - found through tools_dir()
    import dlcfolder  # noqa: PLC0415
    import icefx  # noqa: PLC0415
    import tps2bl2  # noqa: PLC0415
    return tps2bl2, audiobuild, dlcfolder, icefx


def looks_tool() -> Any:
    """The converter's build of her Claptastic Voyage looks (their cache plan and definitions)."""
    path = str(tools_dir())
    if path not in sys.path:
        sys.path.insert(0, path)
    import herlooks  # noqa: PLC0415 - found through tools_dir()
    return herlooks


def texts_tool() -> Any:
    """The converter's picker of cryo's texts out of TPS's base localization files."""
    path = str(tools_dir())
    if path not in sys.path:
        sys.path.insert(0, path)
    import cryotexts  # noqa: PLC0415 - found through tools_dir()
    return cryotexts


def guid_tool() -> Any:
    """The converter's reader and writer of GUID caches (install.py: her packages' names for other players' games)."""
    path = str(tools_dir())
    if path not in sys.path:
        sys.path.insert(0, path)
    import guidcache  # noqa: PLC0415 - found through tools_dir()
    return guidcache


def blank_tool() -> Any:
    """The converter's writer of package files of blank objects (core/netobjects.py: objects of the mod's own that
    other players' games can name)."""
    path = str(tools_dir())
    if path not in sys.path:
        sys.path.insert(0, path)
    import blankpackage  # noqa: PLC0415 - found through tools_dir()
    return blankpackage


def _wine_forms(path: Path) -> list[Path]:
    """`path`, and - under Proton, where the mod runs on a Windows Python that reads Wine's drive map - the same path
    on `Z:` (Wine maps the Linux root there), so a native POSIX path ("/home/deck/...", "/run/media/...", which a
    Windows `Path` shows as "\\home\\deck\\...") still resolves. A real Windows path (a drive letter, or a UNC
    "\\\\server\\share") is returned unchanged."""
    s = str(path)
    if s[:1] in ("/", "\\") and not s.startswith("\\\\"):
        return [path, Path("Z:" + s)]
    return [path]


def _steam_libraries(near: Path | None = None) -> list[Path]:
    roots: list[Path] = []
    # BL2's own library, derived from where the game runs (<library>/steamapps/common/Borderlands 2): needs no
    # registry, so it works under Proton/Wine, where the native Linux Steam isn't in the prefix's registry and the
    # lookups below find nothing. Its libraryfolders.vdf still lists every library, so a TPS in another one is found.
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
    """Every folder the Epic launcher installed a game into (its records: one `.item` per install). `find_tps()`
    looks for TPS's own files in each, so nothing depends on what the store calls the game."""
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


def _is(path: Path, kind: str) -> bool:
    try:
        return path.is_file() if kind == "file" else path.is_dir()
    except OSError:                       # a folder we may not look into
        return False


def _neighbours(bl2: Path | None) -> list[Path]:
    """The folders beside the BL2 install: the two games usually share a library, whatever installed them (and this
    needs neither the registry nor a launcher's records)."""
    if bl2 is None:
        return []
    try:
        here = bl2.resolve()
        return sorted(p for p in here.parent.iterdir() if p != here and _is(p, "dir"))
    except OSError:
        return []


def _given(path: Path) -> list[Path]:
    """A folder the player named, in its Wine forms too (`_wine_forms`), so a native "/home/..." or "/run/media/..."
    path typed on Linux still resolves under Proton."""
    return _wine_forms(path)


def _gog_candidates() -> list[Path]:
    """Every folder GoG Galaxy recorded a game in (its registry, `GOG.com\\Games\\<id>\\path`). `find_tps()` proves
    TPS by its own files in each, so the game's GoG id needn't be known."""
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


# A standalone copy, or one a launcher no longer records (the player removed the launcher but kept the game), is in
# none of the lists above. These are the folders a game install commonly lands in, on every fixed drive: each child
# of a library folder is tried (TPS's folder name differs by store, so it isn't assumed; `find_tps()` proves TPS by
# its own exe), as are a few direct paths such as the one an Epic install uses by default.
_LIBRARY_SUBROOTS = ("Games", "Games/Epic Games", "Epic Games", "Program Files/Epic Games",
                     "Program Files (x86)/Epic Games", "GOG Games", "GOG Galaxy/Games",
                     "Program Files/GOG Galaxy/Games", "Program Files (x86)/GOG Galaxy/Games",
                     "SteamLibrary/steamapps/common", "Games/SteamLibrary/steamapps/common")
_DIRECT_SUBPATHS = ("BorderlandsPreSequel", "Games/BorderlandsPreSequel", "Borderlands The Pre-Sequel")


def _fixed_drives() -> list[Path]:
    """Every fixed drive's root (Windows only). Removable and CD drives are left out so a probe never wakes an empty
    card reader or optical drive; a drive whose kind can't be read is kept."""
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
    """TPS's install folder with the Baroness Pack, and how it was found (or why not). The sources are tried in turn
    and the first install that has the pack wins; the slow standalone scan runs only when nothing quicker has it. In
    order: the folder given, `AURELIA_TPS`, Steam's libraries, the Epic launcher's installs, GoG Galaxy's, the folders
    beside `near` (the BL2 install), then the common game folders on every drive. Each given folder is also tried on
    Wine's `Z:` drive, and Steam's libraries include BL2's own, so finding TPS needs no Windows registry (it is empty
    under Proton)."""
    without_pack: list[Path] = []

    def check(path: Path, how: str) -> tuple[Path, str] | None:
        if _is(path / TPS_MARKER, "file"):
            return path, how
        # Epic's, GoG's, the neighbours' and the common folders hold other games too: there only TPS's own program
        # says "this is TPS". A folder the player named, or a Steam library entry, is also proven by its DLC dir.
        if _is(path / TPS_EXE, "file") or (how in ("given", "AURELIA_TPS", "Steam") and _is(path / "DLC", "dir")):
            without_pack.append(path)
        return None

    def given_env() -> list[tuple[Path, str]]:
        out = [(p, "given") for p in _given(explicit)] if explicit else []
        if os.environ.get("AURELIA_TPS"):
            out += [(p, "AURELIA_TPS") for p in _given(Path(os.environ["AURELIA_TPS"]))]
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
        for path, how in source():
            key = str(path).lower().rstrip("\\/")
            if key in seen:
                continue
            seen.add(key)
            hit = check(path, how)
            if hit is not None:
                return hit
    if without_pack:
        return None, f"TPS is at {without_pack[0]}, but without the Baroness Pack (DLC/Crocus)"
    return None, ("TPS was not found (checked Steam, Epic, GoG, the folders beside Borderlands 2 and the common game "
                  "folders); give its folder with  aurelia build run <folder>  - on Steam Deck/Linux the path to your "
                  "Pre-Sequel, e.g.  aurelia build run /home/deck/.local/share/Steam/steamapps/common/"
                  "BorderlandsPreSequel  (or the /run/media/... path if it is on an SD card)")


# ---------------------------------------------------------------- the plan
@dataclass
class Target:
    out: str                             # relative to the BL2 root, forward slashes
    recipe: str
    sources: list[Path]                  # absolute
    make: Callable[[Path], str] = field(repr=False)   # writes the output to the given path, returns a note
    optional: bool = False               # an extra: a file of somebody else's in its way is left, and stops nothing


def _write(path: Path, data: bytes) -> str:
    path.write_bytes(data)
    return f"{len(data)} bytes"


def _her_targets(bl2: Path, tps: Path, streaming: str) -> list[Target]:
    """The Baroness's files: her packages, her texture caches, her sounds and the DLC folder that holds them."""
    tps2bl2, audiobuild, dlcfolder, _icefx = _converter()
    content = tps / CROCUS / "Content"

    def package(name: str, profile: str) -> Target:
        src = content / name

        def make(tmp: Path) -> str:
            stats = tps2bl2.convert(src, tmp, profile, **RECIPE_OPTIONS.get(profile, {}))
            return f"{stats['kept']} of {stats['exports']} exports kept"
        return Target(f"{COOKED.as_posix()}/{name}", profile, [src], make)

    def copy(src: Path, out: str) -> Target:
        def make(tmp: Path) -> str:
            shutil.copyfile(src, tmp)
            return f"{tmp.stat().st_size} bytes"
        return Target(out, "copy", [src], make)

    init: list[Any] = []
    init_from: list[str] = []

    def bl2_init() -> Any:
        if not init:
            init.append(audiobuild.bl2_init(bl2, source=init_from))
        return init[0]

    def audio(src: Path) -> Target:
        # Her language-neutral bank pack carries BL2's own Init bank (every BL2 DLC's does), read from this install
        # when that pack is made. No other pack needs it: up to 0.4.1 the neutral streaming pack asked for it too, and
        # failed with the bank pack when BL2's own pack couldn't be read. The same pack holds her effects bank, which
        # gets TPS's slam sounds from TPS's own bank pack (an extra: without that file the pack is made without them).
        banks = src.parent == tps / audiobuild.SOURCE and src.name.startswith("Audio_Banks_")
        slam = tps / audiobuild.TPS_BANKS

        def make(tmp: Path) -> str:
            note = audiobuild.convert_pck(src, tmp, bl2_init, (lambda: audiobuild.slam_bank(tps)) if banks else None)
            if banks and init_from and init_from[0] != audiobuild.BL2_BANKS.as_posix():
                note += f"; BL2's Init read from {init_from[0]} (the game's own bank pack couldn't be read)"
            return note
        sources = [src, bl2 / audiobuild.BL2_BANKS, *([slam] if slam.is_file() else [])] if banks else [src]
        return Target((DLC_COMPAT / audiobuild.output_name(src, tps)).as_posix(), "audio", sources, make)

    def contver(tmp: Path) -> str:
        _, version, guid = dlcfolder.read_contver(bl2 / TULIP_CONTVER)
        return _write(tmp, dlcfolder.contver(dlcfolder.DLC_NAME, version, guid))

    targets = [package("Crocus_Baroness_Streaming_SF.upk", streaming), package("Crocus_Startup_SF.upk", "startup")]
    targets += [package(src.name, "custom") for src in sorted(content.glob("CD_Baroness_*_SF.upk"))]
    # her pack's own texture caches, whole; a texture naming any other cache is stored in its package (the converter)
    targets += [copy(tps / CROCUS / "Textures" / f"{name}.tfc", f"{COOKED.as_posix()}/{name}.tfc")
                for name in tps2bl2.CARRIED_CACHES]
    targets += [audio(src) for src in audiobuild.sources(tps)]
    targets += [Target((DLC_COMPAT / "contver.bin").as_posix(), "configs", [bl2 / TULIP_CONTVER], contver),
                Target((DLC_COMPAT / "Config/WillowDlc.ini").as_posix(), "configs", [],
                       lambda tmp: _write(tmp, dlcfolder.INI.encode("ascii")))]
    return targets + _look_targets(bl2, tps) + _text_targets(bl2, tps)


def _look_targets(bl2: Path, tps: Path) -> list[Target]:
    """Her Claptastic Voyage heads and skins (tools/herlooks.py), when the player has that DLC: its 22 look packages
    (the `custom` recipe, their textures in her own cache), the cache, and their definitions, items and pools."""
    herlooks = looks_tool()
    srcs = herlooks.sources(tps)
    if not srcs:
        return []
    tps2bl2 = _converter()[0]

    def package(src: Path) -> Target:
        def make(tmp: Path) -> str:
            stats = tps2bl2.convert(src, tmp, "custom", plan=herlooks.plan(srcs))
            return f"{stats['kept']} of {stats['exports']} exports kept"
        return Target(f"{COOKED.as_posix()}/{src.name}", "looks", [src], make)

    def cache(tmp: Path) -> str:
        return f"{herlooks.write_cache(srcs, tmp)} bytes"

    def definitions(tmp: Path) -> str:
        return f"{herlooks.extract_definitions(tps, bl2, tmp)} exports"

    return [*(package(src) for src in srcs),
            Target(f"{COOKED.as_posix()}/{herlooks.CACHE}.tfc", "looks", srcs, cache),
            Target(f"{COOKED.as_posix()}/{herlooks.DEFINITIONS}", "looks", [tps / herlooks.STARTUP], definitions)]


def _text_targets(bl2: Path, tps: Path) -> list[Target]:
    """Her texts in the game's other languages: the Baroness Pack's own files, as they are, into the game's folder
    of each language it has one of (Russian only in the edition that has it). A TPS without a language's files
    gives none for it."""
    def copy(src: Path) -> Callable[[Path], str]:
        def make(tmp: Path) -> str:
            shutil.copyfile(src, tmp)
            return f"{tmp.stat().st_size} bytes"
        return make

    targets = []
    for language in TEXT_LANGUAGES:
        if not (bl2 / LOCALIZATION / language).is_dir():
            continue
        for name in HER_TEXTS:
            src = tps / CROCUS / "Localization" / language / f"{name}.{language}"
            if src.is_file():
                targets.append(Target(f"{LOCALIZATION.as_posix()}/{language}/{name}.{language}", "texts", [src], copy(src),
                                      optional=True))
    return targets


def _cryo_targets(bl2: Path, tps: Path) -> list[Target]:
    """Cryo's files: TPS's own frozen-enemy effects, ice explosions, slam effects and cryo icon, cut from TPS's base
    packages (the cryo slam's burst from the Baroness's, which is where TPS keeps it); and cryo's texts in the
    game's other languages, picked out of TPS's base localization files, one file for each language this BL2 has a
    folder of and TPS has cryo's texts in (extras, as her texts are)."""
    *_, icefx = _converter()
    startup, game, hers = tps / icefx.SOURCE, tps / icefx.ICON_SOURCE, tps / icefx.SLAM_SOURCE
    targets = [Target(f"{COOKED.as_posix()}/{icefx.PACKAGE}", "icefx", [startup, game, hers],
                      lambda tmp: icefx.build(startup, tmp, game, hers))]
    cryotexts = texts_tool()

    def texts(language: str) -> Callable[[Path], str]:
        return lambda tmp: cryotexts.build(tps, language, tmp)

    for language in TEXT_LANGUAGES:
        sources = cryotexts.sources(tps, language)
        if sources and (bl2 / LOCALIZATION / language).is_dir():
            targets.append(Target(f"{LOCALIZATION.as_posix()}/{language}/{cryotexts.NAME}.{language}", "cryotexts", sources,
                                  texts(language), optional=True))
    return targets


def plan(bl2: Path, tps: Path, streaming: str = STREAMING_PROFILE) -> list[Target]:
    """Every output, feature by feature."""
    return [*_her_targets(bl2, tps, streaming), *_cryo_targets(bl2, tps)]


# ---------------------------------------------------------------- stamps and the manifest
def _sha1(path: Path) -> str:
    h = hashlib.sha1()  # noqa: S324 - a content fingerprint, not security
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


_code_stamps: dict[str, str] = {}


def _code_stamp(recipe: str) -> str:
    if recipe not in _code_stamps:
        h = hashlib.sha1((recipe + repr(sorted(RECIPE_OPTIONS.get(recipe, {}).items()))).encode())  # noqa: S324
        for name in RECIPE_CODE[recipe]:
            h.update((tools_dir() / name).read_bytes())
        _code_stamps[recipe] = h.hexdigest()
    return _code_stamps[recipe]


def _source_stamps(target: Target) -> dict[str, list[int]]:
    out = {}
    for src in target.sources:
        st = src.stat()
        out[src.as_posix()] = [st.st_size, st.st_mtime_ns]
    return out


def known_sources() -> dict[str, str]:
    """The tested TPS install's sources: path under TPS -> SHA-1 (empty when the record is missing)."""
    try:
        return dict(json.loads((tools_dir() / KNOWN_TPS).read_text(encoding="utf-8"))["files"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _tps_sources(tps: Path, targets: list[Target]) -> list[Path]:
    """The targets' sources that come from TPS (the others are BL2's own files) and are converted: a text file is
    copied as it is, whatever TPS it is from, and is not checked against the tested one."""
    out = []
    for target in targets:
        if target.recipe in TEXT_RECIPES:
            continue
        out += [src for src in target.sources if src.is_relative_to(tps) and src not in out]
    return out


def check_sources(tps: Path, targets: list[Target]) -> list[str]:
    """TPS sources that differ from the tested install's. Warnings: a different TPS build may convert wrongly."""
    known = known_sources()
    if not known:
        return ["no record of the tested TPS files beside the converter; sources not checked"]
    out = []
    for src in _tps_sources(tps, targets):
        rel = src.relative_to(tps).as_posix()
        if rel not in known:
            out.append(f"not in the tested TPS: {rel}")
        elif _sha1(src) != known[rel]:
            out.append(f"differs from the tested TPS: {rel}")
    return out


def load_manifest(bl2: Path) -> dict[str, Any]:
    try:
        data = json.loads((bl2 / MANIFEST).read_text(encoding="utf-8"))
        if data.get("version") == MANIFEST_VERSION:
            return data
    except (OSError, ValueError):
        pass
    return {"version": MANIFEST_VERSION, "files": {}, "dirs": []}


def _again(action: Callable[[], Any], tries: int = 4, pause: float = 0.15) -> Any:
    """Run a rename or a delete, and again a little later when Windows refuses it: a virus scanner or the indexer may
    hold a file for a moment right after it was written. The last refusal is raised."""
    for attempt in range(tries):
        try:
            return action()
        except PermissionError:
            if attempt == tries - 1:
                raise
            time.sleep(pause * (attempt + 1))
    return None


def _save_manifest(bl2: Path, manifest: dict[str, Any]) -> None:
    path = bl2 / MANIFEST
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json" + TEMP)
    tmp.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    _again(lambda: tmp.replace(path))


def _matches(path: Path, record: dict[str, Any] | None, deep: bool = False) -> bool:
    """The file on disk is the one the record describes (size and time; SHA-1 too when `deep`)."""
    if record is None or not path.is_file():
        return False
    st = path.stat()
    if st.st_size != record["size"]:
        return False
    if st.st_mtime_ns == record.get("mtime_ns") and not deep:
        return True
    return _sha1(path) == record["sha1"]


def state(bl2: Path, target: Target, manifest: dict[str, Any]) -> str:
    """up to date | missing | outdated | foreign (a file we didn't write) | pending (waits for a restart)"""
    record = manifest["files"].get(target.out)
    path = bl2 / target.out
    if record is not None and record.get("pending"):
        if path.with_name(path.name + PENDING).is_file():
            return "pending"
        return "outdated" if path.exists() else "missing"      # the waiting file is gone: it is built again
    if not path.exists():
        return "missing"
    if record is None:
        return "foreign"
    if not _matches(path, record):
        return "foreign"                      # changed by someone else since we wrote it
    try:
        fresh = record.get("code") == _code_stamp(target.recipe) and record.get("sources") == _source_stamps(target)
    except OSError:
        fresh = False
    return "up to date" if fresh and record.get("recipe") == target.recipe else "outdated"


# ---------------------------------------------------------------- build, pending swaps, uninstall
@dataclass
class Report:
    lines: list[str] = field(default_factory=list)
    built: int = 0
    pending: int = 0
    same: int = 0                        # made again and found byte for byte the file in place: nothing was replaced
    texts: int = 0                       # of `built`: text files (her texts in the game's other languages)
    blocked: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)      # failed output -> why
    warnings: list[str] = field(default_factory=list)

    def add(self, line: str) -> None:
        self.lines.append(line)


def _discard(tmp: Path) -> None:
    """Remove a temporary file. One that can't be removed now is in nobody's way: the next build writes over it."""
    try:
        _again(lambda: tmp.unlink(missing_ok=True))
    except OSError:
        pass


def _place(tmp: Path, path: Path) -> bool:
    """Move a finished output into place. False: the running game holds the file it replaces, so the new one waits
    beside it for the next start (`apply_pending`)."""
    if not path.exists():
        _again(lambda: tmp.replace(path))             # nothing to replace: only a moment's hold on the new file
        return True                                   # itself can be in the way
    try:
        _again(lambda: tmp.replace(path), tries=2)
        return True
    except PermissionError:
        _again(lambda: tmp.replace(path.with_name(path.name + PENDING)))
        return False


def _created_dirs(bl2: Path, rel: str) -> list[str]:
    """The folders on the way to `rel` that don't exist yet (so uninstall can remove them)."""
    out, parent = [], (bl2 / rel).parent
    while not parent.exists() and parent != bl2:
        out.append(parent.relative_to(bl2).as_posix())
        parent = parent.parent
    return out


def build(bl2: Path, tps: Path | None = None, adopt: bool = False, streaming: str = STREAMING_PROFILE,
          log: Callable[[str], None] = print) -> Report:
    report = Report()
    tps, how = find_tps(tps or _recorded_tps(bl2), bl2)
    if tps is None:
        report.blocked.append(how)
        report.add(how)
        return report
    report.add(f"TPS: {tps} ({how})")
    manifest = load_manifest(bl2)
    targets = plan(bl2, tps, streaming)
    states = {t.out: state(bl2, t, manifest) for t in targets}
    foreign = [t.out for t in targets if states[t.out] == "foreign" and not t.optional]
    if foreign and not adopt:
        report.blocked += foreign
        report.add(f"stopped: {len(foreign)} file(s) the build didn't write are in the way (adopt moves them aside): "
                   f"{foreign[:4]}{' ...' if len(foreign) > 4 else ''}")
        return report
    todo = [t for t in targets if states[t.out] not in ("up to date", "pending")]
    report.warnings += check_sources(tps, todo) if todo else []
    for line in report.warnings[:6]:
        report.add(f"warning: {line}")
        log(f"warning: {line}")
    if len(report.warnings) > 6:
        report.add(f"warning: ... and {len(report.warnings) - 6} more")
    manifest[AUTO] = True                             # a build was asked for: launches may build again
    manifest.pop(UNINSTALL, None)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    for target in targets:
        st = states[target.out]
        if st in ("up to date", "pending"):
            continue
        path = bl2 / target.out
        if st == "foreign" and target.optional:
            report.add(f"left as it is (not the build's file): {target.out}")
            continue
        if st == "foreign":
            aside = bl2 / REPLACED / stamp / target.out
            aside.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(aside))
            report.add(f"moved aside: {target.out} -> {aside.relative_to(bl2).as_posix()}")
        for d in _created_dirs(bl2, target.out):
            if d not in manifest["dirs"]:
                manifest["dirs"].append(d)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + TEMP)
        t0 = time.monotonic()
        try:
            note = target.make(tmp)
            record = {"recipe": target.recipe, "code": _code_stamp(target.recipe), "sources": _source_stamps(target),
                      "size": tmp.stat().st_size, "sha1": _sha1(tmp)}
            old = manifest["files"].get(target.out)
            if (st == "outdated" and old is not None and not old.get("pending")
                    and (old.get("size"), old.get("sha1")) == (record["size"], record["sha1"])):
                # The same bytes as the file in place (the converter changed, this output didn't): the file stays,
                # and nothing has to wait for a restart because the game holds it.
                _discard(tmp)
                record["mtime_ns"] = path.stat().st_mtime_ns
                report.same += 1
                done = "unchanged"
            elif _place(tmp, path):
                record["mtime_ns"] = path.stat().st_mtime_ns
                report.built += 1
                report.texts += target.recipe in TEXT_RECIPES
                done = "built"
            else:
                record["pending"] = True
                report.pending += 1
                done = "waits for a restart"
        except Exception as ex:  # noqa: BLE001 - one bad output must not stop the rest
            _discard(tmp)
            report.failed.append(target.out)
            report.errors[target.out] = f"{type(ex).__name__}: {ex}"
            line = f"FAILED: {target.out} ({target.recipe}): {type(ex).__name__}: {ex}"
            report.add(line)
            log(line)
            continue
        manifest["files"][target.out] = record
        _save_manifest(bl2, manifest)                 # after every file: an interrupted build loses nothing
        line = f"{done}: {target.out} ({target.recipe}; {note}; {time.monotonic() - t0:.1f}s)"
        report.add(line)
        log(line)
    manifest["tps"] = tps.as_posix()
    _save_manifest(bl2, manifest)
    report.add(f"{report.built} built, {report.pending} waiting for a restart, {report.same} unchanged, "
               f"{len(report.failed)} failed, {sum(s == 'up to date' for s in states.values())} already up to date")
    return report


def apply_pending(bl2: Path) -> list[str]:
    """At the start of a session, before the game opens our files: swap in outputs that waited for a restart."""
    manifest = load_manifest(bl2)
    done = []
    for rel, record in manifest["files"].items():
        if not record.get("pending"):
            continue
        path = bl2 / rel
        new = path.with_name(path.name + PENDING)
        if not new.is_file():
            continue
        try:
            _again(lambda new=new, path=path: new.replace(path), tries=2)
        except OSError:                               # still held: it waits for another start
            continue
        record.pop("pending")
        record["mtime_ns"] = path.stat().st_mtime_ns
        done.append(rel)
    if done:
        _save_manifest(bl2, manifest)
    return done


def uninstall(bl2: Path) -> list[str]:
    """Remove what the build wrote: recorded files that still match their record, then the folders it created. A file
    the running game holds open stays recorded for `finish_uninstall()` at the next start. Launches stop building
    automatically until a build is asked for again."""
    manifest = load_manifest(bl2)
    lines, kept, held = [], {}, {}
    for rel, record in sorted(manifest["files"].items()):
        path = bl2 / rel
        try:
            for extra in (path.with_name(path.name + PENDING), path.with_name(path.name + TEMP)):
                if extra.is_file():
                    extra.unlink()
            if not path.exists():
                continue
            if not _matches(path, record, deep=True):
                kept[rel] = record
                lines.append(f"left in place (changed since the build): {rel}")
                continue
            path.unlink()
            lines.append(f"removed {rel}")
        except PermissionError:                       # the running game holds it open
            held[rel] = record
            lines.append(f"in use; removed at the next start: {rel}")
    for rel in sorted(manifest["dirs"], key=lambda d: d.count("/"), reverse=True):
        try:
            (bl2 / rel).rmdir()
            lines.append(f"removed folder {rel}")
        except OSError:
            pass
    manifest["files"] = {**kept, **held}
    manifest["dirs"] = [d for d in manifest["dirs"] if (bl2 / d).exists()]
    manifest[AUTO] = False
    if held:
        manifest[UNINSTALL] = sorted(held)
    else:
        manifest.pop(UNINSTALL, None)
    _save_manifest(bl2, manifest)
    return lines


def finish_uninstall(bl2: Path) -> list[str]:
    """At the start of a session, before the game opens our files: the rest of an uninstall run in game."""
    if not load_manifest(bl2).get(UNINSTALL):
        return []
    return uninstall(bl2)


def _recorded_tps(bl2: Path) -> Path | None:
    """The TPS folder the last build used (it may have been given by hand)."""
    recorded = load_manifest(bl2).get("tps")
    return Path(recorded) if recorded else None


def _all_built(bl2: Path, manifest: dict[str, Any]) -> bool:
    """Every recorded output is on disk as written (without TPS, nothing can say whether one is outdated)."""
    files = manifest["files"]
    return bool(files) and all(_matches(bl2 / rel, record) for rel, record in files.items()
                               if not record.get("pending"))


def decide(bl2: Path, tps: Path | None = None, streaming: str = STREAMING_PROFILE) -> tuple[str, str]:
    """What a launch does: ("build", why) | ("ready", "") | ("restart", why) | ("blocked", why) | ("no tps", why) |
    ("off", why). Reads only (sizes, times and the converter's own files)."""
    manifest = load_manifest(bl2)
    if manifest.get(AUTO) is False:
        return "off", "her files were uninstalled; automatic builds stay off until a build is asked for"
    found, how = find_tps(tps or _recorded_tps(bl2), bl2)
    if found is None:
        if _all_built(bl2, manifest):
            return "ready", f"{how}; her files stay as built"
        return "no tps", how
    targets = plan(bl2, found, streaming)
    states = [state(bl2, target, manifest) for target in targets]
    foreign = sum(1 for target, st in zip(targets, states) if st == "foreign" and not target.optional)
    todo = states.count("missing") + states.count("outdated")
    if foreign:
        return "blocked", f"{foreign} file(s) the build didn't write are in the way"
    if todo:
        return "build", f"{states.count('missing')} missing, {states.count('outdated')} outdated"
    if "pending" in states:
        return "restart", f"{states.count('pending')} file(s) wait for a restart"
    return "ready", ""


def status(bl2: Path, tps: Path | None = None, streaming: str = STREAMING_PROFILE) -> list[str]:
    found, how = find_tps(tps or _recorded_tps(bl2), bl2)       # as a build would look for it
    lines = [f"TPS: {found} ({how})" if found else how]
    if found is None:
        return lines
    manifest = load_manifest(bl2)
    counts: dict[str, list[str]] = {}
    try:
        targets = plan(bl2, found, streaming)
    except ConverterMissing as ex:
        return [*lines, str(ex)]
    for target in targets:
        counts.setdefault(state(bl2, target, manifest), []).append(target.out)
    for st, outs in sorted(counts.items()):
        lines.append(f"{st}: {len(outs)}" + (f"  {outs[:3]}{' ...' if len(outs) > 3 else ''}" if st != "up to date" else ""))
    return lines
