"""BL2TPS content modules - each one toggleable in the installer, each depending only on `core`.

Planned (see ../../../BUILD.md):
- cryo/      - the cryo element (freeze + damage type), from Aurelia's cryo. (Phase 2)
- baroness/  - Aurelia the Baroness, folded in. (Phase 3)
- fragtrap/  - Claptrap the Fragtrap, folded in from bl2-claptrap. (Phase 4)
- later: lasers, athena, wilhelm, nisha, jack, bar.

Each module exposes: KEY, NAME, CONTENT (what the converter must build), build(), register() (through core),
HOOKS, OPTIONS. A module never imports another module - cross-feature checks go through core.
"""
