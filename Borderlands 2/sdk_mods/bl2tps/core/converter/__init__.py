"""BL2TPS core converter — build TPS content on the player's own machine.

A game-agnostic UE3 build pipeline, lifted from Aurelia's proven converter and generalised so many content
modules share it (DESIGN.md / docs/converter.md). Three layers:

- `engine/` — the pure-Python UE3 engine + codecs, lifted verbatim from Aurelia's `tools/` (upk/findexport/
  upkextract readers-writers, tps2bl2 in-place converter, icefx cryo converter, texdump/staticmesh/props/wwise/
  audiobuild/cryotexts/dlcfolder/guidcache/blankpackage). Loaded via `build.engine(...)`.
- `detect.py` — find the player's TPS install (Steam/Epic/GoG/Proton/Deck); the core proves *base* TPS, modules
  check their own DLC pack (`detect.has_pack`).
- `build.py` — the build machinery (Target, stamps, manifest, atomic writes, pending-swap, uninstall) plus a
  **registry**: modules register target providers through core, and `plan()` assembles the enabled ones. Only
  what the player ticks in the installer gets built.

Nothing of TPS or BL2 ships with the mod. Everything here reads the player's TPS and writes into their BL2.
"""

from __future__ import annotations

from .build import (
    COOKED,
    LOCALIZATION,
    MANIFEST,
    ConverterMissing,
    Report,
    Target,
    adopt_paths,
    apply_adopt,
    apply_pending,
    build,
    check,
    check_sources,
    copy_target,
    engine,
    engine_dir,
    finish_uninstall,
    load_manifest,
    owned,
    plan,
    register_known_sources,
    register_recipe_code,
    register_targets,
    reset_registry,
    state,
    status,
    uninstall,
    write,
)
from .detect import TPS_APP_ID, find_tps, has_pack, is_tps

__all__ = [
    "COOKED",
    "LOCALIZATION",
    "MANIFEST",
    "ConverterMissing",
    "Report",
    "TPS_APP_ID",
    "Target",
    "adopt_paths",
    "apply_adopt",
    "apply_pending",
    "build",
    "check",
    "check_sources",
    "copy_target",
    "engine",
    "engine_dir",
    "find_tps",
    "finish_uninstall",
    "has_pack",
    "is_tps",
    "load_manifest",
    "owned",
    "plan",
    "register_known_sources",
    "register_recipe_code",
    "register_targets",
    "reset_registry",
    "state",
    "status",
    "uninstall",
    "write",
]
