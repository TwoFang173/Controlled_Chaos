"""The TPS hunters' skill icons, in BL2's skill tree and on its HUD (the Baroness's skill icons, generalised).

TPS draws all of a character's skill icons from one shared movie and picks each picture by name
(`SkillDefinition.SkillIconTextureName`, a field BL2 lacks, so it is dropped when his package loads): every icon cell of
his tree was blank, and the HUD's tracked-skill slots showed magenta squares. BL2 gives each skill a movie of its own
that shows one picture. So for each of his skills a movie in BL2's skill-icon layout is built at runtime: a minimal
Scaleform SWF whose one image is the skill's TPS picture. GFx resolves the image by file name next to the movie, so
each movie is made in the icon package, beside the texture it shows. Which picture each skill shows: his build's
table (converter/natives_data.skill_icons, read by core/natives.py).
"""

from __future__ import annotations

import struct
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from . import natives, swf

MOVIE_SUFFIX = "_Movie"      # the picture's own name is taken by its texture
ICON_SIZE = 64               # pixels, BL2's and TPS's skill icon size
_RF_ROOTSET = 0x4000
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] skill icons: {msg}")


# --- A one-picture Scaleform movie, in the layout of BL2's own skill icons (e.g. Maya's
# SharedSkillIcons_Siren.SkillIcon-Accelerate): stage 550x400, the picture drawn as a bitmap-filled
# square centred on the origin, which the skill menu places at the cell's centre.

def _square_shape(shape_id: int, bitmap_id: int, size: int) -> bytes:
    half = size * 10                                   # 20 twips per pixel
    fills = (bytes([2])
             + b"\x41" + struct.pack("<H", 0xFFFF) + swf.scale_matrix(20.0, 0, 0)       # as gfxexport writes it
             + b"\x41" + struct.pack("<H", bitmap_id) + swf.scale_matrix(20.0, -half, -half))
    edges = swf.Bits().put(2, 4).put(0, 4)                # fill style bits, line style bits
    move = swf.signed_bits(-half, -half)
    edges.put(0, 1).put(0b00101, 5).put(move, 5).signed(move, -half, -half).put(2, 2)   # move, fill 2
    for vertical, delta in ((0, 2 * half), (1, 2 * half), (0, -2 * half), (1, -2 * half)):
        width = swf.signed_bits(delta)
        edges.put(0b11, 2).put(width - 2, 4).put(0, 1).put(vertical, 1).signed(width, delta)
    edges.put(0, 6)                                    # end of shape
    return (struct.pack("<H", shape_id) + swf.rect(-half, half, -half, half) + fills + b"\x00"
            + edges.done())


def icon_swf(picture: str, size: int = ICON_SIZE) -> bytes:
    """An uncompressed GFx movie showing the texture `picture` (resolved next to the movie)."""
    tags = b"".join((
        swf.tag(1000, struct.pack("<HIH", 0x036E, 0, 13) + swf.pstr("") + swf.pstr(picture)),        # exporter info
        swf.tag(69, struct.pack("<I", 0)),                                                     # file attributes
        swf.tag(9, b"\xff\xff\xff"),                                                           # background
        swf.tag(1009, struct.pack("<IHHH", 1, 13, size, size) + swf.pstr(picture) + swf.pstr(f"{picture}.tga") + b"\x00"),
        swf.tag(56, struct.pack("<HH", 1, 1) + picture.encode("ascii") + b"\x00"),             # export the image
        swf.tag(2, _square_shape(2, 1, size)),
        swf.tag(26, b"\x06" + struct.pack("<HH", 1, 2) + b"\x00"),                             # place it, depth 1
        swf.tag(1),                                                                            # show frame
        swf.tag(0),
    ))
    body = swf.rect(0, 11000, 0, 8000) + struct.pack("<HH", 24 << 8, 1) + tags
    return b"GFX" + bytes([11]) + struct.pack("<I", 8 + len(body)) + body


# --- Runtime

def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def movie(package_name: str, texture_name: str) -> UObject | None:
    """The one-picture movie for this texture of an icon package, made once (rooted), or None while the texture isn't
    resident."""
    found = _find("SwfMovie", f"{package_name}.{texture_name}{MOVIE_SUFFIX}")
    if found is not None:
        return found
    package = _find("Package", package_name)
    texture = _find("Texture2D", f"{package_name}.{texture_name}")
    if package is None or texture is None:
        if f"{package_name}.{texture_name}" not in _said:
            _said.add(f"{package_name}.{texture_name}")
            _log(f"no picture {package_name}.{texture_name} in memory")
        return None
    made = unrealsdk.construct_object("SwfMovie", package, texture_name + MOVIE_SUFFIX)
    made.RawData = list(icon_swf(texture_name))
    made.References = [texture]
    made.ObjectFlags = int(made.ObjectFlags) | _RF_ROOTSET
    return made


def apply() -> int:
    """Give each of the hunters' resident skills its own icon movie (idempotent). Returns how many changed."""
    changed = 0
    for path, (package_name, texture_name) in natives.icons.items():
        skill = _find("SkillDefinition", path)
        if skill is None:
            continue
        icon = skill.SkillIcon
        if icon is not None and icon.Name.endswith(MOVIE_SUFFIX):
            continue
        made = movie(package_name, texture_name)
        if made is not None:
            skill.SkillIcon = made
            changed += 1
    if changed:
        _log(f"{changed} skills given their own icon movie")
    return changed


def prepare() -> bool:
    """The setup step (after core/natives.py has read the tables)."""
    apply()
    return True


@hook("WillowGame.WillowPlayerController:InitPlayerSkillTree", Type.POST)
def _after_skill_tree(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    apply()


@hook("WillowGame.StatusMenuExGFxMovie:SetupSkillTree")
def _before_skill_menu(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    apply()


HOOKS = (_after_skill_tree, _before_skill_menu)
