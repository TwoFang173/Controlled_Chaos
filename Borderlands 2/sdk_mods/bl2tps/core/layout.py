"""BL2TPS core: the layout keeper - stable, deterministic save-library indices.

BL2 saves an item as `(SKU, sublibrary index, asset index)` into its asset libraries (docs/save-library.md).
`core/items.py` consolidates every module's content for a library into ONE shared package -> ONE sublibrary,
so the *sublibrary* index is stable (one per library, in a known position). What remains is the **asset index
within that shared sublibrary**: if the set of enabled modules differs between the session that WROTE a save and
the one that READS it - or between two co-op players - a saved item's asset index must still resolve to the SAME
asset, or items read back as other items or vanish.

**The scheme: a shipped, versioned, append-only index manifest.** `layout_index.json` beside this module lists,
per library, the canonical order of asset names; a name's POSITION is its permanent asset index. It is:

- **shipped identically to every player** - so two installs (and two co-op players) compute the same index for
  the same asset: co-op- and trade-safe by construction;
- **append-only** - a name, once placed, never moves; new content in a later release is appended and gets new
  indices at the end, so old saves stay valid (this is how BL2's own cooked content has fixed indices);
- **complete, independent of what's enabled** - it lists every module's content even for modules a player did
  not install, so a disabled/absent asset still *reserves its slot*. `plan()` fills reserved slots with
  placeholders, so toggling a feature never shifts another feature's indices.

This is why owning the whole layout is simpler than Aurelia's keeper: there, other mods appended sublibraries in
varying order, so it recorded each save's order (by file hash) and reordered live on load. Here the order is
fixed and shared, so there are **no per-save records, no load-time reordering, no save hooks** - just a lookup.

The index packing lives in THIS one place (DESIGN.md): a future wider or native save format is swapped in here,
behind `LAYOUT_VERSION`, without touching the converter or the modules.

Pure-logic parts (manifest, `canonical_index`, `plan`) are offline-runnable and unit-tested; `asset_paths()`
builds the live sublibrary array in-engine.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Bump when the index/packing scheme changes incompatibly (e.g. a wider index, a native save format). The manifest
# carries its own copy; a mismatch means a migration. This is the single version the whole save layout turns on.
LAYOUT_VERSION = 1

# The canonical order modules contribute in, when the dev tooling first assigns indices. Only the INITIAL
# assignment order matters (after that the manifest is append-only and fixed); it is recorded here so a rebuild
# of the manifest from scratch is reproducible. Modules not yet built are simply absent.
MODULE_ORDER = ("cryo", "baroness", "fragtrap", "athena", "wilhelm", "nisha", "jack")

_MANIFEST_PATH = Path(__file__).resolve().parent / "layout_index.json"
_cache: dict[str, Any] | None = None


# ---------------------------------------------------------------- the shipped manifest
def _default() -> dict[str, Any]:
    return {"version": LAYOUT_VERSION, "libraries": {}}


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("libraries"), dict):
            return data
    except (OSError, ValueError):
        pass
    return _default()


def _manifest() -> dict[str, Any]:
    global _cache  # noqa: PLW0603
    if _cache is None:
        _cache = _load()
    return _cache


def set_manifest_path(path: Path) -> None:
    """Point the keeper at a different manifest file and drop the cache (dev tooling / tests)."""
    global _MANIFEST_PATH, _cache  # noqa: PLW0603
    _MANIFEST_PATH = path
    _cache = None


def reload() -> None:
    """Drop the cache so the next read re-reads the manifest from disk."""
    global _cache  # noqa: PLW0603
    _cache = None


# ---------------------------------------------------------------- canonical indices (pure logic)
def names(library_index: int) -> list[str]:
    """The canonical asset-name order for a library (position == permanent asset index)."""
    return list(_manifest()["libraries"].get(str(library_index), []))


def canonical_index(library_index: int, name: str) -> int | None:
    """The permanent asset index of `name` in `library_index`, or None if it isn't in the manifest."""
    try:
        return _manifest()["libraries"][str(library_index)].index(name)
    except (KeyError, ValueError):
        return None


def register_content(library_index: int, asset_names: list[str]) -> list[int]:
    """DEV-TIME ONLY: assign canonical indices to new asset names and persist the shipped manifest. Append-only -
    names already present keep their index; new ones are appended in the given order. Returns each name's index.

    This is how content enters the manifest during development: a module declares its saveable asset names, and a
    build step calls this so every player then ships the same complete manifest. At runtime a module only READS
    (`canonical_index` / `plan`); it must never grow the manifest on a player's machine (indices would diverge)."""
    m = _manifest()
    lst = m["libraries"].setdefault(str(library_index), [])
    for name in asset_names:
        if name not in lst:
            lst.append(name)
    _persist(m)
    return [lst.index(n) for n in asset_names]


def _persist(m: dict[str, Any]) -> None:
    m["version"] = LAYOUT_VERSION
    _MANIFEST_PATH.write_text(json.dumps(m, indent=1, sort_keys=True), encoding="utf-8")


def plan(library_index: int, present_names: list[str] | set[str]) -> list[str | None]:
    """The full ordered slot list for a library's shared sublibrary: for each canonical index, the asset name if
    it is present (built and enabled), else None - a reserved placeholder slot. Deterministic from the shipped
    manifest and independent of the order content was enabled in, so toggling a feature never shifts another
    feature's indices and two installs with the same content agree slot-for-slot."""
    present = set(present_names)
    return [name if name in present else None for name in names(library_index)]


# ---------------------------------------------------------------- the live sublibrary (in-engine)
PLACEHOLDER_LEAF = "BL2TPS_Reserved"      # a reserved slot's asset-path leaf; see asset_paths()


def asset_paths(library_index: int, present_by_name: dict[str, Any]) -> list[Any]:
    """In-engine: the ordered `AssetPaths` for a library's shared sublibrary, honouring canonical indices.

    For each canonical slot: the present object's path, or a placeholder path for a reserved (absent) slot so
    indices never shift. `present_by_name` maps asset name -> the live UObject that was built for it.

    NOTE (validate in-engine when cryo has real content): the exact placeholder form a reserved slot needs is
    not yet confirmed against BL2's encoder. Aurelia found that at the *sublibrary* level a single shared stand-in
    object broke encode/decode and each placeholder needed its own object + package name; whether an *asset-path*
    slot tolerates a non-resolving leaf, or likewise needs a distinct inert object, is an in-engine question for
    the first module with saveable content. Until then this builds present slots correctly and marks reserved
    slots with a distinct per-slot leaf."""
    from . import items  # lazy: needs unrealsdk, keeps this module importable offline for the pure logic above

    paths: list[Any] = []
    for slot, name in enumerate(names(library_index)):
        obj = present_by_name.get(name)
        if obj is not None:
            paths.append(items._asset_path(obj))
        else:
            paths.append(_placeholder_path(library_index, slot))
    return paths


def _placeholder_path(library_index: int, slot: int) -> Any:
    """A reserved-slot asset path with a distinct per-slot leaf (so no two reserved slots share one path)."""
    import unrealsdk  # lazy
    leaf = f"{PLACEHOLDER_LEAF}_{library_index}_{slot}"
    return unrealsdk.make_struct("NameBasedObjectPath", PathComponentNames=["None"] * 5 + [leaf], IsSubobjectMask=0)
