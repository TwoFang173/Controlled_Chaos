"""Read and write Wwise file packages (AKPK v1) and look inside their sound banks (BKHD v62). BL2 and TPS both use these.

An AKPK file is a header, a language map (id -> UTF-16 name), three lookup tables (banks, streamed files, external
files; entries: file id, block size, size, start block, language id) and the files' bytes, each at
start block x block size from the start of the file.

A bank is a list of sections (tag, size, bytes): BKHD, DIDX, DATA, HIRC, STID... HIRC holds the objects (type,
size, id, body): buses, sounds, containers, events and actions, linked by 32-bit ids (FNV-1 hashes of names).
"""

from __future__ import annotations

import os
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO


def open_shared(path: str | Path) -> BinaryIO:
    """Open a file for reading without getting in anyone's way, and with the best chance of getting in: on Windows
    with all three share flags. Python's own open() shares reading and writing but not deleting, so it can't open a
    file that another program holds in a way that lets it rename or remove it. The running game holds its own sound
    packs for reading and shares reading (measured), which either way of opening gets along with."""
    if sys.platform != "win32":
        return open(path, "rb")
    import ctypes  # noqa: PLC0415 - Windows only
    import msvcrt  # noqa: PLC0415
    from ctypes import wintypes  # noqa: PLC0415
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                     wintypes.DWORD, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    generic_read, share_all, open_existing, normal = 0x80000000, 0x1 | 0x2 | 0x4, 3, 0x80
    handle = kernel32.CreateFileW(str(path), generic_read, share_all, None, open_existing, normal, None)
    if handle is None or handle == wintypes.HANDLE(-1).value:
        code = ctypes.get_last_error()
        raise OSError(None, ctypes.FormatError(code).strip(), str(path), code)       # the right OSError for the code
    try:
        return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY), "rb")
    except Exception:
        kernel32.CloseHandle(handle)
        raise


def fnv1(name: str) -> int:
    """Wwise's ShortID: FNV-1, 32-bit, of the lower-cased name."""
    h = 2166136261
    for b in name.lower().encode("utf-8"):
        h = (h * 16777619) & 0xFFFFFFFF
        h ^= b
    return h


@dataclass
class Entry:
    id: int
    block: int
    lang: int
    data: bytes


@dataclass
class Pck:
    version: int
    lang_map: bytes                         # count, (offset, id) pairs, UTF-16 names; carried as-is
    externals: bytes = bytes(4)          # the external-files table, carried as-is (empty in her files)
    banks: list[Entry] = field(default_factory=list)
    streams: list[Entry] = field(default_factory=list)

    @property
    def languages(self) -> dict[int, str]:
        n = struct.unpack_from("<I", self.lang_map, 0)[0]
        out = {}
        for i in range(n):
            off, lid = struct.unpack_from("<II", self.lang_map, 4 + 8 * i)
            out[lid] = self.lang_map[off:off + 128].decode("utf-16-le", errors="replace").split("\x00")[0]
        return out


def read_pck(path: str | Path) -> Pck:
    d = Path(path).read_bytes()
    if d[:4] != b"AKPK":
        raise ValueError(f"{path} is not an AKPK file")
    _hdr, version, lang_sz, banks_sz, streams_sz, ext_sz = struct.unpack_from("<6I", d, 4)
    p = 28
    pck = Pck(version, d[p:p + lang_sz])
    p += lang_sz
    ext_at = p + banks_sz + streams_sz
    pck.externals = d[ext_at:ext_at + ext_sz]

    def table(pos: int) -> list[Entry]:
        n = struct.unpack_from("<I", d, pos)[0]
        out = []
        for i in range(n):
            fid, block, size, start, lang = struct.unpack_from("<5I", d, pos + 4 + 20 * i)
            out.append(Entry(fid, block, lang, d[start * block:start * block + size]))
        return out

    pck.banks = table(p)
    pck.streams = table(p + banks_sz)
    return pck


def read_bank(path: str | Path, bank_id: int) -> Entry | None:
    """One bank of a package, by id: only the header, the bank table and that bank are read. BL2's own bank package is
    320 MB, and the build runs inside the game, a 32-bit program that has no such room to spare. None when the
    package has no bank of that id."""
    with open_shared(path) as f:
        head = f.read(28)
        if len(head) < 28 or head[:4] != b"AKPK":
            raise ValueError(f"{path} is not an AKPK file")
        _hdr, _version, lang_sz, banks_sz, _streams_sz, _ext_sz = struct.unpack_from("<6I", head, 4)
        f.seek(28 + lang_sz)
        table = f.read(banks_sz)
        if len(table) < max(banks_sz, 4):
            raise ValueError(f"{path}: the bank table is cut short")
        for i in range(struct.unpack_from("<I", table, 0)[0]):
            fid, block, size, start, lang = struct.unpack_from("<5I", table, 4 + 20 * i)
            if fid == bank_id:
                f.seek(start * block)
                data = f.read(size)
                if len(data) != size:
                    raise ValueError(f"{path}: bank {bank_id:#x} is cut short")
                return Entry(fid, block, lang, data)
    return None


def write_pck(pck: Pck, path: str | Path) -> None:
    """Lay the package out again: header, language map, tables, then each file at a multiple of its block size."""
    lang_sz = len(pck.lang_map)
    banks_sz = 4 + 20 * len(pck.banks)
    streams_sz = 4 + 20 * len(pck.streams)
    ext_sz = len(pck.externals)
    header_end = 28 + lang_sz + banks_sz + streams_sz + ext_sz
    pos = header_end
    starts = []
    for e in pck.banks + pck.streams:
        pos = -(-pos // e.block) * e.block                   # round up to the file's block size
        starts.append(pos // e.block)
        pos += len(e.data)
    out = bytearray(pos)
    struct.pack_into("<4s6I", out, 0, b"AKPK", header_end - 8, pck.version, lang_sz, banks_sz, streams_sz, ext_sz)
    out[28:28 + lang_sz] = pck.lang_map
    out[header_end - ext_sz:header_end] = pck.externals
    for table_pos, entries, offset in ((28 + lang_sz, pck.banks, 0), (28 + lang_sz + banks_sz, pck.streams, len(pck.banks))):
        struct.pack_into("<I", out, table_pos, len(entries))
        for i, e in enumerate(entries):
            start = starts[offset + i]
            struct.pack_into("<5I", out, table_pos + 4 + 20 * i, e.id, e.block, len(e.data), start, e.lang)
            out[start * e.block:start * e.block + len(e.data)] = e.data
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(bytes(out))


def sections(bank: bytes) -> list[tuple[bytes, int, int]]:
    """(tag, start of its bytes, size) for each section of a bank."""
    out, p = [], 0
    while p + 8 <= len(bank):
        size = struct.unpack_from("<I", bank, p + 4)[0]
        out.append((bank[p:p + 4], p + 8, size))
        p += 8 + size
    return out


def hirc_objects(bank: bytes) -> list[tuple[int, int, int, int]]:
    """(type, id, start of its body in the bank, body size) for each HIRC object. The body starts with the id."""
    for tag, start, size in sections(bank):
        if tag == b"HIRC":
            n = struct.unpack_from("<I", bank, start)[0]
            out, p = [], start + 4
            for _ in range(n):
                typ, body = bank[p], struct.unpack_from("<I", bank, p + 1)[0]
                out.append((typ, struct.unpack_from("<I", bank, p + 5)[0], p + 5, body))
                p += 5 + body
            return out
    return []


def replace_ids(bank: bytes, mapping: dict[int, int]) -> tuple[bytes, int]:
    """Replace 32-bit ids inside HIRC object bodies (after each object's own id). Returns (bank, count)."""
    out = bytearray(bank)
    count = 0
    for _typ, _oid, start, size in hirc_objects(bank):
        for off in range(start + 4, start + size - 3):
            value = struct.unpack_from("<I", out, off)[0]
            if value in mapping:
                struct.pack_into("<I", out, off, mapping[value])
                count += 1
    return bytes(out), count


# HIRC object types (bank version 62), and where a node's parent id sits in its body when it carries no effects:
# after its id, an effects flag and an effects count come its bus and its parent. A sound has its source first: codec,
# stream type, media id, the bank that holds the media, the media's place in that bank's file and its size.
SOUND, ACTION, EVENT, RANDOM, SWITCH, MIXER, LAYER, ATTENUATION = 2, 3, 4, 5, 6, 7, 9, 14
_FOLLOWED = (SOUND, ACTION, RANDOM, SWITCH, LAYER, ATTENUATION, MIXER)
# An event: its id, a count, its actions' ids. An action: its id, its kind, what it acts on, then its properties
# (a count, the property ids, a value each), its ranged properties (a count), a fade curve, and for a stop a list of
# exceptions (a count). Read from the bank's own actions: property 0x0D is a delay and 0x0E a fade, both in
# milliseconds (TPS's elemental slams stop themselves that way, 800 ms in, over 1500 ms).
PLAY, STOP = 0x0403, 0x0103
_ACTION_KIND, _ACTION_TARGET = 4, 6
_DELAY, _FADE, _LINEAR = 0x0D, 0x0E, 0x04
_MIXER_EFFECTS, _MIXER_PARENT = 5, 10
# A node with effects: after the count, a bypass byte and one entry each (its slot, the effect's id, whether that is a
# share set, and whether the effect was rendered into the media when the bank was made), then its bus and its parent.
_EFFECT_SIZE = 7
_SOUND_STREAM, _SOUND_MEDIA, _SOUND_BANK, _SOUND_OFFSET, _SOUND_SIZE = 8, 12, 16, 20, 24
_ALIGN = 16


class MergeError(ValueError):
    """A bank laid out in a way the merge doesn't know: nothing is merged."""


def _u32(data: bytes, pos: int) -> int:
    return struct.unpack_from("<I", data, pos)[0]


def _layout(bank: bytes) -> dict[bytes, tuple[int, int]]:
    return {tag: (start, size) for tag, start, size in sections(bank)}


def _media(bank: bytes) -> dict[int, tuple[int, int]]:
    """Media id -> (offset in the DATA section, size), from the bank's index."""
    start, size = _layout(bank).get(b"DIDX", (0, 0))
    return {_u32(bank, start + 12 * i): struct.unpack_from("<2I", bank, start + 12 * i + 4) for i in range(size // 12)}


def _mixer_parent_at(bank: bytes, start: int) -> int:
    """Where a mixer's parent id sits: further on by its effects (Claptrap's voice mixers carry them, 2026-10-18)."""
    count = bank[start + _MIXER_EFFECTS]
    return start + _MIXER_PARENT + (1 + _EFFECT_SIZE * count if count else 0)


def _without_live_effects(body: bytes) -> bytes:
    """A mixer's body with its live effects taken out, the rendered ones kept (those are in its media already): a live
    effect is a plug-in BL2 may not have (TPS's Pitch Shifter on Claptrap's voice: BL2's banks never use it), and the
    share set it names is in a bank of TPS's own."""
    count = body[_MIXER_EFFECTS]
    if not count:
        return body
    first = _MIXER_EFFECTS + 2
    entries = [body[first + _EFFECT_SIZE * k:first + _EFFECT_SIZE * (k + 1)] for k in range(count)]
    kept = [e for e in entries if e[6]]
    rest = body[first + _EFFECT_SIZE * count:]
    if not kept:
        return body[:_MIXER_EFFECTS] + bytes([0]) + rest
    return body[:_MIXER_EFFECTS] + bytes([len(kept), body[_MIXER_EFFECTS + 1]]) + b"".join(kept) + rest


def _sound_source(bank: bytes, start: int, bank_id: int, media: dict[int, tuple[int, int]], data: int) -> int | None:
    """The media id of a sound whose media sits in this bank, checked against the bank's index (None: elsewhere)."""
    if _u32(bank, start + _SOUND_BANK) != bank_id:
        return None
    media_id = _u32(bank, start + _SOUND_MEDIA)
    place = media.get(media_id)
    if (_u32(bank, start + _SOUND_STREAM) != 0 or place is None or _u32(bank, start + _SOUND_OFFSET) != data + place[0]
            or _u32(bank, start + _SOUND_SIZE) != place[1]):
        raise MergeError(f"sound {_u32(bank, start):#x}: its source isn't laid out as expected")
    return media_id


def _actions(bank: bytes, events: list[int]) -> dict[int, list[tuple[int, int, int]]]:
    """Each event's actions that come along: (action id, its kind, what it acts on). Its plays; and of the others
    (a stop, a volume change) only those that act on something these events play. TPS's slam also stops the Oz
    kit's descent sound, which isn't carried: that action stays behind, with the sound it names."""
    by_id = {oid: (typ, start, size) for typ, oid, start, size in hirc_objects(bank)}
    missing = [event for event in events if by_id.get(event, (0,))[0] != EVENT]
    if missing:
        raise MergeError(f"events not in the bank: {[hex(e) for e in missing]}")
    found: dict[int, list[tuple[int, int, int]]] = {}
    for event in events:
        start = by_id[event][1]
        ids = struct.unpack_from(f"<{_u32(bank, start + 4)}I", bank, start + 8)
        if any(by_id.get(action, (0,))[0] != ACTION for action in ids):
            raise MergeError(f"event {event:#x} names an action that isn't in the bank")
        found[event] = [(action, struct.unpack_from("<H", bank, by_id[action][1] + _ACTION_KIND)[0],
                         _u32(bank, by_id[action][1] + _ACTION_TARGET)) for action in ids]
    played = {target for actions in found.values() for _action, kind, target in actions if kind == PLAY}
    return {event: [a for a in actions if a[1] == PLAY or a[2] in played] for event, actions in found.items()}


def _stop(action: int, target: int, delay: int, fade: int) -> bytes:
    """A stop action's body: `target` stopped `delay` ms after the event, fading over `fade` ms."""
    return (struct.pack("<IHI", action, STOP, target) + bytes((2, _DELAY, _FADE)) + struct.pack("<2i", delay, fade)
            + bytes((0, _LINEAR)) + struct.pack("<I", 0))


def _closure(bank: bytes, actions: dict[int, list[tuple[int, int, int]]]) -> list[tuple[int, int, int, int]]:
    """The objects the events need, in the bank's own order (children come before their parents there): their actions
    (`_actions`), what those play (containers and sounds, whole), the attenuations, and the mixers above them (see
    `_trimmed`)."""
    objects = hirc_objects(bank)
    by_id = {oid: (typ, start, size) for typ, oid, start, size in objects}
    wanted: set[int] = set(actions)
    queue = [action for kept in actions.values() for action, _kind, _target in kept]
    while queue:
        oid = queue.pop()
        if oid in wanted:
            continue
        wanted.add(oid)
        typ, start, size = by_id[oid]
        if typ == MIXER:                   # reached from below: only what is above it
            parent = _u32(bank, _mixer_parent_at(bank, start))
            if parent:
                if by_id.get(parent, (0,))[0] != MIXER:
                    raise MergeError(f"mixer {oid:#x}: its parent {parent:#x} isn't a mixer of this bank")
                queue.append(parent)
            continue
        for off in range(start + 4, start + size - 3):
            ref = _u32(bank, off)
            if ref != oid and by_id.get(ref, (0,))[0] in _FOLLOWED:
                queue.append(ref)
    return [o for o in objects if o[1] in wanted]


def _trimmed(bank: bytes, start: int, size: int, wanted: set[int]) -> bytes:
    """A mixer's body with only the wanted children left in its list, which ends the body: a count, then the ids. A
    bank loads a parent after its children and looks each one up, so a list naming objects left behind won't do."""
    for count in range((size - 4) // 4, -1, -1):
        pos = start + size - 4 - 4 * count
        if pos >= _mixer_parent_at(bank, start) + 4 and _u32(bank, pos) == count:
            children = struct.unpack_from(f"<{count}I", bank, pos + 4)
            kept = [c for c in children if c in wanted]
            return bank[start:pos] + struct.pack(f"<I{len(kept)}I", len(kept), *kept)
    raise MergeError(f"mixer {_u32(bank, start):#x}: no list of children at its end")


def merge_events(target: bytes, source: bytes, events: list[int],
                 cut: dict[int, tuple[int, int]] | None = None,
                 streamed: set[int] | None = None) -> tuple[bytes, int, int]:
    """`target` with `source`'s events added, and everything they play: their objects appended to its hierarchy, their
    media (kept in memory by the source bank) appended to its data. Returns (bank, objects added, media added).

    What moves with the media: the index grows, so the data starts later in the file; every sound of the bank names
    its media's place in the file, and those are moved along. The added sounds name the target as their bank.

    `cut`: event -> (delay, fade), both in ms: what that event plays is stopped `delay` after it starts, fading over
    `fade` (a stop action added to the event, as TPS's own events cut their sounds short).

    `streamed`: where a sound streams its media (a voice line), it comes as it is and its media's id is added here, for
    the streaming pack (none is merged without it). A mixer's live effects are left behind (_without_live_effects)."""
    t, s = _layout(target), _layout(source)
    if [tag for tag, _start, _size in sections(target)][:4] != [b"BKHD", b"DIDX", b"DATA", b"HIRC"] or b"DATA" not in s:
        raise MergeError("a bank without media in memory, or with its sections in another order")
    target_id, source_id = _u32(target, t[b"BKHD"][0] + 4), _u32(source, s[b"BKHD"][0] + 4)
    t_media, s_media = _media(target), _media(source)
    t_objects = hirc_objects(target)
    have = {oid for _typ, oid, _start, _size in t_objects}
    actions = _actions(source, events)
    closure = _closure(source, actions)
    wanted = {oid for _typ, oid, _start, _size in closure}
    added = [o for o in closure if o[1] not in have]
    # the stops that cut an event's sounds short: one per sound it plays, their ids made from what they stop
    stops: dict[int, list[tuple[int, bytes]]] = {}
    for event, (delay, fade) in (cut or {}).items():
        if event in have:
            continue                       # merged before: its stop is in the bank already
        for _action, kind, played in actions.get(event, ()):
            if kind == PLAY:
                action = fnv1(f"aurelia_stop_{played:08x}")
                if action in wanted or action in have:
                    raise MergeError(f"the id for a stop of {played:#x} is taken")
                stops.setdefault(event, []).append((action, _stop(action, played, delay, fade)))

    # the media the added sounds need, appended to the target's data
    data = bytearray(target[t[b"DATA"][0]:t[b"DATA"][0] + t[b"DATA"][1]])
    index = bytearray(target[t[b"DIDX"][0]:t[b"DIDX"][0] + t[b"DIDX"][1]])
    places = dict(t_media)
    new_media = 0
    for typ, _oid, start, _size in added:
        if typ != SOUND:
            continue
        if _u32(source, start + _SOUND_STREAM) != 0 and streamed is not None:
            streamed.add(_u32(source, start + _SOUND_MEDIA))
            continue
        media_id = _sound_source(source, start, source_id, s_media, s[b"DATA"][0])
        if media_id is None:
            raise MergeError(f"sound {_u32(source, start):#x}: its media isn't in the source bank")
        if media_id not in places:
            data += bytes(-len(data) % _ALIGN)
            offset, size = s_media[media_id]
            places[media_id] = (len(data), size)
            data += source[s[b"DATA"][0] + offset:s[b"DATA"][0] + offset + size]
            index += struct.pack("<3I", media_id, *places[media_id])
            new_media += 1
    data_start = t[b"DATA"][0] + len(index) - t[b"DIDX"][1]

    # the hierarchy: the target's own objects with their media's new place, then the added ones
    bodies = []
    for typ, _oid, start, size in t_objects:
        body = bytearray(target[start:start + size])
        if typ == SOUND and _sound_source(target, start, target_id, t_media, t[b"DATA"][0]) is not None:
            struct.pack_into("<I", body, _SOUND_OFFSET, data_start + t_media[_u32(target, start + _SOUND_MEDIA)][0])
        bodies.append((typ, bytes(body)))
    for typ, oid, start, size in added:
        body = bytearray(_without_live_effects(_trimmed(source, start, size, wanted)) if typ == MIXER
                         else source[start:start + size])
        if typ == SOUND and _u32(source, start + _SOUND_STREAM) == 0:
            struct.pack_into("<2I", body, _SOUND_BANK, target_id, data_start + places[_u32(source, start + _SOUND_MEDIA)][0])
        elif typ == EVENT:                 # its actions that came along, then its stops (an action precedes its event)
            ids = [action for action, _kind, _target in actions[oid]] + [action for action, _body in stops.get(oid, ())]
            bodies += [(ACTION, stop) for _action, stop in stops.get(oid, ())]
            body = bytearray(struct.pack(f"<II{len(ids)}I", oid, len(ids), *ids))
        bodies.append((typ, bytes(body)))
    hirc = struct.pack("<I", len(bodies)) + b"".join(bytes([typ]) + struct.pack("<I", len(body)) + body
                                                      for typ, body in bodies)

    out = bytearray()
    fresh = {b"DIDX": bytes(index), b"DATA": bytes(data), b"HIRC": hirc}
    for tag, start, size in sections(target):
        content = fresh.get(tag, target[start:start + size])
        out += tag + struct.pack("<I", len(content)) + content
    merged = bytes(out)
    if len(hirc_objects(merged)) != len(bodies) or sum(8 + size for _tag, _start, size in sections(merged)) != len(merged):
        raise MergeError("the merged bank doesn't read back")
    return merged, len(added) + sum(len(extra) for extra in stops.values()), new_media
