"""The cryo Nova and Spike shields' icon on BL2's HUD (the "primed" icon on the shield bar).

A Nova or Spike shield names a frame of one clip in BL2's HUD movie (UI_HUD.HUD) by its `PrimedFlashFrameName`:
"nova-fire", "nova-shock" ... "spike-fire", "spike-shock" ... TPS's movie has two frames more, "nova-ice" and
"spike-ice"; BL2's has neither, so the cryo shields (copies of BL2's shock ones) showed shock's icon. Read from both
movies (2026-10-27):
- BL2's spike frames show one spike graphic and differ only in a colour transform added on top ("spike-fire" none);
  TPS's "spike-ice" is that same art with no transform (its sheet's pixels average the same as BL2's spike: 71,105,85
  against 71,105,86). So "spike-ice" here is the spike with no transform.
- Each nova frame is its element's own animation. TPS's ice nova is cyan-white (its art averages ~166,241,238), BL2's
  shock nova blue-white (~162,182,248): "nova-ice" here is the shock nova's animation with the difference added
  (`NOVA_TINT`), so it plays as BL2's does and reads as cryo.
The two frames go at the end of the clip (none of BL2's frames moves), in memory, before a map makes the game read the
movie (as cardicons.py does for the cards); then the cryo shields name them. A movie this doesn't recognise is left as
it is and the shields keep shock's frames.
"""

from __future__ import annotations

import struct
import zlib

import unrealsdk

from ..core import swf
from . import cardicons

HUD_MOVIE = "UI_HUD.HUD"
NOVA_FRAME, SPIKE_FRAME = "nova-ice", "spike-ice"
NOVA_MODEL = "nova-shock"
SPIKE_LABELS = ("spike-fire", "spike-shock", "spike-corrosive", "spike-explosive", "spike-amp")
NOVA_TINT = (5, 60, -10, 0)              # added to red, green, blue, alpha (of 255): shock's nova to TPS's ice nova
ready = False                             # the HUD movie has both frames, and the game reads it with them
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] HUD icons: {msg}")


def _once(key: str, msg: str) -> None:
    if key not in _said:
        _said.add(key)
        _log(msg)


def cxform(add: tuple[int, int, int, int] | None) -> bytes:
    """A colour transform with alpha (CXFORMWITHALPHA): `add` terms only; None changes nothing."""
    bits = swf.Bits()
    if add is None:
        return bits.put(0, 1).put(0, 1).put(0, 4).done()
    size = max(swf.signed_bits(*add), 2)
    bits.put(1, 1).put(0, 1).put(size, 4)
    for value in add:
        bits.put(value & ((1 << size) - 1), size)
    return bits.done()


def _find_clip(body: bytes, first: int) -> tuple[int, int, int]:
    """The clip of the shield icons: where its tag starts, where its data starts, its length."""
    found = None
    for code, at, length, tag_at in cardicons._tags(body, first, len(body)):
        if code != 39:
            continue
        names = {name for name, _shown in cardicons._frames(body, at, length)}
        if NOVA_MODEL in names and names.issuperset(SPIKE_LABELS):
            if NOVA_FRAME in names or SPIKE_FRAME in names:
                raise cardicons._Unknown("it has the ice frames already")
            if found is not None:
                raise cardicons._Unknown("two clips have the shield icon frames")
            found = (tag_at, at, length)
    if found is None:
        raise cardicons._Unknown("its shield icon clip wasn't found")
    return found


def patched(raw: bytes) -> bytes:
    """BL2's HUD movie with the two ice frames. Raises cardicons._Unknown when it isn't what this was written for."""
    kind, version = raw[:3], raw[3]
    if kind not in (b"CFX", b"GFX"):
        raise cardicons._Unknown(f"it starts with {kind!r}")
    body = zlib.decompress(raw[8:]) if kind == b"CFX" else raw[8:]
    if struct.unpack_from("<I", raw, 4)[0] != len(body) + 8:
        raise cardicons._Unknown("its length field doesn't match its data")
    first = (5 + 4 * (body[0] >> 3) + 7) // 8 + 4
    tag_at, start, length = _find_clip(body, first)
    frames = cardicons._frames(body, start, length)
    by_label = {name: shown for name, shown in frames if name}
    spikes = {tuple(sorted(by_label[label].items())) for label in SPIKE_LABELS}
    nova = by_label[NOVA_MODEL]
    if len(spikes) != 1 or len(nova) != 1 or set(frames[-1][1]) != {1} or frames[-1][1] != by_label[SPIKE_LABELS[-1]]:
        raise cardicons._Unknown("its spike frames or its last frame aren't laid out as BL2's")
    depth, nova_character = next(iter(nova.items()))
    if depth != 1:
        raise cardicons._Unknown(f"its nova icon is on depth {depth}")
    clip_id, count = struct.unpack_from("<HH", body, start)
    if count != len(frames) or body[start + length - 2:start + length] != b"\x00\x00":
        raise cardicons._Unknown(f"{count} frames named, {len(frames)} found")
    # "spike-ice": the spike that is there already, its colour transform cleared (move + colour transform)
    new = swf.tag(43, SPIKE_FRAME.encode("ascii") + b"\x00")
    new += swf.tag(26, bytes([0x09]) + struct.pack("<H", 1) + cxform(None)) + swf.tag(1)
    # "nova-ice": the spike taken off, the shock nova placed as BL2's nova frames place theirs, with the tint
    # (character, matrix, colour transform, ratio, name "inner")
    place = (bytes([0x3E]) + struct.pack("<HH", 1, nova_character) + b"\x00" + cxform(NOVA_TINT)
             + struct.pack("<H", 0x0C) + b"inner\x00")
    new += swf.tag(43, NOVA_FRAME.encode("ascii") + b"\x00") + swf.tag(28, struct.pack("<H", 1)) + swf.tag(26, place)
    new += swf.tag(1)
    inner = body[start + 4:start + length - 2] + new + swf.tag(0)
    data = struct.pack("<HH", clip_id, count + 2) + inner
    clip = struct.pack("<HI", 39 << 6 | 0x3F, len(data)) + data
    out = body[:tag_at] + clip + body[start + length:]
    names, end = set(), first
    for code, at, size, _tag_at in cardicons._tags(out, first, len(out)):        # read it back, as the game will
        end = at + size
        if code == 39:
            names |= {name for name, _shown in cardicons._frames(out, at, size)}
    if end != len(out) or not {NOVA_FRAME, SPIKE_FRAME} <= names:
        raise cardicons._Unknown("the changed movie didn't read back")
    packed = zlib.compress(out, 9) if kind == b"CFX" else out
    return kind + bytes([version]) + struct.pack("<I", len(out) + 8) + packed


def frame(kind: str, fallback: str) -> str:
    """The frame a cryo shield of `kind` ("nova", "spike") names: its ice one once the HUD has it, else `fallback`."""
    return f"{kind}-ice" if ready else fallback


def apply() -> bool:
    """Give BL2's HUD the two ice frames, before a map makes the game read it. Idempotent; True when it has them."""
    global ready  # noqa: PLW0603
    if ready:
        return True
    movie = cardicons._find("SwfMovie", HUD_MOVIE)
    if movie is None:
        return False
    if not cardicons._in_front_end():
        _once("late", "a map is loaded already, so the game has read its HUD: the cryo shield icons come next start")
        return False
    data = bytes(movie.RawData)
    if len(data) < 8:
        _once("read", "the game has read its HUD already: the cryo shield icons come with the next start")
        return False
    try:
        new = patched(data)
    except cardicons._Unknown as ex:
        _once("unknown", f"BL2's HUD is left as it is ({ex}): cryo shields keep shock's icons there")
        return False
    movie.RawData = list(new)
    ready = True
    from . import gear  # noqa: PLC0415 - shields built before this name their ice frames now
    gear.retarget_primed()
    _log(f"the cryo Nova and Spike icons are on BL2's HUD ({len(new)} bytes of movie)")
    return True
