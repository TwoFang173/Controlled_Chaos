"""BL2TPS core - shared infrastructure every module builds on.

Planned contents (Phase 1, see ../../../BUILD.md), reused/adapted from Aurelia:
- items.py     - the ONE consolidating save-layout owner (register content into a handful of sublibraries,
                 SKU 0, versioned records; no per-mod sublibs, no 64-cap pressure for TPS scale).
- converter/   - build content on the player's PC from their TPS install (the copyright-safe builder).
- installer.py - the in-game installer: feature toggles + an Install/Update action that builds only what's
                 ticked, then registers it.
- particles.py, texts.py, fx.py, net.py - shared FX, localization, co-op helpers.

Modules talk to the game ONLY through here (e.g. "is cryo installed?", "register these items"), never to each
other directly.
"""
