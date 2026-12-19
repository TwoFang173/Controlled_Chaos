"""Save-editor export - a DEFERRED stub for BL2TPS.

Aurelia exports its modded-item data here for the Gibbed save-editor fork (what sublibraries it appended, the
dumps of their definitions/balances/parts). For BL2TPS this is a polish feature, not playability, and the real
export is entangled with the old per-save layout keeper - so it is stubbed for now: features still register a
dump contributor into `CONTRIBUTORS` exactly as before, but no export runs yet. Full editor support lands later,
adapted to BL2TPS's deterministic layout (docs/save-library.md).

Keeping the surface identical (`CONTRIBUTORS`, `Dumps`) means the folded cryo/baroness code needs no change for
it; when the export is built, the contributors are already in place.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# feature name -> a callable(dumps: Dumps) that adds that feature's editor data. Populated at import by each
# feature (e.g. `saveedit.CONTRIBUTORS["cryo guns"] = _dump`); consumed only when the export is built (later).
CONTRIBUTORS: dict[str, Callable[["Dumps"], None]] = {}


class Dumps:
    """A no-op collector (the real editor export is deferred). Every method accepts anything and does nothing,
    so a contributor can be written in full now and simply produces nothing until the export is wired."""

    def _noop(self, *args: Any, **kwargs: Any) -> None:
        return None

    def __getattr__(self, _name: str) -> Callable[..., None]:
        return self._noop
