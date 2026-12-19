"""A hunter's action-skill meter, cut out of TPS's HUD movie into a movie of its own.

TPS's HUD movie (`UI_HUD.HUD`, in its Startup.upk) keeps every hunter's action-skill meter in one clip: a frame label a
hunter (`wilhelm_action`, `athena_action`...) places that hunter's own meter clip, a clip whose 100-odd frames are the
bar filling. BL2's HUD movie has the same clip with BL2's labels only, so a TPS hunter showed Axton's meter (BL2's
`soldier_action`). BL2 does show a meter of a hunter's own, from a separate movie (his name id's
`GFxActionSkillStartExternalClip`, loaded at its `dlc` label, the bar at `GFxActionSkillBarPath`): Gaige's and Krieg's,
and TPS's DLC hunters' (Jack's `UI_HUD_Qu_JackAAMeter`, whose root timeline is the bar). This makes such a movie of a
hunter's own meter clip: its definitions (the sprites it places, their shapes, their images) copied whole from the HUD
movie in their order, and its timeline as the root's. Its pictures are the HUD movie's external images (textures of
`UI_HUD`, named `HUD_I<hex>`), renamed by the caller into a package of the hunter's (BL2's UI_HUD has textures of the
same names: other pictures).
"""

from __future__ import annotations

import struct
import zlib

# Definition tags: each starts with the character id it defines (16 bits; DefineExternalImage2's is 32, low half first)
DEFINITIONS = frozenset({2, 22, 32, 83, 46, 84, 39, 37, 1008, 1009, 11, 33, 10, 48, 75, 13, 62, 88, 91, 90,
                         20, 21, 35, 36, 6, 7, 34})
PLACE = (26, 70)
SHAPES = frozenset({2, 22, 32, 83, 46, 84})
EXTERNAL_IMAGE = 1009
SUB_IMAGE = 1008
EDIT_TEXT = 37
EXPORTER_INFO = 1000
SPRITE = 39
FONTS = frozenset({10, 48, 75, 91})


def _tags(b: bytes, pos: int, end: int) -> list[tuple[int, int, int, int]]:
    """(code, start of the tag's header, start of its body, body length) of each tag from pos, to its End."""
    out = []
    while pos < end:
        head = pos
        h = struct.unpack_from("<H", b, pos)[0]
        pos += 2
        code, length = h >> 6, h & 0x3F
        if length == 0x3F:
            length = struct.unpack_from("<I", b, pos)[0]
            pos += 4
        out.append((code, head, pos, length))
        pos += length
        if code == 0:
            break
    return out


def _rect_len(b: bytes, pos: int) -> int:
    return (5 + (b[pos] >> 3) * 4 + 7) // 8


def _placed(b: bytes, q: int, code: int) -> int | None:
    """The character a PlaceObject2/3 places, None for a move of what is there."""
    if code == 26:
        flags, p = b[q], q + 3
    else:
        flags, flags2, p = b[q], b[q + 1], q + 4
        if flags2 & 0x08:                   # a class name
            p = b.index(b"\0", p) + 1
    return struct.unpack_from("<H", b, p)[0] if flags & 0x02 else None


def unpack(raw: bytes) -> tuple[bytes, bytes]:
    """A GFx movie's header (8 bytes) and its body, inflated."""
    sig = raw[:3]
    body = zlib.decompress(raw[8:]) if sig in (b"CFX", b"CWS") else raw[8:]
    return raw[:8], body


class Hud:
    def __init__(self, raw: bytes) -> None:
        self.header, self.b = unpack(raw)
        b = self.b
        self.rect_end = _rect_len(b, 0)
        self.frame_rate = b[self.rect_end:self.rect_end + 2]
        self.tags = _tags(b, self.rect_end + 4, len(b))
        self.defs: dict[int, tuple[int, int, int, int]] = {}
        for tag in self.tags:
            code, _head, q, _length = tag
            if code in DEFINITIONS:
                self.defs.setdefault(struct.unpack_from("<H", b, q)[0], tag)
        self.images = {cid for cid, t in self.defs.items() if t[0] in (EXTERNAL_IMAGE, SUB_IMAGE)}

    def image_name(self, cid: int) -> str:
        """An external image's file name, without its .tga."""
        code, _head, q, _length = self.defs[cid]
        b = self.b
        if code != EXTERNAL_IMAGE:
            return ""
        n1 = b[q + 10]
        p = q + 11 + n1
        return b[p + 1:p + 1 + b[p]].decode("latin1").removesuffix(".tga")

    def closure(self, root: int) -> set[int]:
        """Every character the clip `root` needs: what its sprites place, the images its shapes fill with (a sub-image
        and the picture it is cut from), an edit text's font."""
        b, out, todo = self.b, set(), [root]
        while todo:
            cid = todo.pop()
            if cid in out or cid not in self.defs:
                continue
            out.add(cid)
            code, _head, q, length = self.defs[cid]
            if code == SPRITE:
                for c, _h, x, _y in _tags(b, q + 4, q + length):
                    if c in PLACE:
                        placed = _placed(b, x, c)
                        if placed is not None:
                            todo.append(placed)
            elif code in SHAPES:
                body = b[q + 2:q + length]
                for i in range(len(body) - 2):     # a bitmap fill: its type (0x40-0x43), then the image's id
                    if 0x40 <= body[i] <= 0x43:
                        ref = struct.unpack_from("<H", body, i + 1)[0]
                        if ref in self.images:
                            todo.append(ref)
            elif code == SUB_IMAGE:
                todo.append(struct.unpack_from("<H", b, q + 2)[0])
            elif code == EDIT_TEXT:
                flags = struct.unpack_from("<H", b, q + 2 + _rect_len(b, q + 2))[0]
                if flags & 0x0001:              # HasFont (low byte's first bit after the swap)
                    todo.append(struct.unpack_from("<H", b, q + 4 + _rect_len(b, q + 2))[0])
        return out

    def meter(self, root: int, rename: dict[str, str]) -> tuple[bytes, list[str]]:
        """The movie of meter clip `root`: an uncompressed GFx movie whose root timeline is the clip's, and the
        external images it names (as renamed: `rename` maps an image's name to the texture's name it will have)."""
        b = self.b
        needed = self.closure(root)
        images = sorted(self.image_name(c) for c in needed if self.defs[c][0] == EXTERNAL_IMAGE)
        out = bytearray()
        for code, head, q, length in self.tags:
            if code == EXPORTER_INFO:
                out += b[head:q + length]
                break
        for code, head, q, length in self.tags:
            if code in DEFINITIONS and struct.unpack_from("<H", b, q)[0] in needed and \
                    self.defs.get(struct.unpack_from("<H", b, q)[0], (None, head))[1] == head:
                if code == SPRITE and struct.unpack_from("<H", b, q)[0] == root:
                    continue
                if code == EXTERNAL_IMAGE:
                    out += self._image_tag(q, length, rename)
                else:
                    out += b[head:q + length]
        _c, _h, q, length = self.defs[root]
        frames = struct.unpack_from("<H", b, q + 2)[0]
        for code, head, x, y in _tags(b, q + 4, q + length):      # the clip's own timeline, End included
            out += b[head:x + y]
        rect = b[:self.rect_end]
        body = rect + self.frame_rate + struct.pack("<H", frames) + bytes(out)
        return b"GFX" + self.header[3:4] + struct.pack("<I", 8 + len(body)) + body, images

    def _image_tag(self, q: int, length: int, rename: dict[str, str]) -> bytes:
        """An external image's tag with its file name (and export name) changed to the texture it will be."""
        b = self.b
        cid, fmt, w, h = struct.unpack_from("<IHHH", b, q)
        n1 = b[q + 10]
        export = b[q + 11:q + 11 + n1].decode("latin1")
        p = q + 11 + n1
        name = b[p + 1:p + 1 + b[p]].decode("latin1").removesuffix(".tga")
        tail = b[p + 1 + b[p]:q + length]
        new = rename.get(name, name)
        export = rename.get(export, export) if export else export
        data = struct.pack("<IHHH", cid, fmt, w, h) + bytes([len(export)]) + export.encode("latin1") \
            + bytes([len(new) + 4]) + (new + ".tga").encode("latin1") + tail
        if len(data) < 0x3F:
            return struct.pack("<H", EXTERNAL_IMAGE << 6 | len(data)) + data
        return struct.pack("<HI", EXTERNAL_IMAGE << 6 | 0x3F, len(data)) + data


def clip_of(hud: Hud, label: str) -> int | None:
    """The clip a meter label of TPS's HUD places (`athena_action` -> her meter clip)."""
    b = hud.b
    for cid, (code, _head, q, length) in hud.defs.items():
        if code != SPRITE:
            continue
        inner = _tags(b, q + 4, q + length)
        labels = [b[x:x + y].split(b"\0")[0].decode("latin1") for c, _h, x, y in inner if c == 43]
        if label not in labels:
            continue
        seen = False
        for c, _h, x, y in inner:
            if c == 43:
                seen = b[x:x + y].split(b"\0")[0].decode("latin1") == label
            elif seen and c in PLACE:
                placed = _placed(b, x, c)
                if placed is not None:
                    return placed
    return None
