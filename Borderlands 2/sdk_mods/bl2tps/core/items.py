"""BL2TPS core: the one consolidating save-layout owner.

BL2 saves an item as (SKU, sublibrary index, asset index) into its asset libraries; an object in no library
can't be saved (see ../../../docs/save-library.md). The two 6-bit libraries (WeaponParts, ItemParts) cap the
number of *sublibraries* at 64 each - but each sublibrary holds many assets (BL2 fits ALL its own weapons into
14 WeaponParts sublibraries). So BL2TPS owns the whole layout and **consolidates**: every module's saveable
content for a given library goes into ONE shared package, which gets ONE sublibrary. A few sublibraries per
library, no matter how many modules are enabled - far under 64, no per-mod sublibraries, no cross-mod
coordination. The native save does the work (BL2's own serializer), so there is zero per-item Python cost at
save/load.

This module is the MECHANISM only: shared packages + sublibrary registration + an append API for modules. Index
STABILITY across sessions and across the installer's feature toggles (a save written with features {A,B} loaded
with {A,C} must still resolve A's items) is the layout keeper's job - `core/layout.py` (next), adapted from
Aurelia's per-save keeper but simpler because we own the entire layout.

STATUS: first draft, NOT yet verified in-engine. Adapted from Aurelia's `core/items.py`.
"""

from __future__ import annotations

import unrealsdk
from unrealsdk.unreal import UObject

_RF_ROOTSET = 0x4000

# Library index within a SKU's library set (0 is weapon TYPES; mod content rarely goes there). Matches the order
# AssetLibraryManager uses: weapon types, weapon parts, item types, item parts, manufacturers, balances.
LIB_WEAPON_TYPES = 0
LIB_WEAPON_PARTS = 1
LIB_ITEM_TYPES = 2
LIB_ITEM_PARTS = 3
LIB_MANUFACTURER = 4
LIB_BALANCE = 5

# ONE shared runtime package per library we store content in -> ONE sublibrary per library (the consolidation).
# Every module builds its saveable assets DIRECTLY into these packages: the asset encoder finds a sublibrary by
# its package's name, so an asset must sit in the package whose sublibrary names it.
SHARED_PACKAGES = {
    LIB_WEAPON_TYPES: "GD_BL2TPS_WeaponTypes",
    LIB_WEAPON_PARTS: "GD_BL2TPS_WeaponParts",
    LIB_ITEM_TYPES: "GD_BL2TPS_ItemTypes",
    LIB_ITEM_PARTS: "GD_BL2TPS_ItemParts",
    LIB_MANUFACTURER: "GD_BL2TPS_Manufacturer",
    LIB_BALANCE: "GD_BL2TPS_Balance",
}


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] items: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> UObject:
    obj.ObjectFlags = int(obj.ObjectFlags) | _RF_ROOTSET
    return obj


def _manager() -> UObject | None:
    """BL2's asset library manager (held by WillowGlobals; a whole-object search is the slow fallback)."""
    try:
        held = unrealsdk.find_class("WillowGlobals").ClassDefaultObject.GetWillowGlobals().AssLibMan
    except Exception:  # noqa: BLE001 - no globals yet
        held = None
    if held is not None:
        return held
    return next((o for o in unrealsdk.find_all("AssetLibraryManager") if not o.Name.startswith("Default__")), None)


def package(name: str) -> UObject:
    """A rooted runtime package. Saveable assets must sit directly in it (the encoder finds subs by package name)."""
    return _root(_find("Package", name) or unrealsdk.construct_object("Package", None, name))


def shared_package(library_index: int) -> UObject:
    """The one shared package for a library - where every module's content for that library lives."""
    return package(SHARED_PACKAGES[library_index])


def _base_libraries() -> list[UObject] | None:
    """SKU 0's six libraries, or None if the manager isn't up yet."""
    manager = _manager()
    base = next((s for s in manager.RuntimeAssetLibraries if s.Id == 0), None) if manager is not None else None
    return list(base.Libraries) if base is not None else None


def _asset_path(asset: UObject) -> object:
    """A NameBasedObjectPath for an asset sitting directly in its package (referenced by its leaf name)."""
    return unrealsdk.make_struct("NameBasedObjectPath", PathComponentNames=["None"] * 5 + [asset.Name],
                                 IsSubobjectMask=0)


def register(library_index: int, assets: list[UObject]) -> UObject | None:
    """Put `assets` (objects that live in this library's shared package) into that library's single shared
    sublibrary, and make sure the sublibrary is appended to BL2's base library (SKU 0). New assets are appended,
    existing ones keep their position (so asset indices are stable within a session). Returns the sublibrary, or
    None if the asset manager isn't up yet.

    Cross-session / feature-toggle stability is NOT handled here - that is `core/layout.py` (next): it records
    each save's content layout and restores it, with placeholders for content a save had but the current feature
    set does not (so a save made with more features on still resolves the ones that are shared)."""
    libs = _base_libraries()
    if libs is None:
        return None
    pkg = shared_package(library_index)
    sub_name = f"Sublib_{pkg.Name}"
    sub = _find("PackageAssetSublibrary", f"{pkg.Name}.{sub_name}")
    if sub is None:
        sub = _root(unrealsdk.construct_object("PackageAssetSublibrary", pkg, sub_name))
        sub.CachedPackageName = pkg.Name
    have = {str(p.PathComponentNames[-1]) for p in sub.AssetPaths if len(p.PathComponentNames)}
    fresh = [a for a in assets if a is not None and a.Name not in have]
    if fresh:
        sub.AssetPaths = [*list(sub.AssetPaths), *[_asset_path(a) for a in fresh]]
    library = libs[library_index]
    path = sub._path_name()
    if not any(x is not None and x._path_name() == path for x in library.SublibraryLinks):
        library.SublibraryLinks.append(sub)
        library.Sublibraries.append(path)
        _log(f"shared sublibrary {sub_name} registered (library {library_index}, "
             f"slot {len(library.SublibraryLinks) - 1}); {len(sub.AssetPaths)} assets")
    elif fresh:
        _log(f"{len(fresh)} assets added to {sub_name} (now {len(sub.AssetPaths)})")
    return sub


# ================================================================ Aurelia-model API (per-feature sublibraries)
# The consolidating register() above is the scaling answer (one sublibrary per library, many assets). For v1,
# each folded feature registers its own package as a sublibrary via append_to_base() - the proven Aurelia model.
# BL2TPS owns every module, so there is no cross-mod coordination and registration order is deterministic, which
# keeps sublibrary positions stable session-to-session WITHOUT the per-save layout keeper (that keeper is a later
# robustness add-on for feature-toggling / coexistence). Both models share _manager / _base_libraries / libraries.
CHECK_TAKERS = ("Sanity Saver",)        # mods that read saved items in the game's place (sanity-check owners)


def _sublibrary(pkg: UObject, name: str, assets: list[UObject]) -> UObject:
    """A sublibrary of `assets` living directly in `pkg` (the encoder finds a sublibrary by its package name)."""
    sub = _find("PackageAssetSublibrary", f"{pkg._path_name()}.{name}")
    if sub is None:
        sub = _root(unrealsdk.construct_object("PackageAssetSublibrary", pkg, name))
    sub.CachedPackageName = pkg.Name
    sub.AssetPaths = [_asset_path(a) for a in assets if a is not None]
    return sub


def _append(library: UObject, sub: UObject) -> bool:
    """Append `sub` to a base library once. True if it was added now."""
    path = sub._path_name()
    if any(x is not None and x._path_name() == path for x in library.SublibraryLinks):
        return False
    library.SublibraryLinks.append(sub)
    library.Sublibraries.append(path)
    return True


def append_to_base(library_index: int, pkg: UObject, assets: list[UObject]) -> int | None:
    """Append (once) a sublibrary of `assets` from `pkg` to SKU 0's library `library_index` - the route that
    survives saving. Returns its position there, or None if the asset manager isn't up yet. A feature builds its
    assets into its own `pkg` (several libraries can share one pkg: gear's grenades/shields/balances do), then
    calls this per library it uses."""
    libs = _base_libraries()
    if libs is None:
        return None
    library = libs[library_index]
    sub = _sublibrary(pkg, f"Sublib_{pkg.Name}_{library_index}", assets)
    if _append(library, sub):
        _log(f"{pkg.Name}: appended to library {library_index} at slot {len(library.SublibraryLinks) - 1}")
    path = sub._path_name()
    return next((i for i, x in enumerate(library.SublibraryLinks) if x is not None and x._path_name() == path), None)


def check_taken_over() -> bool:
    """Is a mod on that reads saved items in the game's place (Sanity Saver)? Then the game's sanity check of a
    saved item is that mod's to answer, not ours - a feature must not also answer it (that doubled cryo guns in
    Aurelia, 0.4.6-0.4.12). With such a mod on, nothing is discarded, so there is nothing for us to answer."""
    try:
        from mods_base import get_ordered_mod_list  # noqa: PLC0415 - in-engine only
        return any(mod.is_enabled and mod.name in CHECK_TAKERS for mod in get_ordered_mod_list())
    except Exception:  # noqa: BLE001 - a mod list that can't be read is no reason to lose the answer
        return False
