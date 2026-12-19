"""Messages between the players' games (the SDK's `networking` library), gathered for the mod to switch on.

A module makes its messages with the library's decorators (`networking.host.json_message(...)` and the like) and adds
them here; the mod switches them all on and off with itself (`listen`, called once at load). The library missing
(an older SDK) leaves `networking` None: every game then plays its own part alone, as before.
"""

from __future__ import annotations

from typing import Any

try:
    import networking       # the SDK's own library
except ImportError:  # pragma: no cover - an SDK without it
    networking = None

FUNCTIONS: list[Any] = []
_listening = [False]


def add(*functions: Any) -> None:
    """A module's messages, to be heard while the mod is on (before `listen` runs: at import)."""
    FUNCTIONS.extend(f for f in functions if f is not None and f not in FUNCTIONS)


def listen(mod: Any) -> None:
    """Once, after the mod is built: its messages are heard for as long as it is switched on."""
    if networking is None or not FUNCTIONS or _listening[0]:
        return
    networking.add_network_functions(mod, list(FUNCTIONS))
    _listening[0] = True
