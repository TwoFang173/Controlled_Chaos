"""BL2TPS core: the content-module interface and registry.

A content module is one togglable thing the installer offers: a vault hunter (baroness, jack, ...), an element
(cryo, lasers), a weapon family, Badass Rank. Every module depends ONLY on core and exposes the same small
surface, so the installer and the converter can treat them uniformly - the installer builds and registers only
the modules the player ticked.

A module is declared as a `Module` and handed to `register_module()` (through core). It carries:

- identity: `key`, `name`, `description`;
- `pack_marker` - a path under the TPS root that proves this content's DLC is installed (None = base-game TPS,
  e.g. cryo); the installer checks it with `converter.has_pack` and tells the player if the pack is missing;
- `targets(bl2, tps) -> [Target]` - what the converter builds for this module (its packages, textures, audio,
  localization). Registered with `converter.register_targets` when the module is enabled;
- `content() -> {library_index: [asset_name, ...]}` - this module's saveable asset names per library, for the
  layout manifest (deterministic indices). Declared once; the dev tooling folds it into `layout_index.json`;
- `register()` - in-engine: put this module's built content into the save libraries (through `core.items` /
  `core.layout`) and wire its gameplay. Runs at load, once the build's files are present;
- `hooks`, `options` - SDK hooks and menu options, aggregated by the installer into the one mod;
- `depends` - other module keys this one needs (e.g. baroness depends on cryo); the installer enforces it.

Nothing here imports the SDK, so the registry is offline-inspectable (the installer and dev tooling list
modules, their content, and their dependencies without a game).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .converter import Target


@dataclass
class Module:
    key: str                                     # stable id, lowercase (the installer/toggle/key everywhere)
    name: str                                    # shown in the installer ("Aurelia (the Baroness)")
    description: str = ""
    pack_marker: str | None = None               # TPS path proving this content's DLC is present (None = base TPS)
    targets: Callable[[Path, Path], list["Target"]] | None = None     # converter build targets
    content: Callable[[], dict[int, list[str]]] | None = None         # {library: [asset names]} for the manifest
    register: Callable[[], None] | None = None   # in-engine: content into items/layout + gameplay wiring
    hooks: tuple[Any, ...] = ()
    options: tuple[Any, ...] = ()
    steps: tuple[Any, ...] = ()                   # core.setup.Step sequence run at map load (objects/looks/items)
    depends: tuple[str, ...] = ()                 # other module keys required
    kind: str = "vault_hunter"                   # vault_hunter | element | weapons | system (for grouping in UI)
    default_on: bool = False                      # ticked on a fresh install (the headline v1 content)
    joined: Callable[[], bool] | None = None      # in this game (its files were BL2TPS's at start and it registered);
                                                  # None: in the game whenever the mod is on (health check)

    def __post_init__(self) -> None:
        if not self.key or not self.key.islower():
            raise ValueError(f"module key must be a lowercase id: {self.key!r}")


_registry: dict[str, Module] = {}


def register_module(module: Module) -> Module:
    """Add a module to the registry (through core). Last registration of a key wins (re-import safe)."""
    _registry[module.key] = module
    return module


def modules() -> list[Module]:
    """Every registered module, in registration order."""
    return list(_registry.values())


def get(key: str) -> Module | None:
    return _registry.get(key)


def reset() -> None:
    """Drop all registrations (tests)."""
    _registry.clear()


def resolve_enabled(enabled: set[str]) -> set[str]:
    """`enabled` plus every module its members depend on (dependencies are pulled in automatically). Unknown keys
    are ignored. Cyclic `depends` is broken safely (each key visited once)."""
    out: set[str] = set()
    stack = [k for k in enabled if k in _registry]
    while stack:
        key = stack.pop()
        if key in out:
            continue
        out.add(key)
        module = _registry.get(key)
        if module is not None:
            stack += [d for d in module.depends if d in _registry and d not in out]
    return out


def missing_dependencies(enabled: set[str]) -> dict[str, list[str]]:
    """For each enabled module, the dependency keys that aren't registered at all (a packaging error, surfaced
    rather than silently dropped)."""
    out: dict[str, list[str]] = {}
    for key in enabled:
        module = _registry.get(key)
        if module is None:
            continue
        gaps = [d for d in module.depends if d not in _registry]
        if gaps:
            out[key] = gaps
    return out
