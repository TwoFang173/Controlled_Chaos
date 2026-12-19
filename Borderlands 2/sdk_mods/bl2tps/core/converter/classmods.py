"""A hunter's own class mods from TPS (common to legendary, the Holodome's too), carried into a package of his.

TPS keeps them in its shared Startup.upk (Wilhelm, Nisha, Athena, Claptrap) or his pack's startup package (Jack), in
groups named after his class (`Enforcer`, `Lawbringer`, `Gladiator`, `Prototype`, `Doppelganger`):

- his class-mod definitions (`<top>.A_Item_<Class>`), their name prefixes (`<top>.Prefix_<Class>`) and his
  legendaries' own skill (`<top>.Misc.Skill_Legendary<Class>`), `<top>` one of GD_Cork_ClassMods(_SMJ, _TW) or
  GD_Quince_ClassMods;
- their balances (`GD_Cork_ItemGrades.ClassMods.BalDef_ClassMod_<Class>*`) and drop pools
  (`GD_Cork_Itempools.ClassModPools.Pool_ClassMod_<Class>_*`);
- the attributes they raise his skills with (`GD_<Class>_Skills.SkillGradeModifiers`);
- the Holodome pack's (Petunia) class mods of his, beside those, when the player has it;
- TPS's own save lists of those packages (their PackageAssetSublibrary objects): an item is saved as its place in
  them, which these keep as TPS made them whichever hunters a player has (core/classmods.py appends them).

Each object keeps its TPS path and TPS's network identity (the hunters' carried files do so: converter/character.py),
so two games name them to each other. TPS's class-mod framework (GD_Cork_ClassMods.Specialization, .StatPrimary,
.Title, ... and the all-parts balance) is BL2's GD_ClassMods object for object: references to it become references
to BL2's own (Extraction.import_renames), which BL2's own save lists hold. References to TPS's class identifiers are
left None: core/classmods.py points the items at his class.

His class-mod model comes along too (`models`): TPS draws each hunter's with a model of his own (Wilhelm's power core,
Nisha's holster, Athena's shoulder pad, Claptrap's reader, Jack's pocket watch in his pack; the Holodome's are those with its own
materials), which BL2 lacks, so they showed as a Siren's (a play-tester's report, 2026-11-20). His skeletal mesh,
physics asset and material instances keep their TPS paths (Item_Co_ClassMods, Item_Quince_ClassMods,
Item_Petunia_ClassMods); their textures are carried inline (TPS keeps them in its texture caches), from the second
mip down (1024: a class mod is a small item). The instances' master, Common_Materials.Items.Master_ClassMod_02, is BL2's
own class-mod master.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

STARTUP = Path("WillowGame/CookedPCConsole/Startup.upk")
PETUNIA = Path("DLC/Petunia/Compat/Content/Petunia_Startup_SF.upk")
QUINCE = Path("DLC/Quince/Compat/Content/Quince_Startup_SF.upk")

# Each hunter's class as TPS names it in his class mods' groups, and where TPS keeps them
CLASSES = {"wilhelm": "Enforcer", "nisha": "Lawbringer", "athena": "Gladiator", "fragtrap": "Prototype",
           "jack": "Doppelganger"}
SOURCES = {"jack": QUINCE}
RECIPE_CODE = ("upkextract", "findexport", "upk", "staticmesh", "props", "tps2bl2")

# TPS's framework -> BL2's (the longest prefix wins; "" leaves the reference None)
FRAMEWORK = {
    "GD_Cork_ClassMods.Misc": "GD_ClassMods.Misc",
    "GD_Cork_ClassMods.Specialization": "GD_ClassMods.Specialization",
    "GD_Cork_ClassMods.StatPenalty": "GD_ClassMods.StatPenalty",
    "GD_Cork_ClassMods.StatPrimary": "GD_ClassMods.StatPrimary",
    "GD_Cork_ClassMods.StatPrimary02": "GD_ClassMods.StatPrimary02",
    "GD_Cork_ClassMods.Title": "GD_ClassMods.Title",
    "GD_Cork_ClassMods.Prefix_Z_Legendary.Prefix_Eridian_Vanquisher":
        "GD_ClassMods.Prefix_Z_Legendary.Prefix_Z_SlayerOfTerramorphous",
    "GD_Cork_ClassMods_SMJ.Prefix_Z_Legendary.Prefix_Eridian_Vanquisher":
        "GD_ClassMods.Prefix_Z_Legendary.Prefix_Z_SlayerOfTerramorphous",
    "GD_Cork_ClassMods_TW.Prefix_Z_Legendary.Prefix_Eridian_Vanquisher":
        "GD_ClassMods.Prefix_Z_Legendary.Prefix_Z_SlayerOfTerramorphous",
    "GD_Cork_ItemGrades.ClassMods.BalDef_ClassMod_AllParts": "GD_ItemGrades.ClassMods.BalDef_ClassMod_AllParts",
    "GD_PlayerClassId": "",                 # TPS's class identifiers: his own, at run time
    "GD_CrocusPackageDef": "", "GD_PetuniaPackageDef": "", "GD_QuincePackageDef": "",   # DLC item sets (S3)
}

# TPS's class-mod models: the packages, and the words that name a hunter's in them (his model, its physics, his
# materials and textures; the Holodome's materials name his class too)
MODEL_TOPS = ("Item_Co_ClassMods", "Item_Quince_ClassMods", "Item_Petunia_ClassMods")
MODEL_WORDS = {"Enforcer": ("enforcer", "wilhelm"), "Lawbringer": ("lawbringer", "lawmaker"),
               "Gladiator": ("gladiator",), "Prototype": ("prototype", "fragtrap"),
               "Doppelganger": ("doppel", "hjbd", "pocketwatch")}
MODEL_SKIP_MIPS = 1                 # the largest mip (2048) left out


# The packages whose save lists come along (an item's definition, parts and balance are saved by their place in them);
# not his skills' or the pools' packages: nothing of theirs is saved in an item.
SAVED_TOPS = ("GD_Cork_ClassMods", "GD_Cork_ClassMods_SMJ", "GD_Cork_ClassMods_TW", "GD_Cork_ItemGrades",
              "GD_Petunia_ClassMods", "GD_Petunia_ItemGrades", "GD_Quince_ClassMods", "GD_Quince_ItemGrades")


def file_of(key: str) -> str:
    return f"BL2TPS_{key.capitalize()}_ClassMods_SF.upk"


def _children(paths: set[str], outer: str) -> list[str]:
    """The objects directly inside `outer`."""
    return sorted(p for p in paths if p.startswith(outer + ".") and "." not in p[len(outer) + 1:])


def groups(paths: set[str], cls: str, petunia: bool = False) -> list[str]:
    """Every group of his class mods in one source package (its object paths), each carried whole."""
    lower = cls.lower()
    out: list[str] = []
    tops = ("GD_Petunia_ClassMods",) if petunia else (
        "GD_Cork_ClassMods", "GD_Cork_ClassMods_SMJ", "GD_Cork_ClassMods_TW", "GD_Quince_ClassMods")
    for top in tops:
        for leaf in (f"A_Item_{cls}", f"Prefix_{cls}"):
            if f"{top}.{leaf}" in paths:
                out.append(f"{top}.{leaf}")
        out += [p for p in _children(paths, f"{top}.Misc") if lower in p.lower()]
    # his legendaries' own skills (Jack's pack: GD_Quince_ClassMods.Skills.Skill_AllHyperionAllTheTime) and the
    # Holodome's Chronicler of Elpis prefix, which every class's Chronicler names
    for group in (("GD_Petunia_ClassMods.Prefix_Z_ChroniclerOfElpis",) if petunia else ("GD_Quince_ClassMods.Skills",)):
        if group in paths and any(g.startswith(group.split(".")[0] + ".") for g in out):
            out.append(group)
    for outer in (("GD_Petunia_ItemGrades.ClassMods",) if petunia else
                  ("GD_Cork_ItemGrades.ClassMods", "GD_Quince_ItemGrades.ClassMods")):
        out += [p for p in _children(paths, outer) if f"classmod_{lower}" in p.lower()]
    for outer in (("GD_Pet_ItemPools.ClassModPools",) if petunia else
                  ("GD_Cork_Itempools.ClassModPools", "GD_Quince_Itempools.ClassModPools")):
        out += [p for p in _children(paths, outer) if f"classmod_{lower}_" in p.lower()]
    if not petunia and f"GD_{cls}_Skills.SkillGradeModifiers" in paths:
        out.append(f"GD_{cls}_Skills.SkillGradeModifiers")
    carried_tops = {g.split(".")[0] for g in out} & set(SAVED_TOPS)
    out += [p for p in paths if p.split(".")[0] in carried_tops and p.count(".") == 1
            and ".PackageAssetSublibrary" in p]
    return sorted(dict.fromkeys(out))


def models(ex: Any, pkg: Any, cls: str, tfc_dirs: list[Path]) -> list[str]:
    """His class-mod model's objects in `pkg` (see the module's notes) added to `ex`: each mesh, physics asset and
    material instance whole, each texture with its pixels inline. Returns what was added."""
    import texdump  # noqa: PLC0415 - engine dir, on sys.path
    from upkextract import _load  # noqa: PLC0415

    words = MODEL_WORDS.get(cls, ())
    added: list[str] = []
    for e in pkg.exports:
        path = pkg.path_of(e.index)
        parts = path.split(".")
        if len(parts) != 3 or parts[0] not in MODEL_TOPS or not any(w in parts[2].lower() for w in words):
            continue
        kind = pkg.class_of(e)
        if kind == "Engine.Texture2D":
            _load(pkg, e)
            _values, levels = texdump.mips(pkg, e, tfc_dirs, skip=MODEL_SKIP_MIPS)
            levels = [lv for lv in levels if lv[2] is not None]
            if not levels:
                raise ValueError(f"{path}: no mip can be read")
            ex.add_texture(pkg, path, path, levels)
        elif kind in ("Engine.SkeletalMesh", "Engine.PhysicsAsset", "Engine.MaterialInstanceConstant"):
            ex.add(pkg, path, path)
        else:
            continue
        added.append(path)
    return added


def extract(sources: list[tuple[Any, bool]], cls: str, tmp: Path, name: str,
            identity: Callable[[str], bool], tps2bl2: Any, tfc_dirs: list[Path] | None = None) -> tuple[int, list[str]]:
    """His class mods from `sources` ((package, is the Holodome's)) into one package. Returns (exports, groups)."""
    from upkextract import Extraction  # noqa: PLC0415 - engine dir, on sys.path

    ex = Extraction(name, any_root=True, keep_all=True, net_identity=identity, import_renames=dict(FRAMEWORK))
    carried: list[str] = []
    for pkg, petunia in sources:
        paths = {pkg.path_of(e.index) for e in pkg.exports}
        for group in groups(paths, cls, petunia):
            ex.add(pkg, group, group)
            carried.append(group)
    if not carried:
        return 0, []
    for pkg, _petunia in sources:
        carried += models(ex, pkg, cls, tfc_dirs)
    header = SimpleNamespace(file_version=832, licensee_version=46, package_flags=0x80880009,
                             engine_version=tps2bl2.BL2_ENGINE_VERSION,
                             cooker_version=tps2bl2.BL2_COOKER_VERSION, package_source=0)
    report = ex.write(tmp, header)
    return sum(n for k, n in report.items() if k.startswith("extracted")), carried


def recipe_of(key: str) -> str:
    return f"{key}_classmods"


def targets(key: str) -> Callable[[Path, Path], list[Any]]:
    """His class-mod package (file_of(key)), from his class's groups in his source and the Holodome's startup package
    (when the player has it). None for a hunter with no entry in CLASSES."""
    from . import character  # noqa: PLC0415
    from .build import COOKED, Target, engine  # noqa: PLC0415

    cls, source, recipe = CLASSES.get(key, ""), SOURCES.get(key, STARTUP), recipe_of(key)

    def make_targets(bl2: Path, tps: Path) -> list[Any]:
        if not cls:
            return []
        srcs = [p for p in (tps / source, tps / PETUNIA) if p.is_file()]
        if not (tps / source).is_file():
            return []

        def make(tmp: Path) -> str:
            from findexport import PartialPackage, load_any  # noqa: PLC0415 - engine dir, on sys.path

            (tps2bl2,) = engine("tps2bl2")
            pkgs = [(PartialPackage.open(p) if p.name == "Startup.upk" else load_any(p), p.name.startswith("Petunia"))
                    for p in srcs]
            exports, carried = extract(pkgs, cls, tmp, f"BL2TPS_{key.capitalize()}_ClassMods",
                                       character.tps_identity(bl2), tps2bl2,
                                       tfc_dirs=sorted({p.parent for p in srcs} | {tps / STARTUP.parent}))
            if not carried:
                raise RuntimeError(f"no class mods of {cls} in {', '.join(p.name for p in srcs)}")
            return f"{len(carried)} groups, {exports} exports"

        stamp = hashlib.sha1(repr((sorted(FRAMEWORK.items()), MODEL_TOPS, sorted(MODEL_WORDS.items()),
                                   MODEL_SKIP_MIPS)).encode()).hexdigest()[:12]  # noqa: S324
        return [Target(f"{COOKED.as_posix()}/{file_of(key)}", recipe, srcs, make, code_extra=f"{cls}|{stamp}")]
    return make_targets
