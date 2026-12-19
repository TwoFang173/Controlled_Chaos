"""A hunter's own action-skill meter on the HUD, from TPS's HUD movie (converter: character.meter_targets).

The build cuts his meter clip out of TPS's HUD movie into a movie of his own (`BL2TPS_<Key>_Meter.gfx`, its root
timeline the bar's 100-odd frames) and carries the HUD pictures it draws into his meter package
(`BL2TPS_<Key>_Meter_SF.upk`). Here the movie is made a SwfMovie of that package, its pictures resolved beside it,
and core/roster.apply_ui puts it on his name id as BL2 has a DLC hunter's (Gaige's, Krieg's; Jack's from TPS): the
HUD loads it at its `dlc` label and fills its root as the bar. Without it his meter is BL2's plain one (Axton's).
"""

from __future__ import annotations

from pathlib import Path

import unrealsdk
from unrealsdk.unreal import UObject

MOVIE = "Meter"
START = "dlc"                               # the HUD movie's label for a meter of a hunter's own
BAR = "activeAbility.placeholderTexture"    # the loaded movie's root is the bar (as Jack's TPS meter)
_RF_ROOTSET = 0x4000
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] meters: {msg}")


def top(key: str) -> str:
    return f"BL2TPS_{key.capitalize()}_Meter"


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def movie(key: str) -> UObject | None:
    """His meter movie, made once (rooted); None if his meter wasn't built or its package isn't in memory."""
    name = top(key)
    found = _find("SwfMovie", f"{name}.{MOVIE}")
    if found is not None:
        return found
    package = _find("Package", name)
    from .converter import COOKED  # noqa: PLC0415

    data_path = Path.cwd().parents[1] / COOKED / f"{name}.gfx"
    if package is None or not data_path.is_file():
        return None
    pictures = [t for t in unrealsdk.find_all("Texture2D", exact=False) if t.Outer == package]
    made = unrealsdk.construct_object("SwfMovie", package, MOVIE)
    made.RawData = list(data_path.read_bytes())
    made.References = pictures
    made.ObjectFlags = int(made.ObjectFlags) | _RF_ROOTSET
    if key not in _said:
        _said.add(key)
        _log(f"{key}: his own meter ({len(pictures)} pictures)")
    return made
