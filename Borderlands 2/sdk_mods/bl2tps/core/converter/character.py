"""Profile-driven converter for FROM-SCRATCH characters (BL2TPS).

Aurelia's `engine/tps2bl2.py` is her OWN converter - her pawn/skill/action-skill roots, her material/FX/texture
paths, her class renames and `STARTUP_KEEP` are baked through every function. A brand-new vault hunter (Wilhelm,
Jack, Nisha, Athena, Claptrap) has none of that, so this is a config-driven converter: a `CharacterProfile`
supplies the per-character data, and `convert()` runs the SAME proven mechanism - reachability closure from the
character's roots, cut by redirecting an out-of-closure or TPS-only export's class to a TPS-only class import BL2
lacks ("BL2 skips exports whose class it lacks"), class renames/substitutions, body-attachment neutralisation,
restamp to BL2's package version.

It reuses the GENERIC helpers and cut-sets from `tps2bl2` (closure/rename_class_imports/substitute_classes/
prefer_default_gravity/neutralize_attachments and the game-wide BODY_/PAWN_CUT_/SKILLS_CUT_/UNLOADABLE sets),
which are TPS-vs-BL2 structural, not Aurelia-specific. It does NOT import or modify any Aurelia DATA, and never
touches tps2bl2's own `convert()` - so the validated baroness is completely unaffected.

Scope of v1: the "streaming" profile (a character's one big package holding pawn + skill tree + action-skill
definition) and the "startup"/"custom" profiles (class mods / head-skin packages). FX/texture carrying and mesh
conversion (which Aurelia needs for her cryo effects) are added per character only if that character needs them.
"""

from __future__ import annotations

import hashlib
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

# The generic engine (upk, tps2bl2) is a flat module dir loaded on sys.path (as Aurelia loads convert/), this mod's own
# in place of another mod's of the same names (build.claim_engine), before the bare imports below.
_ENGINE = Path(__file__).resolve().parent / "engine"
from .build import claim_engine  # noqa: E402

claim_engine()

import tps2bl2  # noqa: E402 - in engine/, on sys.path above
from upk import Package  # noqa: E402


@dataclass(frozen=True)
class CharacterProfile:
    """Everything per-character the converter needs. Paths are TPS object paths inside the character's package."""

    name: str                                              # "Wilhelm"
    # "streaming" profile roots - the one package with the pawn, skill tree and action skill:
    pawn_roots: tuple[str, ...] = ()
    skill_roots: tuple[str, ...] = ()
    action_skill_roots: tuple[str, ...] = ()
    extra_roots: tuple[str, ...] = ()                      # anything else to keep in the streaming closure
    # classes BL2 lacks -> cut (measured per character; stops the closure and marks exports for skipping):
    tps_only_classes: frozenset[str] = frozenset()
    # a TPS-only class import to redirect disabled exports to (BL2 skips them). If None, the first tps_only found:
    disable_marker: str | None = None
    class_renames: dict[str, str] = field(default_factory=dict)        # e.g. his ActionSkill subclass -> "ActionSkill"
    class_substitutes: dict[str, str] = field(default_factory=dict)
    behavior_substitutes: dict[str, str] = field(default_factory=dict)
    # his character materials to keep (else cut, drawn at runtime); and his head/skin material paths:
    body_material_paths: tuple[str, ...] = ()
    custom_material_paths: tuple[str, ...] = ()
    # "startup" profile: object-path prefixes of his to keep (class mods, pools, class id, UI):
    startup_keep: tuple[str, ...] = ()
    # his particle systems to keep in the streaming package (object-path prefixes; else cut): systems, emitters, LOD
    # levels, modules and distributions are tagged properties in Engine classes BL2 has, so they load as they are; their
    # TPS materials stay cut and core/particles.py gives each emitter a runtime one. Every system under them is a root.
    particle_prefixes: tuple[str, ...] = ()
    # his effect meshes (mesh emitters' StaticMeshes) to convert to BL2's layout in place rather than cut
    fx_mesh_prefixes: tuple[str, ...] = ()
    # keep his player-events graph (his body class's PlayerEventDef; else cut: TPS numbers player events differently
    # from BL2 from 23 on). The module then runs only the sequences that answer named events (fragtrap/exeevents.py)
    keep_player_events: bool = False


# ---------------------------------------------------------------- cut predicates (profile-driven)
def _kept_fx(pkg: Package, export: Any, cls: str, profile: CharacterProfile) -> bool:
    """One of his particle systems' parts, or one of his effect meshes that converts (CharacterProfile)."""
    if profile.keep_player_events and cls == "WillowGame.PlayerEventProviderDefinition":
        return True
    if profile.particle_prefixes and cls.startswith(tps2bl2.PARTICLE_CLASS_PREFIXES)             and cls != "Engine.ParticleSystemComponent" and pkg.path_of(export.index).startswith(profile.particle_prefixes):
        return True
    return _convertible_mesh(pkg, export, cls, profile)


def _convertible_mesh(pkg: Package, export: Any, cls: str, profile: CharacterProfile) -> bool:
    if cls != "Engine.StaticMesh":
        return False
    if tps2bl2.convertible_mesh(pkg, export, cls):
        return True
    return (bool(profile.fx_mesh_prefixes) and pkg.path_of(export.index).startswith(profile.fx_mesh_prefixes)
            and tps2bl2.staticmesh.read_tps(tps2bl2._native(pkg, export)) is not None)


def _pawn_cut(profile: CharacterProfile) -> Callable[[Package, Any, str], bool]:
    def cut(pkg: Package, export: Any, cls: str) -> bool:
        if cls in ("Engine.Material", "Engine.MaterialInstanceConstant"):
            return not pkg.path_of(export.index).startswith(profile.body_material_paths)
        if _kept_fx(pkg, export, cls, profile):
            return False
        return (cls in tps2bl2.PAWN_CUT_CLASSES or cls.startswith(tps2bl2.PAWN_CUT_PREFIXES)
                or cls in profile.tps_only_classes or cls in tps2bl2.UNLOADABLE_CLASSES)
    return cut


def _pawn_cut_keeping_sounds(profile: CharacterProfile) -> Callable[[Package, Any, str], bool]:
    base = _pawn_cut(profile)

    def cut(pkg: Package, export: Any, cls: str) -> bool:
        return (cls not in tps2bl2.SOUND_CLASSES and not cls.startswith(tps2bl2.DIALOG_PREFIXES)
                and base(pkg, export, cls))
    return cut


def _skills_cut(profile: CharacterProfile) -> Callable[[Package, Any, str], bool]:
    def cut(pkg: Package, export: Any, cls: str) -> bool:
        if cls in ("Engine.Material", "Engine.MaterialInstanceConstant"):
            return not pkg.path_of(export.index).startswith(profile.body_material_paths)
        if _kept_fx(pkg, export, cls, profile):
            return False
        return (cls in tps2bl2.SKILLS_CUT_CLASSES or cls.startswith(tps2bl2.SKILLS_CUT_PREFIXES)
                or cls in profile.tps_only_classes or cls in tps2bl2.UNLOADABLE_CLASSES)
    return cut


def _streaming_closure(pkg: Package, profile: CharacterProfile) -> set[int]:
    """His pawn (keeping sounds) + his skill tree + action skill + extras - the "skills"-equivalent closure."""
    roots = profile.skill_roots + profile.action_skill_roots + profile.extra_roots
    if profile.particle_prefixes:
        roots += tuple(pkg.path_of(e.index) for e in pkg.exports if pkg.class_of(e) == "Engine.ParticleSystem"
                       and pkg.path_of(e.index).startswith(profile.particle_prefixes))
    return tps2bl2.closure(pkg, profile.pawn_roots, _pawn_cut_keeping_sounds(profile)) | tps2bl2.closure(
        pkg, roots, _skills_cut(profile))


# ---------------------------------------------------------------- the convert
LEFT_OUT_MARKER = "WillowGame.BL2TPS_LeftOut"


def _find_marker(pkg: Package, profile: CharacterProfile) -> Any:
    names = (profile.disable_marker,) if profile.disable_marker else tuple(sorted(profile.tps_only_classes))
    for cls in names:
        imp = pkg.find_import(cls)
        if imp is not None:
            return imp
    # A package with no TPS-only class in it (his look packages): an import of a class neither game has, made for
    # the purpose - BL2 skips an export whose class it can't find, which is all the marker is for.
    return pkg.ensure_class_import(LEFT_OUT_MARKER)


def _under(path: str, prefixes: tuple[str, ...]) -> bool:
    """`path` starts with one of `prefixes`, ignoring case as the game's names do: TPS spells one of Wilhelm's skin
    groups `cd_skins_enforcer_maingame`, and his Bandit skins' materials were cut for it (2026-10-31)."""
    return path.lower().startswith(tuple(p.lower() for p in prefixes))


def _wanted(pkg: Package, export: Any, cls: str, kind: str, profile: CharacterProfile, closure: set[int]) -> bool:
    if kind == "streaming":
        return cls == "Core.Package" or export.index in closure
    if kind == "startup":
        return cls == "Core.Package" or pkg.path_of(export.index).startswith(profile.startup_keep)
    if cls in ("Engine.Material", "Engine.MaterialInstanceConstant"):
        path = pkg.path_of(export.index)
        if kind == "custom" and cls == "Engine.MaterialInstanceConstant" and _under(path, profile.custom_material_paths):
            return True
        return _under(path, profile.body_material_paths)
    if kind == "custom" and cls in tps2bl2.CUSTOM_CLASSES:
        return True
    return cls in tps2bl2.BODY_CLASSES or cls.startswith(tps2bl2.BODY_CLASS_PREFIXES)


def streaming_targets(streaming: str, recipe: str, profile: Callable[[], CharacterProfile],
                      folder: Path | None = None) -> Callable[[Path, Path], list[Any]]:
    """A hunter's build targets for his one streaming package (`streaming`, e.g. "GD_Lawbringer_Streaming_SF.upk"),
    read from TPS's `folder` (default its CookedPCConsole) and written under the same name to BL2's."""
    from .build import COOKED, Target  # noqa: PLC0415 - build imports the package; this module must load first

    def targets(_bl2: Path, tps: Path) -> list[Any]:
        prof = profile()
        src = (tps / folder if folder is not None else tps / "WillowGame" / "CookedPCConsole") / streaming
        out = f"{COOKED.as_posix()}/{streaming}"

        def make(tmp: Path) -> str:
            stats = convert(src, tmp, prof, "streaming")
            return f"{stats['kept']} of {stats['exports']} exports kept"

        return [Target(out, recipe, [src], make, code_extra=f"{prof.name}|{code_digest(prof)}")]
    return targets


# Where TPS keeps a hunter's heads and skins (CD_<Class>_*_SF.upk): the base game's, the Baroness Pack's (Crocus), the
# Claptastic Voyage's and the Holodome's (their licensed content), and the Handsome Jack Doppelganger Pack's (Quince).
LOOK_DIRS = (Path("WillowGame/CookedPCConsole"), Path("DLC/Crocus/Compat/Content"), Path("DLC/Marigold/Lic/Content"),
             Path("DLC/Petunia/Lic/Content"), Path("DLC/Quince/Compat/Content"))
# Where each pack keeps a hunter's look definitions, look items and drop pools: TPS's Startup.upk, and each pack's own
# startup package; its suffix names them (look_groups).
LOOK_DEFINITIONS = ((Path("WillowGame/CookedPCConsole/Startup.upk"), "MainGame"),
                    (Path("DLC/Quince/Compat/Content/Quince_Startup_SF.upk"), "Quince"),
                    (Path("DLC/Crocus/Compat/Content/Crocus_Startup_SF.upk"), "crocus"),
                    (Path("DLC/Marigold/Compat/Content/Marigold_Startup_SF.upk"), "Marigold"),
                    (Path("DLC/Petunia/Compat/Content/Petunia_Startup_SF.upk"), "petunia"))
# TPS's base-game packages of looks and pools have BL2's own names (BL2's hunters' are in them): carried into them,
# TPS's looks had no place there and reached another player's game as None (2026-10-31). They go under names of the
# mod's own, keeping TPS's network identity (upkextract). core/looks.py names the same.
OWN_TOPS = {"GD_AllCustoms_MainGame": "GD_AllCustoms_TPSMainGame",
            "GD_CustomItemPools_MainGame": "GD_CustomItemPools_TPSMainGame"}


def look_groups(cls: str, suffix: str) -> list[tuple[str, str]]:
    """(TPS's path, ours) of a pack's groups of a class's looks: his look definitions; his look items, their balances
    and their card's presentation; and his drop pools (each named after the reward it answers: core/looks.py)."""
    items = f"GD_{cls}_Items_{suffix}"
    paths = (f"GD_AllCustoms_{suffix}.{cls}", f"{items}.{cls}", f"{items}.BalanceDefs",
             f"{items}.AttributePresentation_{cls}", f"GD_CustomItemPools_{suffix}.{cls}")
    return [(path, f"{OWN_TOPS.get(path.split('.')[0], path.split('.')[0])}.{path.partition('.')[2]}") for path in paths]


_plans: dict[tuple[str, str], Any] = {}         # (class, sources digest) -> its texcache.Plan, made once a build


def looks_file(cls: str) -> str:
    """The package of a class's look definitions (every head and skin of his, each pack's too)."""
    return f"BL2TPS_{cls}_Looks_SF.upk"


def looks_cache(cls: str) -> str:
    """His one texture file cache, for every look package of his (its name, without .tfc)."""
    return f"BL2TPS_{cls}_Looks"


def look_sources(tps: Path, cls: str, dirs: tuple[Path, ...] = LOOK_DIRS) -> list[Path]:
    """Every look package of a class in the player's TPS (each pack's only if the player has it), from `dirs`."""
    out = []
    for folder in dirs:
        if (tps / folder).is_dir():
            out += sorted((tps / folder).glob(f"CD_{cls}_*_SF.upk"))
    return out


def look_targets(names: tuple[str, ...], recipe: str, profile: Callable[[], CharacterProfile],
                 folder: Path | None = None, dirs: tuple[Path, ...] = LOOK_DIRS,
                 packs: tuple[str, ...] | None = None) -> Callable[[Path, Path], list[Any]]:
    """Every head and skin of his (2026-10-31; his two defaults only before): each look package (`CD_<Class>_*_SF.upk`,
    from TPS and the packs the player has) converted with the `custom` kind, their textures in one cache of his
    (texcache: compressed, each source block once - 17 MB a skin inline, 0.7 MB so), and his look definitions in a
    package of their own (`looks_file`). `names`: his two default look files, which name the class. `folder` is
    unused (each pack's folder is in LOOK_DIRS). `dirs` and `packs` (LOOK_DEFINITIONS' suffixes) take only some packs:
    Aurelia's Baroness Pack looks come with her own package, her Claptastic Voyage ones so."""
    from .build import COOKED, Target  # noqa: PLC0415

    cls = names[0].split("_")[1]

    def targets(bl2: Path, tps: Path) -> list[Any]:
        import hashlib  # noqa: PLC0415

        prof = profile()
        sources = look_sources(tps, cls, dirs)
        if not sources:
            return []
        digest = hashlib.sha1("\n".join(f"{p.name}:{p.stat().st_size}" for p in sources).encode()).hexdigest()[:12]  # noqa: S324
        groups = tuple({*(p.rstrip(".") for p in prof.body_material_paths if p.startswith("Char_")),
                        *prof.custom_material_paths, f"CD_{cls}"})
        stamp = f"{prof.name}|looks|{digest}|{code_digest(prof)}"

        def plan() -> Any:
            if (cls, digest) not in _plans:
                from .build import engine  # noqa: PLC0415
                (texcache,) = engine("texcache")
                _plans[(cls, digest)] = texcache.Plan(sources, tuple(sorted(groups)), looks_cache(cls))
            return _plans[(cls, digest)]

        out = []
        for src in sources:
            def make(tmp: Path, src: Path = src) -> str:
                stats = convert(src, tmp, prof, "custom", plan=plan(), own_textures=True)
                return f"{stats['kept']} of {stats['exports']} exports kept"

            out.append(Target(f"{COOKED.as_posix()}/{src.name}", recipe, [src], make, code_extra=stamp))

        def make_cache(tmp: Path) -> str:
            return f"{plan().write(looks_cache(cls), tmp)} bytes, {len(sources)} looks' textures"

        out.append(Target(f"{COOKED.as_posix()}/{looks_cache(cls)}.tfc", recipe, sources, make_cache, code_extra=stamp))
        definitions = [(tps / path, suffix) for path, suffix in LOOK_DEFINITIONS
                       if (tps / path).is_file() and (packs is None or suffix in packs)]

        def make_definitions(tmp: Path) -> str:
            return f"{_extract_definitions(definitions, cls, prof, tmp, bl2)} exports"

        out.append(Target(f"{COOKED.as_posix()}/{looks_file(cls)}", recipe, [p for p, _s in definitions],
                          make_definitions, code_extra=stamp))
        return out
    return targets


def _extract_definitions(definitions: list[tuple[Path, str]], cls: str, prof: CharacterProfile, tmp: Path,
                         bl2: Path) -> int:
    """His look definitions, look items and drop pools (each pack's look_groups, whole) into one package."""
    from types import SimpleNamespace  # noqa: PLC0415

    from findexport import PartialPackage, load_any  # noqa: PLC0415 - engine dir, on sys.path
    from upkextract import Extraction  # noqa: PLC0415

    ex = Extraction(f"BL2TPS_{cls}_Looks", any_root=True, keep_all=True, net_identity=tps_identity(bl2))
    bl2_own = _bl2_packages(bl2)
    for path, suffix in definitions:
        pkg = PartialPackage.open(path) if path.name == "Startup.upk" else load_any(path)
        if pkg is None:
            continue
        there = {pkg.path_of(e.index) for e in pkg.exports}
        for group, ours in look_groups(cls, suffix):
            if group not in there:
                continue
            if ours.split(".")[0].lower() in bl2_own:
                raise RuntimeError(f"{ours}: a package of BL2's own name (add it to OWN_TOPS)")
            ex.add(pkg, group, ours)
    header = SimpleNamespace(file_version=832, licensee_version=46, package_flags=0x80880009,
                             engine_version=tps2bl2.BL2_ENGINE_VERSION,
                             cooker_version=tps2bl2.BL2_COOKER_VERSION, package_source=0)
    report = ex.write(tmp, header)
    return sum(n for k, n in report.items() if k.startswith("extracted"))


def natives_file(key: str) -> str:
    """The file a hunter's TPS-only behaviours' settings are written to (core/natives.py reads it)."""
    return f"BL2TPS_{key.capitalize()}_Natives.json"


def natives_targets(key: str, streaming: str, recipe: str, profile: Callable[[], CharacterProfile],
                    folder: Path | None = None, startup_objects: tuple[str, ...] = (),
                    follow: tuple[str, ...] = (),
                    dialog: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())) -> Callable[[Path, Path], list[Any]]:
    """The settings of every behaviour BL2 lacks in his streaming package and in his objects carried from TPS's
    Startup.upk (each a Behavior_DebugMessage in his built files), read from the same TPS packages: core/natives.py
    runs them with these (natives_data.py). And the dialog tags his files name (natives_data.dialog_tags; `dialog`:
    the roots and groups of his own dialog carried by dialog_targets, whose tags come with it)."""
    from .build import COOKED, Target  # noqa: PLC0415

    def targets(_bl2: Path, tps: Path) -> list[Any]:
        prof = profile()
        src = (tps / folder if folder is not None else tps / "WillowGame" / "CookedPCConsole") / streaming
        startup = tps / "WillowGame" / "CookedPCConsole" / "Startup.upk"
        out = f"{COOKED.as_posix()}/{natives_file(key)}"

        def make(tmp: Path) -> str:
            from . import natives_data  # noqa: PLC0415

            classes = set(prof.behavior_substitutes)
            streaming_pkg = Package.load(src)
            data = natives_data.settings(streaming_pkg, classes)
            objects = natives_data.referenced_objects(streaming_pkg, data)
            icons = natives_data.skill_icons(streaming_pkg)
            if startup_objects:
                # read lazily: all of Startup.upk (79 MB and 52,000 exports) in the game's 32-bit process, beside the
                # game, is more than it has to spare (2026-10-18: a build running while a map played sent it to the
                # main menu, twice)
                from findexport import PartialPackage  # noqa: PLC0415 - engine dir, on sys.path

                lazy = PartialPackage.open(startup)
                tops = _follow(startup_objects, follow + _own_tops(prof))
                roots = startup_objects + tuple(o for o in streaming_imports(lazy, src, tops) if o not in startup_objects)
                carried = startup_closure(lazy, roots, tops)
                data.update(natives_data.settings(lazy, classes, carried))
                # what his Startup package carries, for the game to keep: most of it only TPS-native data or a graph's
                # variable values reference, and the collector took it (Wilhelm's class mod bonuses, 2026-10-18)
                data[natives_data.CARRIED] = list(carried)
                objects = natives_data.referenced_objects(lazy, data, objects)
                data[natives_data.DIALOG] = natives_data.dialog_tags(streaming_pkg, lazy, *dialog)
                icons.update(natives_data.skill_icons(lazy, carried))
            data[natives_data.OBJECTS] = objects
            data[natives_data.ICONS] = icons
            natives_data.write(tmp, data)
            return f"settings of {len(data)} TPS-only behaviours"

        digest = hashlib.sha1(Path(__file__).with_name("natives_data.py").read_bytes()  # noqa: S324
                              + "|".join(startup_objects + follow + dialog[0] + dialog[1]).encode()).hexdigest()[:12]
        sources = [src, startup] if startup_objects else [src]
        return [Target(out, recipe, sources, make, code_extra=f"{prof.name}|natives|{digest}|{code_digest(prof)}")]
    return targets


# The languages TPS has its texts in beside English (English is in the packages themselves); Russian only in the
# edition that has it. BL2 has no Russian folder elsewhere, and TPS no Traditional Chinese: those stay English.
TEXT_LANGUAGES = ("DEU", "ESN", "FRA", "ITA", "JPN", "KOR", "RUS")
TEXTS_BASE = Path("WillowGame/Localization")           # TPS's base game's text files (and BL2's own folder)


def text_targets(folder: Path, names: tuple[str, ...]) -> Callable[[Path, Path], list[Any]]:
    """His texts in the game's other languages (skill names and descriptions, his action skill, his class mods):
    TPS's own files, as they are, into the game's folder of each language it has. The engine reads a package's texts
    from `<package>.<language>` when it loads the package, and his converted packages keep TPS's names, so the file
    for the language the game runs in is read by itself (Aurelia's 0.6.0, RESEARCH.md 6.82). `folder`: where TPS
    keeps them, under TPS (`<folder>/<language>/<name>.<language>`). Extras: one another mod put there is left."""
    def targets(bl2: Path, tps: Path) -> list[Any]:
        from .build import Target  # noqa: PLC0415

        def copy(src: Path) -> Callable[[Path], str]:
            def make(tmp: Path) -> str:
                tmp.write_bytes(src.read_bytes())
                return f"{tmp.stat().st_size} bytes"
            return make

        out = []
        for language in TEXT_LANGUAGES:
            if not (bl2 / TEXTS_BASE / language).is_dir():
                continue
            for name in names:
                src = tps / folder / language / f"{name}.{language}"
                if src.is_file():
                    out.append(Target(f"{TEXTS_BASE.as_posix()}/{language}/{name}.{language}", "texts", [src],
                                      copy(src), optional=True))
        return out
    return targets


def combined(*providers: Callable[[Path, Path], list[Any]]) -> Callable[[Path, Path], list[Any]]:
    """One targets provider made of several (his streaming package and his Startup objects)."""
    def targets(bl2: Path, tps: Path) -> list[Any]:
        return [t for provider in providers for t in provider(bl2, tps)]
    return targets


def startup_file(key: str) -> str:
    """The file a hunter's objects from TPS's Startup.upk are carried in (loaded before his streaming package)."""
    return f"BL2TPS_{key.capitalize()}_Startup_SF.upk"


# What a carried object may reference that is never carried with it: talk, sound and Flash (BL2 can't use TPS's).
_NOT_FOLLOWED = ("GearboxFramework.GearboxDialog", "WillowGame.WillowDialog", "GearboxFramework.Behavior_TriggerDialog",
                 "Engine.AkEvent", "Engine.AkBank", "Core.Package", "GFxUI.SwfMovie", "Engine.SwfMovie")
_DIALOG_NOT_FOLLOWED = ("Engine.AkBank", "Core.Package", "GFxUI.SwfMovie", "Engine.SwfMovie")   # dialog_targets


def _own_tops(profile: CharacterProfile) -> tuple[str, ...]:
    """His own skill packages (his action skill's and extras'): what his streaming package imports from them that
    sits in Startup.upk is his (Wilhelm's class mod bonuses, GD_Enforcer_Skills.SkillGradeModifiers)."""
    return tuple(sorted({r.split(".")[0] for r in profile.action_skill_roots + profile.extra_roots}))


def _tps_streaming(tps: Path, streaming: str | None) -> Path | None:
    return tps / "WillowGame" / "CookedPCConsole" / streaming if streaming else None


def _follow(objects: tuple[str, ...], extra: tuple[str, ...]) -> tuple[str, ...]:
    """The top packages a hunter's Startup carry follows: his objects' own, and `extra` (TPS-only packages his skills
    use, such as Athena's bleed, GD_Bleed: BL2 has none of it)."""
    return tuple(sorted({o.split(".")[0] for o in objects} | set(extra)))


def streaming_imports(pkg: Any, streaming: Path | None, tops: tuple[str, ...]) -> tuple[str, ...]:
    """What his TPS streaming package imports from Startup.upk (`pkg`) inside the top packages `tops`: carried too, or
    they are None in BL2 (2026-10-18, dev/missing_imports.py: class mods' skill bonuses, Showdown's lifesteal, You've
    Got Red On You's damage formula, Athena's bleed effects). Each as its top-level object."""
    if streaming is None or not streaming.is_file():
        return ()
    source = Package.load(streaming)
    exported = {pkg.path_of(e.index): e.index for e in pkg.exports}
    out: list[str] = []
    for imp in source.imports:
        if imp.class_name in ("Package", "Class"):
            continue
        path = source.path_of(imp.index)
        if path.split(".")[0] not in tops or path not in exported:
            continue
        index = exported[path]
        while True:                                     # its top-level object: the one whose outer is a package
            outer = pkg.exports[index - 1].outer
            if outer <= 0 or pkg.class_of(pkg.exports[outer - 1]) == "Core.Package":
                break
            index = outer
        whole = pkg.path_of(index)
        if whole not in out:
            out.append(whole)
    return tuple(out)


def startup_closure(pkg: Any, objects: tuple[str, ...], follow: tuple[str, ...] | None = None,
                    skip: tuple[str, ...] = _NOT_FOLLOWED) -> tuple[str, ...]:
    """`objects` and every object in Startup.upk they reference, and those reference, ... inside the top packages
    `follow` (by default the objects' own: his skill packages). A reference left behind is an import BL2 resolves to
    None unless it has the object itself: VaultHunter.EXE's analyzer switched on 15 situation skills that weren't
    carried (2026-10-18, dev/startup_closure.py). Each added object is a top-level one (its outer a package), so it
    comes whole, with its parts."""
    import struct  # noqa: PLC0415

    from props import ctx_for, props  # noqa: PLC0415 - engine dir, on sys.path
    from upkextract import _graph_layout  # noqa: PLC0415

    tops = tuple(f"{t}." for t in (follow or sorted({o.split(".")[0] for o in objects})))
    load = getattr(__import__("upkextract"), "_load")
    paths = {e.index: pkg.path_of(e.index) for e in pkg.exports}
    by_path = {p: i for i, p in paths.items()}

    def top_object(index: int) -> int:
        while True:
            outer = pkg.exports[index - 1].outer
            if outer <= 0 or pkg.class_of(pkg.exports[outer - 1]) == "Core.Package":
                return index
            index = outer

    chosen = list(objects)
    seen = set(chosen)
    queue = list(objects)
    ctx = ctx_for(pkg)
    while queue:
        root = queue.pop()
        for index, path in paths.items():
            if path != root and not path.startswith(root + "."):
                continue
            export = pkg.exports[index - 1]
            load(pkg, export)
            tags, end = pkg.tagged_properties(export)
            if not tags:
                continue
            # a property's value, and a list of references (printed on its own line: "['A', 'B']")
            values = [v.strip(" '[]") for line in props(ctx, tags[0].tag_pos, end)[1]
                      if " = " in line or line.strip().startswith("['")
                      for v in (line.split(" = ", 1)[1] if " = " in line else line).split(",")]
            # and the references in a behaviour graph's variable data (an attribute's formula: You've Got Red On
            # You's damage, 2026-10-18), which aren't tagged properties
            stop = export.serial_offset + export.serial_size
            for at in _graph_layout(pkg, export, end, stop) or ():
                ref = struct.unpack_from("<i", pkg.buf, end + at)[0]
                if ref > 0:
                    values.append(pkg.path_of(ref))
            for value in values:
                target = by_path.get(value)
                if target is None or not value.startswith(tops):
                    continue
                if pkg.class_of(pkg.exports[target - 1]).startswith(skip):
                    continue
                whole = paths[top_object(target)]
                if whole not in seen and not any(whole.startswith(o + ".") for o in seen):
                    seen.add(whole)
                    chosen.append(whole)
                    queue.append(whole)
    return tuple(chosen)


def startup_targets(key: str, objects: tuple[str, ...], recipe: str, profile: Callable[[], CharacterProfile],
                    source: Path | None = None, follow: tuple[str, ...] = (),
                    streaming: str | None = None, exact: tuple[str, ...] = ()) -> Callable[[Path, Path], list[Any]]:
    """His objects that TPS keeps in its shared Startup.upk (BL2 never loads it), carried into a package of his own.

    His streaming package imports them (Showdown's duration, Athena's Xiphos skills, VaultHunter.EXE's package
    weights...), and an import of an object no loaded file has is None in BL2: Showdown ran for 0 s (2026-10-18). Each
    object keeps its own path (`Extraction.any_root`), so once this package is loaded first, his streaming package's
    imports find them; their references out stay imports (BL2 has most), and a TPS-only resolver among their parts
    becomes a stand-in (never a hole). `objects`: measured per hunter (dev/measure_hunter.py + a check in the game of
    which of his Startup references BL2 lacks).

    `exact`: objects carried as they are, with their parts and nothing they reference (a flag, an attribute, a skill
    constraint in a package BL2 has too, such as D_Attributes or GD_AI_Flags: following that whole package would carry
    BL2's own objects, to be loaded over the ones in memory)."""
    from .build import COOKED, Target  # noqa: PLC0415

    def targets(bl2: Path, tps: Path) -> list[Any]:
        if not objects and not exact:
            return []
        prof = profile()
        src = tps / (source or Path("WillowGame/CookedPCConsole/Startup.upk"))
        out = f"{COOKED.as_posix()}/{startup_file(key)}"

        def make(tmp: Path) -> str:
            from findexport import PartialPackage  # noqa: PLC0415 - engine dir, on sys.path

            pkg = PartialPackage.open(src)
            tops = _follow(objects, follow + _own_tops(prof))
            roots = objects + tuple(o for o in streaming_imports(pkg, _tps_streaming(tps, streaming), tops)
                                    if o not in objects)
            carried = startup_closure(pkg, roots, tops) if objects else ()
            carried = tuple(dict.fromkeys(carried + exact))
            exports = _extract(pkg, carried, prof, tmp, f"BL2TPS_{key.capitalize()}_Startup", bl2)
            return (f"{len(objects)} objects (+{len(carried) - len(objects)} they use) from TPS's Startup.upk "
                    f"({exports} exports)")

        digest = __import__("hashlib").sha1("\n".join(objects + follow + exact).encode()).hexdigest()[:12]  # noqa: S324
        return [Target(out, recipe, [src], make, code_extra=f"{prof.name}|{digest}|{code_digest(prof)}")]
    return targets


def _bl2_packages(bl2: Path) -> frozenset[str]:
    """The names of BL2's own packages (its GUID caches: the game's and each DLC's), lower case; read once a game."""
    key = str(bl2)
    if key not in _BL2_PACKAGES:
        from guidcache import read  # noqa: PLC0415 - engine dir, on sys.path

        cooked = bl2 / "WillowGame" / "CookedPCConsole"
        caches = [cooked / "GuidCache.upk", cooked / "GuidCache_maingamerefs.upk",
                  *sorted((bl2 / "DLC").glob("*/Compat/Content/GuidCache_*.upk"))]
        _BL2_PACKAGES[key] = frozenset(k[0].lower() for path in caches if path.is_file() for k in read(path))
    return _BL2_PACKAGES[key]


_BL2_PACKAGES: dict[str, frozenset[str]] = {}


def tps_identity(bl2: Path) -> Callable[[str], bool]:
    """For Extraction.net_identity: a package BL2 doesn't have keeps TPS's network identity in our files (a hunter's
    skills package, carried in part into his startup file, is named between two games only so)."""
    known = _bl2_packages(bl2)
    if not known:
        raise RuntimeError(f"BL2's GUID caches aren't in {bl2}: which packages are BL2's can't be told")
    return lambda top: top.lower() not in known


def _extract(pkg: Any, carried: tuple[str, ...], prof: CharacterProfile, tmp: Path, name: str, bl2: Path) -> int:
    """`carried` (top-level objects of TPS's Startup.upk, each whole) written to a package of their own, each keeping
    its path; a TPS-only class among them becomes its stand-in. Returns how many exports were written."""
    from types import SimpleNamespace  # noqa: PLC0415

    from upkextract import Extraction  # noqa: PLC0415 - engine dir, on sys.path

    ex = Extraction(name, any_root=True, keep_all=True, net_identity=tps_identity(bl2))
    members = [e for e in pkg.exports if pkg.path_of(e.index).split(".")[0] in {o.split(".")[0] for o in carried}
               and any(pkg.path_of(e.index) == o or pkg.path_of(e.index).startswith(o + ".") for o in carried)]
    for cls in {pkg.class_of(e) for e in members}:
        if (cls in prof.tps_only_classes or cls.split(".")[-1].startswith(("Oz", "OZ"))) and stand_in(cls):
            ex.class_map[cls] = stand_in(cls)
        elif cls in prof.behavior_substitutes:              # a TPS-only behaviour: a hole otherwise (natives.py runs it)
            ex.class_map[cls] = prof.behavior_substitutes[cls]
    for path in carried:
        ex.add(pkg, path, path)
    header = SimpleNamespace(file_version=832, licensee_version=46, package_flags=0x80880009,
                             engine_version=tps2bl2.BL2_ENGINE_VERSION,
                             cooker_version=tps2bl2.BL2_COOKER_VERSION, package_source=0)
    report = ex.write(tmp, header)
    return sum(n for k, n in report.items() if k.startswith("extracted"))


def dialog_file(key: str) -> str:
    """The file a hunter's own dialog from TPS's Startup.upk is carried in (loaded after his Startup objects)."""
    return f"BL2TPS_{key.capitalize()}_Dialog_SF.upk"


def dialog_targets(key: str, roots: tuple[str, ...], within: tuple[str, ...], recipe: str,
                   profile: Callable[[], CharacterProfile]) -> Callable[[Path, Path], list[Any]]:
    """His own dialog, where TPS keeps it in its Startup.upk (Claptrap's: his dialog group, its own event tags and the
    AkEvents of his lines), carried into a package of his own: `roots` and what they reference inside `within` (whole
    groups: `GD_Cork_Dialog_Player.VOBD_Player_Prototype`, `Ake_Cork_VOBD.Cork_VOBD_PL_Prototype`), nothing else. The
    event tags every hunter shares stay references out, which core/hunter.py makes (make_dialog): carried here, they
    would be loaded over the copies already made for another hunter."""
    from .build import COOKED, Target  # noqa: PLC0415

    def targets(bl2: Path, tps: Path) -> list[Any]:
        if not roots:
            return []
        prof = profile()
        src = tps / "WillowGame" / "CookedPCConsole" / "Startup.upk"
        out = f"{COOKED.as_posix()}/{dialog_file(key)}"

        def make(tmp: Path) -> str:
            from findexport import PartialPackage  # noqa: PLC0415 - engine dir, on sys.path

            pkg = PartialPackage.open(src)
            carried = startup_closure(pkg, roots, within, skip=_DIALOG_NOT_FOLLOWED)
            exports = _extract(pkg, carried, prof, tmp, f"BL2TPS_{key.capitalize()}_Dialog", bl2)
            return f"his dialog: {len(carried)} objects from TPS's Startup.upk ({exports} exports)"

        digest = __import__("hashlib").sha1("\n".join(roots + within).encode()).hexdigest()[:12]  # noqa: S324
        return [Target(out, recipe, [src], make, code_extra=f"{prof.name}|dialog|{digest}|{code_digest(prof)}")]
    return targets


def ui_file(key: str) -> str:
    """The file a hunter's UI art from TPS is carried in (loaded with his Startup objects)."""
    return f"BL2TPS_{key.capitalize()}_UI_SF.upk"


def ui_targets(key: str, objects: tuple[str, ...], recipe: str, profile: Callable[[], CharacterProfile],
               source: Path = Path("WillowGame/CookedPCConsole/Startup.upk"),
               streaming: Path | None = None) -> Callable[[Path, Path], list[Any]]:
    """His UI art from TPS (its Startup.upk, or his DLC's startup package `source`): his portrait, character icons and
    action-skill icon movies (core/roster.py puts them on his name id) and, for a hunter whose skill pictures TPS keeps
    there, his icon package (core/skillicons.py draws from it). `objects` are top-level objects, or a package with a
    final "." for all of it. A texture is carried with its pixels inline: TPS keeps them in its CharTextures.tfc, and
    BL2 has a cache of that name of its own. What his streaming package (`streaming`, under TPS) has already is left
    out, never loaded twice."""
    from .build import COOKED, Target  # noqa: PLC0415

    def targets(bl2: Path, tps: Path) -> list[Any]:
        if not objects:
            return []
        prof = profile()
        src = tps / source
        out = f"{COOKED.as_posix()}/{ui_file(key)}"

        def make(tmp: Path) -> str:
            from types import SimpleNamespace  # noqa: PLC0415

            import texdump  # noqa: PLC0415 - engine dir, on sys.path
            from findexport import PartialPackage, load_any  # noqa: PLC0415
            from upkextract import Extraction, _load  # noqa: PLC0415

            # Startup.upk read lazily (all of it is more than the game's 32-bit process has to spare); a DLC's whole
            pkg = PartialPackage.open(src) if src.name == "Startup.upk" else load_any(src)
            if pkg is None:
                raise ValueError(f"{src.name} can't be read")
            own = set()
            if streaming is not None and (tps / streaming).is_file():
                theirs = Package.load(tps / streaming)
                own = {theirs.path_of(e.index) for e in theirs.exports}
            wanted = [o for o in objects if not o.endswith(".")]
            groups = tuple(o for o in objects if o.endswith("."))
            ex = Extraction(f"BL2TPS_{key.capitalize()}_UI", any_root=True, keep_all=True,
                            net_identity=tps_identity(bl2))
            movies = textures = 0
            for e in pkg.exports:
                path = pkg.path_of(e.index)
                if path in own or not (path in wanted or (path.startswith(groups) and path.count(".") == 1)):
                    continue
                cls = pkg.class_of(e)
                if cls == "Engine.Texture2D":
                    _load(pkg, e)
                    _values, levels = texdump.mips(pkg, e, [src.parent])
                    if not levels or any(data is None for _w, _h, data in levels):
                        raise ValueError(f"{path}: a mip can't be read")
                    ex.add_texture(pkg, path, path, levels)
                    textures += 1
                elif cls.endswith(".SwfMovie") and path in wanted:     # an icon package's own movie isn't wanted
                    ex.add(pkg, path, path)
                    movies += 1
            header = SimpleNamespace(file_version=832, licensee_version=46, package_flags=0x80880009,
                                     engine_version=tps2bl2.BL2_ENGINE_VERSION,
                                     cooker_version=tps2bl2.BL2_COOKER_VERSION, package_source=0)
            ex.write(tmp, header)
            return f"his UI art: {movies} movies, {textures} textures from {src.name}"

        digest = __import__("hashlib").sha1("\n".join(objects).encode()).hexdigest()[:12]  # noqa: S324
        sources = [src] + ([tps / streaming] if streaming is not None and (tps / streaming).is_file() else [])
        return [Target(out, recipe, sources, make, code_extra=f"{prof.name}|ui|{digest}|{code_digest(prof)}")]
    return targets


def meter_file(key: str) -> str:
    """The file a hunter's action-skill meter textures are carried in (loaded with his Startup objects; core/meters.py)."""
    return f"BL2TPS_{key.capitalize()}_Meter_SF.upk"


def meter_movie_file(key: str) -> str:
    """His meter movie (GFx bytes), beside it: core/meters.py makes it a SwfMovie of his meter package."""
    return f"BL2TPS_{key.capitalize()}_Meter.gfx"


def meter_top(key: str) -> str:
    return f"BL2TPS_{key.capitalize()}_Meter"


HUD_MOVIE = "UI_HUD.HUD"


def meter_targets(key: str, label: str, profile: Callable[[], CharacterProfile], recipe: str = "meter",
                  source: Path = Path("WillowGame/CookedPCConsole/Startup.upk")) -> Callable[[Path, Path], list[Any]]:
    """His own action-skill meter from TPS's HUD movie (engine/hudmeter.py: the clip TPS's HUD places at `label`, cut
    into a movie of his own), and the HUD textures it draws, carried inline under his meter package (BL2's UI_HUD has
    textures of the same names)."""
    from .build import COOKED, Target  # noqa: PLC0415

    def targets(bl2: Path, tps: Path) -> list[Any]:
        prof = profile()
        src = tps / source

        def _hud(pkg: Any) -> Any:
            import struct as _struct  # noqa: PLC0415

            import hudmeter  # noqa: PLC0415 - engine dir, on sys.path
            from upkextract import _load  # noqa: PLC0415

            for e in pkg.exports:
                if pkg.path_of(e.index) == HUD_MOVIE and pkg.class_of(e).endswith("SwfMovie"):
                    _load(pkg, e)
                    tags, _end = pkg.tagged_properties(e)
                    for tag in tags:
                        if pkg.names[_struct.unpack_from("<i", pkg.buf, tag.tag_pos)[0]].text == "RawData":
                            pos = tag.tag_pos + 24
                            n = _struct.unpack_from("<i", pkg.buf, pos)[0]
                            return hudmeter.Hud(bytes(pkg.buf[pos + 4:pos + 4 + n]))
            raise ValueError(f"no {HUD_MOVIE} movie in {src.name}")

        def _meter(hud: Any) -> tuple[bytes, list[str]]:
            import hudmeter  # noqa: PLC0415

            root = hudmeter.clip_of(hud, label)
            if root is None:
                raise ValueError(f"no meter clip at {label} in {HUD_MOVIE}")
            return hud.meter(root, {})

        def make_movie(tmp: Path) -> str:
            from findexport import PartialPackage  # noqa: PLC0415

            data, images = _meter(_hud(PartialPackage.open(src)))
            tmp.write_bytes(data)
            return f"his meter movie ({len(data)} bytes, {len(images)} pictures) from {HUD_MOVIE}"

        def make_textures(tmp: Path) -> str:
            from types import SimpleNamespace  # noqa: PLC0415

            import texdump  # noqa: PLC0415 - engine dir, on sys.path
            from findexport import PartialPackage  # noqa: PLC0415
            from upkextract import Extraction, _load  # noqa: PLC0415

            pkg = PartialPackage.open(src)
            _data, images = _meter(_hud(pkg))
            wanted = {f"UI_HUD.{name}" for name in images}
            ex = Extraction(meter_top(key), any_root=True, keep_all=True)
            carried = 0
            for e in pkg.exports:
                path = pkg.path_of(e.index)
                if path not in wanted or pkg.class_of(e) != "Engine.Texture2D":
                    continue
                _load(pkg, e)
                _values, levels = texdump.mips(pkg, e, [src.parent])
                if not levels or any(data is None for _w, _h, data in levels):
                    raise ValueError(f"{path}: a mip can't be read")
                ex.add_texture(pkg, path, f"{meter_top(key)}.{path.split('.')[-1]}", levels)
                carried += 1
            header = SimpleNamespace(file_version=832, licensee_version=46, package_flags=0x80880009,
                                     engine_version=tps2bl2.BL2_ENGINE_VERSION,
                                     cooker_version=tps2bl2.BL2_COOKER_VERSION, package_source=0)
            ex.write(tmp, header)
            return f"his meter's {carried} pictures from {src.name}"

        stamp = f"{prof.name}|meter|{label}|{code_digest(prof)}"
        return [Target(f"{COOKED.as_posix()}/{meter_movie_file(key)}", recipe, [src], make_movie, code_extra=stamp),
                Target(f"{COOKED.as_posix()}/{meter_file(key)}", recipe, [src], make_textures, code_extra=stamp)]
    return targets


def meshes_file(key: str) -> str:
    """The file a hunter's carried static meshes are in (loaded with his Startup objects; core/hunter.py)."""
    return f"BL2TPS_{key.capitalize()}_Meshes_SF.upk"


def meshes_top(key: str) -> str:
    """Their package: each mesh is `<top>.Meshes.<its name>`."""
    return f"BL2TPS_{key.capitalize()}_Meshes"


def mesh_targets(key: str, meshes: tuple[str, ...], recipe: str, profile: Callable[[], CharacterProfile],
                 streaming: str, folder: Path | None = None) -> Callable[[Path, Path], list[Any]]:
    """Static meshes he shows that his streaming package can't carry for BL2 (Athena's sword, Nisha's detonator: their
    body class's melee mesh), converted to BL2's layout in a package of their own (upkextract.add_mesh), under a path
    nothing of BL2's names. Converted in his streaming package, where his body class named them, BL2's own melee code
    reached them and stopped the game on an array assertion (2026-11-20); so they stay out of it, and the mod draws
    them on components of its own (core/behaviours.PLAIN_MELEE)."""
    from .build import COOKED, Target  # noqa: PLC0415

    def targets(_bl2: Path, tps: Path) -> list[Any]:
        if not meshes:
            return []
        prof = profile()
        src = (tps / folder if folder is not None else tps / "WillowGame" / "CookedPCConsole") / streaming
        out = f"{COOKED.as_posix()}/{meshes_file(key)}"

        def make(tmp: Path) -> str:
            from types import SimpleNamespace  # noqa: PLC0415

            from upkextract import Extraction  # noqa: PLC0415 - engine dir, on sys.path

            pkg = Package.load(src)
            ex = Extraction(meshes_top(key))
            for path in meshes:
                ex.add_mesh(pkg, path)
            header = SimpleNamespace(file_version=832, licensee_version=46, package_flags=0x80880009,
                                     engine_version=tps2bl2.BL2_ENGINE_VERSION,
                                     cooker_version=tps2bl2.BL2_COOKER_VERSION, package_source=0)
            ex.write(tmp, header)
            return f"{len(meshes)} static meshes from {src.name}"

        digest = hashlib.sha1(chr(10).join(meshes).encode()).hexdigest()[:12]  # noqa: S324 - a fingerprint
        return [Target(out, recipe, [src], make, code_extra=f"{prof.name}|meshes|{digest}|{code_digest(prof)}")]
    return targets


def code_digest(profile: CharacterProfile) -> str:
    """What else decides a hunter's output besides the engine modules (which the recipe's code stamp hashes): his
    profile and this converter. Folded into his targets' stamp, so a profile or converter edit rebuilds his files."""
    import hashlib  # noqa: PLC0415

    h = hashlib.sha1(repr(sorted((k, sorted(v.items()) if isinstance(v, dict) else sorted(v) if isinstance(v, frozenset)
                                  else v) for k, v in vars(profile).items())).encode())  # noqa: S324 - a fingerprint
    h.update(Path(__file__).read_bytes())
    return h.hexdigest()[:16]


# TPS objects BL2 has under another name, which a hunter's files name: each import pointed at BL2's (same outer, so only
# its name changes). TPS splits accuracy recovery in two, idle and while firing; BL2 has the idle one only, which
# Showdown's and Jack's Compound Interest and Incentives raise in its place (2026-10-18, dev/missing_imports.py).
OBJECT_IMPORT_RENAMES = {
    "D_Attributes.AccuracyResourcePool.AccuracyActiveRegenerationRate": "AccuracyOnIdleRegenerationRate",
}


def rename_object_imports(pkg: Any, renames: dict[str, str] = OBJECT_IMPORT_RENAMES) -> int:
    """Point each import in `renames` (by path) at BL2's object of that name. Returns how many were changed."""
    done = 0
    for imp in pkg.imports:
        new = renames.get(pkg.path_of(imp.index))
        if new is not None:
            pkg.rename_import(imp, new)
            done += 1
    return done


# A resolver or an evaluator is never cut: the object that holds one (an attribute's ValueResolverChain, a flag's
# ValueResolver, a Conditional's evaluator) is kept, and BL2's native code reads through the hole. Measured
# 2026-10-18: Jack's Digi-Jack crashed the game (a null read) seconds after he came - his skill attributes' chains
# were [None] and an AI flag's resolver None, all TPS-only classes cut. Each becomes a BL2 class that yields
# nothing on its own (by the end of its class name); its TPS settings are lost with the class.
SAFE_STAND_INS = (("AttributeValueResolver", "GearboxFramework.ConstantAttributeValueResolver"),
                  ("FlagValueResolver", "GearboxFramework.ObjectPropertyFlagValueResolver"),
                  ("ExpressionEvaluator", "WillowGame.HealthStateExpressionEvaluator"))


def stand_in(cls: str) -> str | None:
    """The BL2 class a TPS-only resolver or evaluator becomes, or None if `cls` is neither."""
    return next((bl2 for suffix, bl2 in SAFE_STAND_INS if cls.endswith(suffix)), None)


def _effective(profile: CharacterProfile) -> CharacterProfile:
    """The profile with its TPS-only resolvers and evaluators moved from cut to stand-ins."""
    safe = {cls: stand_in(cls) for cls in profile.tps_only_classes if stand_in(cls)}
    if not safe:
        return profile
    return replace(profile, tps_only_classes=frozenset(set(profile.tps_only_classes) - set(safe)),
                   class_substitutes={**profile.class_substitutes, **safe})


# TPS's texture groups BL2 lacks -> BL2's. BL2 reads a group it doesn't know as TEXTUREGROUP_MAX and draws the
# texture from its one smallest mip: Wilhelm's body and every skin of his (326 textures, all TPS's WorldAtlas) came out
# flat green (a player's report, 2026-11-18; his head, in TPS's Character group, was fine).
BL2_TEXTURE_GROUPS = {"TEXTUREGROUP_WorldAtlas": ("TEXTUREGROUP_Character", "TEXTUREGROUP_CharacterNormalMap")}
NORMAL_MAP_SUFFIXES = ("_norm", "_nrm", "_normal", "_n")


def _bl2_texture_groups(pkg: Package, kept: set[int]) -> int:
    """Each kept texture in a group BL2 lacks moved to BL2's (a normal map to its normal-map group, by its name).
    Returns how many."""
    import struct  # noqa: PLC0415

    have = {n.text: i for i, n in enumerate(pkg.names)}
    if not any(name in have for name in BL2_TEXTURE_GROUPS):
        return 0
    pkg.add_names([g for pair in BL2_TEXTURE_GROUPS.values() for g in pair])
    index = {n.text: i for i, n in enumerate(pkg.names)}
    moved = 0
    for e in pkg.exports:
        if e.index not in kept or pkg.class_of(e) != "Engine.Texture2D":
            continue
        tags, _end = pkg.tagged_properties(e)
        for tag in tags:
            if tag.name != "LODGroup" or tag.type != "ByteProperty" or tag.size != 8:
                continue
            group = pkg.names[struct.unpack_from("<i", pkg.buf, tag.value_pos)[0]].text
            if group in BL2_TEXTURE_GROUPS:
                plain, normal = BL2_TEXTURE_GROUPS[group]
                name = pkg.names[e.name_idx].text.lower()
                struct.pack_into("<ii", pkg.buf, tag.value_pos, index[normal if name.endswith(NORMAL_MAP_SUFFIXES)
                                                                     else plain], 0)
                moved += 1
    return moved


def _own_textures(pkg: Package, kept: set[int], profile: CharacterProfile) -> int:
    """A look package's copies of his body's textures (`Char_Co_<Class>.Texture.*`) moved under the look's own group
    (`CD_Skins_<Class>_MainGame`): his body package has loaded those paths already, and a second package bringing an
    object of a loaded path is loaded into it. Aurelia's two copies are the same bytes (both stream from her carried
    cache); a hunter's differ (his body's inline, a look's in his own cache), and asking for one of his skins crashed
    the game (2026-10-18, again 2026-10-30)."""
    import struct  # noqa: PLC0415

    bodies = tuple(p for p in profile.body_material_paths if p.startswith("Char_"))
    groups = [e for e in pkg.exports if e.index in kept and pkg.class_of(e) == "Core.Package"
              and _under(pkg.path_of(e.index), profile.custom_material_paths) and e.outer == 0]
    if not bodies or not groups:
        return 0
    home = groups[0]
    taken = {e.name_idx for e in pkg.exports if e.outer == home.index}
    moved = 0
    for e in pkg.exports:
        if e.index not in kept or pkg.class_of(e) != "Engine.Texture2D":
            continue
        if not pkg.path_of(e.index).startswith(bodies) or e.name_idx in taken:
            continue
        struct.pack_into("<i", pkg.buf, e.pos + 8, home.index)
        e.outer = home.index
        taken.add(e.name_idx)
        moved += 1
    return moved


def convert(src: Path, dst: Path, profile: CharacterProfile, kind: str = "streaming", plan: Any = None,
            own_textures: bool = False) -> dict[str, int]:
    """Convert one of a from-scratch character's TPS packages to BL2. `kind`: streaming | startup | custom.
    Returns {exports, kept}. Mirrors tps2bl2.convert's mechanism, profile-driven; no Aurelia data. `plan` (a
    texcache.Plan, his look packages'): textures of his groups stream from his own caches instead of going inline."""
    profile = _effective(profile)
    pkg = Package.load(src)
    stats: dict[str, int] = {}
    if kind == "streaming":
        tps2bl2.rename_class_imports(pkg, profile.class_renames)
        stats["imports pointed at BL2's"] = rename_object_imports(pkg)
    marker = _find_marker(pkg, profile)
    tps2bl2.prefer_default_gravity(pkg)
    subs = {**profile.class_substitutes, **(profile.behavior_substitutes if kind == "streaming" else {})}
    if subs:
        # substitute_classes points exports at an import the package already has, and silently skips a target it
        # lacks (which would leave the TPS class: cut, or a hole). Every target in use is imported first.
        present = {pkg.class_of(e) for e in pkg.exports}
        for target in {bl2 for tps_cls, bl2 in subs.items() if tps_cls in present}:
            pkg.ensure_class_import(target)
        tps2bl2.substitute_classes(pkg, subs)
    closure = _streaming_closure(pkg, profile) if kind == "streaming" else set()
    # Convertible static meshes in the closure are CONVERTED to BL2's layout, not cut.
    meshes = ({e.index for e in pkg.exports
               if e.index in closure and _convertible_mesh(pkg, e, pkg.class_of(e), profile)}
              if kind == "streaming" else set())

    disabled: set[int] = set()
    for e in pkg.exports:
        cls = pkg.class_of(e)
        if cls in profile.tps_only_classes:
            disabled.add(e.index)
        elif cls in tps2bl2.UNLOADABLE_CLASSES and e.index not in meshes:
            disabled.add(e.index)
        elif not _wanted(pkg, e, cls, kind, profile, closure):
            disabled.add(e.index)
    # subobjects of a disabled export have no outer -> disable them too
    changed = True
    while changed:
        changed = False
        for e in pkg.exports:
            if e.index not in disabled and e.outer in disabled:
                disabled.add(e.index)
                changed = True
    # redirect each disabled export (that BL2 could otherwise try to make) to the TPS-only marker class
    for index in disabled:
        e = pkg.exports[index - 1]
        if pkg.class_of(e) not in profile.tps_only_classes:
            pkg.disable_export(e, marker.index)
    # kept material instances point at a BL2 master; neutralise body attachments; inline textures that name an
    # uncarried cache; convert the kept meshes - exactly as tps2bl2's tail does, then restamp to BL2's version.
    for e in pkg.exports:
        if e.index not in disabled and pkg.class_of(e) == "Engine.MaterialInstanceConstant":
            tps2bl2.fix_material_instance(pkg, e)
    tps2bl2.neutralize_attachments(pkg, disabled)
    kept = {e.index for e in pkg.exports} - disabled
    if plan is not None:
        plan.apply(pkg, kept)
    tps2bl2.inline_textures(pkg, src, kept, None, own=tuple(plan.names()) if plan is not None else ())
    if kind == "custom" and own_textures:
        stats["textures moved under the look's own group"] = _own_textures(pkg, kept, profile)
    stats["textures given a group BL2 has"] = _bl2_texture_groups(pkg, kept)
    if kind == "streaming":
        tps2bl2.convert_static_meshes(pkg, meshes - disabled)
    pkg.save(dst, engine_version=tps2bl2.BL2_ENGINE_VERSION, cooker_version=tps2bl2.BL2_COOKER_VERSION)
    stats["exports"] = len(pkg.exports)
    stats["kept"] = len(pkg.exports) - len(disabled)
    return stats
