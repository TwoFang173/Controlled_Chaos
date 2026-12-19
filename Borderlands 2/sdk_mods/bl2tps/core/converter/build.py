"""Build BL2TPS's game files from the player's own TPS install (BL2TPS core).

The build machinery, generalised from Aurelia's `builder.py` (its stamp/manifest/pending-swap/foreign-file
robustness is hard-won - see the Aurelia memory - and carried over intact). Two things change for BL2TPS:

1. **No hardcoded plan.** Aurelia's `plan()` was her targets plus cryo's. Here the plan is assembled from a
   **registry**: each content module (a vault hunter, cryo, a weapon family) registers a *target provider*
   `(bl2, tps) -> list[Target]`, and `plan()` is every enabled provider's targets concatenated. The installer
   decides which modules are enabled, so the build only makes what the player ticked.
2. **The converter engine is shared.** It lives beside this file in `engine/` (lifted verbatim from Aurelia's
   `tools/`); `engine()` loads it. The per-recipe **code stamp** hashes the engine modules a recipe runs, so a
   converter edit rebuilds exactly the outputs it affects.

Nothing of TPS or BL2 ships with the mod. The converter runs on the player's machine, reads their TPS, and
writes BL2 packages into their BL2 install. First build needs one restart (the engine only finds files that
existed at startup); `apply_pending()` swaps in anything that waited.

Save-layout note (DESIGN.md): item **registration** into the save libraries is `core.items`' job, not the
build's. The build writes package files; `core.items` consolidates their saveable definitions into the shared
sublibraries. Keeping the two apart is what lets a future native save module change *how* items serialise
without touching the converter.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import detect

# -------- common BL2-install-relative output locations (where modules write) --------
COOKED = Path("WillowGame/CookedPCConsole")          # packages the engine loads at startup
LOCALIZATION = Path("WillowGame/Localization")        # per-language text files

# -------- manifest / on-disk names (BL2TPS's own; never collide with another mod's build) --------
MANIFEST = Path("sdk_mods/settings/bl2tps_build.json")
REPLACED = Path("sdk_mods/settings/bl2tps_replaced")
PENDING = ".bl2tps-new"
TEMP = ".bl2tps-tmp"
MANIFEST_VERSION = 1
KNOWN_TPS = "known_tps.json"          # per module, beside its content: the tested TPS sources' SHA-1s
AUTO = "auto"                         # manifest: False after an uninstall, until a build is asked for
UNINSTALL = "uninstall"               # manifest: files an uninstall couldn't remove yet (held open)
ADOPT = "adopt"                       # manifest: files in the way to move aside at the next start (held open now)

# Recipes whose output the game reads by itself when asked (localization): no restart, not checked against the
# tested TPS (a text file is copied as-is, whatever TPS it came from).
TEXT_RECIPES = ("texts", "cryotexts")

# The shared recipes and the engine modules each runs; the module bytes are part of the recipe's code stamp. A
# module may add its own via register_recipe_code(). Package recipes (a character's own .upk) all run the same
# in-place converter; texdump reads tags with props.
PACKAGE_CODE = ("tps2bl2", "upk", "texdump", "props", "staticmesh", "findexport")
_RECIPE_CODE: dict[str, tuple[str, ...]] = {
    "skills": PACKAGE_CODE, "character": PACKAGE_CODE, "startup": PACKAGE_CODE, "custom": PACKAGE_CODE,
    "copy": (), "texts": (), "cryotexts": ("cryotexts",), "audio": ("audiobuild", "wwise"),
    "configs": ("dlcfolder",),
    "icefx": ("icefx", "upkextract", "upk", "staticmesh", "findexport", "texdump", "props"),
    "meter": ("hudmeter", "upkextract", "upk", "staticmesh", "findexport", "texdump", "props"),
}


# ================================================================ the converter engine
class ConverterMissing(FileNotFoundError):
    """The mod's folder has no converter engine: an incomplete install. Nothing can be built without it."""


def engine_dir() -> Path:
    """The lifted converter engine (`core/converter/engine/`: plain scripts beside each other, loaded on
    sys.path like Aurelia's `convert/`, so their bare cross-imports resolve)."""
    here = Path(__file__).resolve().parent / "engine"
    if not (here / "upk.py").is_file():
        raise ConverterMissing(f"the converter engine is missing: {here / 'upk.py'}")
    return here


_claimed: list[bool] = [False]


def claim_engine() -> None:
    """Every engine module of this mod's, loaded under its bare name, in place of another mod's of that name.

    The engine is plain modules imported by bare names ('upk', 'upkextract', 'tps2bl2', ...), and so is the standalone
    Aurelia mod's: the mod manager imports every installed mod, switched on or not, and whichever imported its 'upk'
    first left it in sys.modules for both. With Aurelia's older ones, this mod's build failed ("WillowProjectile is not
    in the name table", "cannot import name '_graph_layout'": a Nexus report, 2026-11). So, before the engine is used,
    another mod's modules of these names are let go and all of this mod's imported (their lazy cross-imports then find
    them in sys.modules). Aurelia keeps the modules it already holds; one it imports after this finds this mod's,
    the same engine with more in it."""
    if _claimed[0]:
        return
    here = engine_dir()
    path = str(here)
    if path in sys.path:
        sys.path.remove(path)
    sys.path.insert(0, path)
    names = sorted(f.stem for f in here.glob("*.py"))
    for name in names:
        module = sys.modules.get(name)
        source = getattr(module, "__file__", None) if module is not None else None
        if module is not None and (source is None or Path(source).resolve().parent != here):
            del sys.modules[name]
    importlib.invalidate_caches()
    for name in names:
        importlib.import_module(name)
    _claimed[0] = True


def engine(*names: str) -> tuple[Any, ...]:
    """Import engine modules by name (e.g. engine('tps2bl2', 'icefx')): this mod's own (claim_engine)."""
    claim_engine()
    return tuple(importlib.import_module(name) for name in names)


# ================================================================ the module registry
# Content modules register here (through core) instead of the core hardcoding a plan.
_providers: list[Callable[[Path, Path], list["Target"]]] = []
_known: dict[str, str] = {}           # merged tested-TPS source SHA-1s (path-under-TPS -> sha1)


def register_targets(provider: Callable[[Path, Path], list["Target"]]) -> None:
    """A module contributes its outputs: provider(bl2, tps) -> list[Target]. Called once per enabled module
    (through core, as the installer enables it)."""
    if provider not in _providers:
        _providers.append(provider)


def register_recipe_code(recipe: str, modules: tuple[str, ...]) -> None:
    """A module with a recipe the core doesn't know declares the engine modules it runs (for the code stamp)."""
    _RECIPE_CODE[recipe] = modules


def register_known_sources(mapping: dict[str, str]) -> None:
    """A module contributes the SHA-1s of the TPS sources it was tested against (path-under-TPS -> sha1)."""
    _known.update(mapping)


def reset_registry() -> None:
    """Drop all registrations (tests, or a full re-enable pass)."""
    _providers.clear()
    _known.clear()


def plan(bl2: Path, tps: Path) -> list["Target"]:
    """Every enabled module's outputs, in registration order."""
    out: list[Target] = []
    for provider in _providers:
        out += provider(bl2, tps)
    return out


# ================================================================ a single output
@dataclass
class Target:
    out: str                             # relative to the BL2 root, forward slashes
    recipe: str
    sources: list[Path]                  # absolute
    make: Callable[[Path], str] = field(repr=False)   # writes the output to the given path, returns a note
    optional: bool = False               # an extra: a file of somebody else's in its way is left, stops nothing
    code_extra: str = ""                 # folded into the code stamp (e.g. repr of converter options)
    module: str = ""                     # the content module it belongs to (set by the installer): a file of
                                         # somebody else's in the way stops that module's build, not the others'


def write(path: Path, data: bytes) -> str:
    path.write_bytes(data)
    return f"{len(data)} bytes"


def copy_target(out: str, src: Path, recipe: str = "copy", optional: bool = False) -> "Target":
    """A plain file copy (textures, localization, configs). The simplest recipe - proves the pipeline too."""
    def make(tmp: Path) -> str:
        shutil.copyfile(src, tmp)
        return f"{tmp.stat().st_size} bytes"
    return Target(out, recipe, [src], make, optional=optional)


# ================================================================ stamps and the manifest
def sha1(path: Path) -> str:
    h = hashlib.sha1()  # noqa: S324 - a content fingerprint, not security
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


_code_stamps: dict[tuple[str, str], str] = {}


def _code_stamp(target: "Target") -> str:
    key = (target.recipe, target.code_extra)
    if key not in _code_stamps:
        h = hashlib.sha1((target.recipe + target.code_extra).encode())  # noqa: S324
        for name in _RECIPE_CODE.get(target.recipe, ()):
            h.update((engine_dir() / f"{name}.py").read_bytes())
        _code_stamps[key] = h.hexdigest()
    return _code_stamps[key]


def _source_stamps(target: "Target") -> dict[str, list[int]]:
    out = {}
    for src in target.sources:
        st = src.stat()
        out[src.as_posix()] = [st.st_size, st.st_mtime_ns]
    return out


def _tps_sources(tps: Path, targets: list["Target"]) -> list[Path]:
    """The targets' TPS sources that are converted (not copied text, not BL2's own files)."""
    out: list[Path] = []
    for target in targets:
        if target.recipe in TEXT_RECIPES:
            continue
        out += [src for src in target.sources if src.is_relative_to(tps) and src not in out]
    return out


def check_sources(tps: Path, targets: list["Target"]) -> list[str]:
    """TPS sources that differ from the modules' tested installs. Warnings only: a different TPS build may
    convert wrongly, but we never stop on it."""
    if not _known:
        return []                         # no module recorded its tested TPS: nothing to compare against
    out = []
    for src in _tps_sources(tps, targets):
        rel = src.relative_to(tps).as_posix()
        if rel not in _known:
            out.append(f"not in the tested TPS: {rel}")
        elif sha1(src) != _known[rel]:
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
    """Run a rename or a delete, and again a little later when Windows refuses it: a virus scanner or the indexer
    may hold a file for a moment right after it was written. The last refusal is raised."""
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
    return sha1(path) == record["sha1"]


def owned(bl2: Path, rel: str, manifest: dict[str, Any] | None = None) -> bool:
    """The file is the build's own: recorded in the manifest and unchanged since (size and time). Another mod's
    file under the same name is not, nor a file the build wrote and someone has since replaced."""
    manifest = manifest if manifest is not None else load_manifest(bl2)
    record = manifest["files"].get(rel)
    return record is not None and not record.get("pending") and _matches(bl2 / rel, record)


def state(bl2: Path, target: "Target", manifest: dict[str, Any]) -> str:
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
        fresh = record.get("code") == _code_stamp(target) and record.get("sources") == _source_stamps(target)
    except OSError:
        fresh = False
    return "up to date" if fresh and record.get("recipe") == target.recipe else "outdated"


# ================================================================ build, pending swaps, uninstall
@dataclass
class Report:
    lines: list[str] = field(default_factory=list)
    built: int = 0
    pending: int = 0
    same: int = 0                        # made again, found byte for byte the file in place: nothing replaced
    texts: int = 0                       # of `built`: text files (localization in the game's other languages)
    blocked: list[str] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)     # module -> why it wasn't built this time
    deferred: list[str] = field(default_factory=list)         # files in the way, moved aside at the next start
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
    """Move a finished output into place. False: the running game holds the file it replaces, so the new one
    waits beside it for the next start (`apply_pending`)."""
    if not path.exists():
        _again(lambda: tmp.replace(path))             # nothing to replace: only a moment's hold on the new file
        return True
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


def _move_aside(bl2: Path, rel: str, stamp: str) -> str:
    aside = bl2 / REPLACED / stamp / rel
    aside.parent.mkdir(parents=True, exist_ok=True)
    _again(lambda: shutil.move(str(bl2 / rel), str(aside)), tries=2)
    return aside.relative_to(bl2).as_posix()


def build(bl2: Path, tps: Path | None = None, adopt: bool = False,
          log: Callable[[str], None] = print, skip: frozenset[str] = frozenset(),
          progress: Callable[[int, int, str], None] | None = None) -> Report:
    """Build what is enabled and missing or outdated. Each module stands alone: a file of somebody else's in a
    module's way stops that module (`report.skipped`) and the others build. `adopt` moves such files aside first;
    one the running game holds open is moved at the next start instead (`apply_adopt`), and its module waits for
    that. `skip`: modules not to build this time (the installer's conflict check). `progress(done, total, label)`
    is called before each file and once at the end."""
    report = Report()
    tps, how = detect.find_tps(tps or _recorded_tps(bl2), bl2)
    if tps is None:
        report.blocked.append(how)
        report.add(how)
        return report
    report.add(f"TPS: {tps} ({how})")
    manifest = load_manifest(bl2)
    targets = [t for t in plan(bl2, tps) if not t.module or t.module not in skip]
    if not targets:
        report.add("nothing enabled to build")
        return report
    states = {t.out: state(bl2, t, manifest) for t in targets}
    foreign: dict[str, list[str]] = {}
    for t in targets:
        if states[t.out] == "foreign" and not t.optional:
            foreign.setdefault(t.module, []).append(t.out)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    held: list[str] = []
    for module, outs in foreign.items():
        if not adopt:
            report.blocked += outs
            report.skipped[module] = f"{len(outs)} file(s) of another mod in the way"
            report.add(f"{module or 'files'}: not built, {len(outs)} file(s) the build didn't write are in the way "
                       f"(adopt moves them aside): {outs[:3]}{' ...' if len(outs) > 3 else ''}")
            continue
        for rel in outs:
            try:
                report.add(f"moved aside: {rel} -> {_move_aside(bl2, rel, stamp)}")
                states[rel] = "missing"
            except OSError:                           # the running game holds it: moved at the next start
                held.append(rel)
        if any(rel in held for rel in outs):
            report.skipped[module] = "files of another mod are moved aside at the next start"
    if held:
        manifest[ADOPT] = sorted(set(manifest.get(ADOPT, [])) | set(held))
        report.deferred += held
        _save_manifest(bl2, manifest)
    stopped = set(report.skipped)
    targets = [t for t in targets if t.module not in stopped]
    todo = [t for t in targets if states[t.out] not in ("up to date", "pending")]
    report.warnings += check_sources(tps, todo) if todo else []
    for line in report.warnings[:6]:
        report.add(f"warning: {line}")
        log(f"warning: {line}")
    if len(report.warnings) > 6:
        report.add(f"warning: ... and {len(report.warnings) - 6} more")
    manifest[AUTO] = True
    manifest.pop(UNINSTALL, None)
    for done_count, target in enumerate(todo):
        if progress is not None:
            progress(done_count, len(todo), target.out)
        st = states[target.out]
        path = bl2 / target.out
        if st == "foreign":                           # optional (a required one was moved aside or skipped)
            report.add(f"left as it is (not the build's file): {target.out}")
            continue
        for d in _created_dirs(bl2, target.out):
            if d not in manifest["dirs"]:
                manifest["dirs"].append(d)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + TEMP)
        t0 = time.monotonic()
        try:
            note = target.make(tmp)
            record = {"recipe": target.recipe, "code": _code_stamp(target), "sources": _source_stamps(target),
                      "size": tmp.stat().st_size, "sha1": sha1(tmp), "module": target.module}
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
    if progress is not None:
        progress(len(todo), len(todo), "")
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


def adopt_paths(bl2: Path, rels: list[str]) -> tuple[list[str], list[str]]:
    """Move these files or folders of somebody else's aside (kept under REPLACED): now where they can be, at the next
    start (`apply_adopt`) where the game holds them. Returns (moved now, waiting for the next start)."""
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    moved, held = [], []
    for rel in rels:
        if not (bl2 / rel).exists():
            continue
        try:
            moved.append(f"{rel} -> {_move_aside(bl2, rel, stamp)}")
        except OSError:
            held.append(rel)
    if held:
        manifest = load_manifest(bl2)
        manifest[ADOPT] = sorted(set(manifest.get(ADOPT, [])) | set(held))
        _save_manifest(bl2, manifest)
    return moved, held


def apply_adopt(bl2: Path) -> list[str]:
    """At the start of a session, before the game opens them: move aside the files of somebody else's that an
    adopting build found in its way and couldn't move then (the game held them open)."""
    manifest = load_manifest(bl2)
    waiting = manifest.get(ADOPT) or []
    if not waiting:
        return []
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    done, left = [], []
    for rel in waiting:
        if not (bl2 / rel).exists() or owned(bl2, rel, manifest):
            continue
        try:
            done.append(f"{rel} -> {_move_aside(bl2, rel, stamp)}")
        except OSError:
            left.append(rel)
    if left:
        manifest[ADOPT] = left
    else:
        manifest.pop(ADOPT, None)
    _save_manifest(bl2, manifest)
    return done


def uninstall(bl2: Path, keep: set[str] | None = None) -> list[str]:
    """Remove what the build wrote: recorded files that still match their record, then the folders it created. A
    file the running game holds open stays recorded for `finish_uninstall()` at the next start. `keep`: the
    outputs to leave (what is still ticked: "Remove unused files"); None removes everything."""
    manifest = load_manifest(bl2)
    lines, kept, held = [], {}, {}
    for rel, record in sorted(manifest["files"].items()):
        if keep is not None and rel in keep:
            kept[rel] = record
            continue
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
    if keep is None:
        manifest[AUTO] = False
    if held:
        manifest[UNINSTALL] = sorted(held)
    else:
        manifest.pop(UNINSTALL, None)
    _save_manifest(bl2, manifest)
    return lines


def finish_uninstall(bl2: Path) -> list[str]:
    """At the start of a session, before the game opens our files: the rest of an uninstall run in game."""
    manifest = load_manifest(bl2)
    left = set(manifest.get(UNINSTALL) or [])
    if not left:
        return []
    return uninstall(bl2, keep=set(manifest["files"]) - left)     # only what was held open then


def _recorded_tps(bl2: Path) -> Path | None:
    """The TPS folder the last build used (it may have been given by hand)."""
    recorded = load_manifest(bl2).get("tps")
    return Path(recorded) if recorded else None


def check(bl2: Path, tps: Path | None = None) -> tuple[Path | None, str, dict[str, dict[str, int]]]:
    """Where each enabled module's files stand, without building: (TPS folder or None, how it was found or why not,
    {module: {"up to date"|"missing"|"outdated"|"foreign"|"pending": count}}). Reads only: file sizes and times,
    and what each module's plan lists."""
    manifest = load_manifest(bl2)
    found, how = detect.find_tps(tps or _recorded_tps(bl2), bl2)
    if found is None:
        return None, how, {}
    out: dict[str, dict[str, int]] = {}
    for target in plan(bl2, found):
        st = state(bl2, target, manifest)
        if st == "foreign" and target.optional:
            continue
        counts = out.setdefault(target.module, {})
        counts[st] = counts.get(st, 0) + 1
    return found, how, out


def status(bl2: Path, tps: Path | None = None) -> list[str]:
    found, how = detect.find_tps(tps or _recorded_tps(bl2), bl2)       # as a build would look for it
    lines = [f"TPS: {found} ({how})" if found else how]
    if found is None:
        return lines
    manifest = load_manifest(bl2)
    counts: dict[str, list[str]] = {}
    try:
        targets = plan(bl2, found)
    except ConverterMissing as ex:
        return [*lines, str(ex)]
    for target in targets:
        counts.setdefault(state(bl2, target, manifest), []).append(target.out)
    for st, outs in sorted(counts.items()):
        lines.append(f"{st}: {len(outs)}"
                     + (f"  {outs[:3]}{' ...' if len(outs) > 3 else ''}" if st != "up to date" else ""))
    return lines
