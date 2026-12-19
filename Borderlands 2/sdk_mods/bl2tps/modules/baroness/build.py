"""Build Aurelia's game files from the player's own TPS - the `_her_targets` port.

Her packages (converted) and texture caches (copied) now - the content that makes her a playable character. Her
audio bundle, DLC folder and localization are DEFERRED (she plays without her voice until those land); they are a
larger DLC-folder adaptation that would otherwise clash with the standalone Aurelia in the shared dev game.

The converter renames her TPS graph internally (GD_Crocus_* -> GD_Baroness_*); the output package files keep
their TPS names (as the standalone mod does). In the shared dev game, disable standalone Aurelia before building
her here so the two don't write the same files.
"""

from __future__ import annotations

from pathlib import Path

from ...core import converter
from ...core.converter import character

CROCUS = Path("DLC/Crocus/Compat")                    # her pack inside TPS
PACK_MARKER = (CROCUS / "Content/Crocus_Baroness_Streaming_SF.upk").as_posix()   # proves the Baroness pack
STREAMING_PROFILE = "skills"
# Converter options per recipe (folded into each target's code stamp). Her streaming/character packages keep
# their body's default head and skin slots.
RECIPE_OPTIONS = {"skills": {"keep_default_customizations": True},
                  "character": {"keep_default_customizations": True}}
# Her Claptastic Voyage heads and skins: built by the Aurelia mod's own recipe (engine/herlooks.py, the same file as
# Aurelia's tools/herlooks.py, and the same tps2bl2), so their 24 files are byte for byte the standalone mod's: a
# player with both mods has one copy of each, and each mod's build takes the other's as its own (2026-11-05). Her
# Baroness Pack looks come with her pack above.
LOOKS_RECIPE = "baroness_looks"
converter.register_recipe_code(LOOKS_RECIPE, ("tps2bl2", "upk", "staticmesh", "findexport", "props", "texdump",
                                              "texcache", "upkextract", "guidcache", "herlooks"))


def targets(bl2: Path, tps: Path) -> list[converter.Target]:
    """Her packages (converted from TPS), texture caches (copied) and texts in the other languages."""
    (tps2bl2,) = converter.engine("tps2bl2")
    content = tps / CROCUS / "Content"
    out: list[converter.Target] = []

    def package(name: str, profile: str) -> converter.Target:
        src = content / name

        def make(tmp: Path) -> str:
            stats = tps2bl2.convert(src, tmp, profile, **RECIPE_OPTIONS.get(profile, {}))
            return f"{stats['kept']} of {stats['exports']} exports kept"

        return converter.Target(f"{converter.COOKED.as_posix()}/{name}", profile, [src], make,
                                code_extra=repr(sorted(RECIPE_OPTIONS.get(profile, {}).items())))

    out.append(package("Crocus_Baroness_Streaming_SF.upk", STREAMING_PROFILE))
    out.append(package("Crocus_Startup_SF.upk", "startup"))
    out += [package(p.name, "custom") for p in sorted(content.glob("CD_Baroness_*_SF.upk"))]
    # her texture caches, whole (a texture naming any other cache is stored in its package by the converter)
    for name in tps2bl2.CARRIED_CACHES:
        src = tps / CROCUS / "Textures" / f"{name}.tfc"
        out.append(converter.copy_target(f"{converter.COOKED.as_posix()}/{name}.tfc", src))
    # her texts in the game's other languages: the Baroness Pack's own files (the Aurelia mod's 0.6.0)
    out += character.text_targets(CROCUS / "Localization", HER_TEXTS)(bl2, tps)
    out += _look_targets(bl2, tps)
    return out


def _look_targets(bl2: Path, tps: Path) -> list[converter.Target]:
    """Her Claptastic Voyage looks, as the Aurelia mod's builder makes them (its _look_targets): the 22 look packages
    (the `custom` recipe, their textures in her own cache), the cache, and their definitions, items and pools."""
    tps2bl2, herlooks = converter.engine("tps2bl2", "herlooks")
    srcs = herlooks.sources(tps)
    if not srcs:
        return []

    def package(src: Path) -> converter.Target:
        def make(tmp: Path) -> str:
            stats = tps2bl2.convert(src, tmp, "custom", plan=herlooks.plan(srcs))
            return f"{stats['kept']} of {stats['exports']} exports kept"
        return converter.Target(f"{converter.COOKED.as_posix()}/{src.name}", LOOKS_RECIPE, [src], make)

    def cache(tmp: Path) -> str:
        return f"{herlooks.write_cache(srcs, tmp)} bytes"

    def definitions(tmp: Path) -> str:
        return f"{herlooks.extract_definitions(tps, bl2, tmp)} exports"

    return [*(package(src) for src in srcs),
            converter.Target(f"{converter.COOKED.as_posix()}/{herlooks.CACHE}.tfc", LOOKS_RECIPE, srcs, cache),
            converter.Target(f"{converter.COOKED.as_posix()}/{herlooks.DEFINITIONS}", LOOKS_RECIPE,
                             [tps / herlooks.STARTUP], definitions)]


HER_TEXTS = ("Crocus_Baroness_ActionSkill", "Crocus_Baroness_ColdMoney", "Crocus_Baroness_Huntress",
             "Crocus_Baroness_Servant", "Crocus_ClassMods", "GD_AllCustoms_crocus", "GD_Baroness_Items_crocus",
             "GD_Crocus_AttributePres", "GD_Crocus_Dialog_Player", "GD_DefaultCustoms_Crocus", "GD_CrocusPackageDef")
