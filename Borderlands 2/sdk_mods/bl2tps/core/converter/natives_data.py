"""What a hunter's TPS-only behaviours were set to do, read from his own TPS package at build time.

The converter makes each behaviour class BL2 lacks a `Behavior_DebugMessage` (BL2 runs that, and its graph flows on);
the export keeps its name and its place in the graph, but BL2 can't read the TPS class's settings any more (it skips
tagged properties its class doesn't have). core/natives.py runs those behaviours from Python, and this is where it
gets their settings: one JSON file per hunter, written with his build, `{in-game path: {class, settings}}`.

Values come out as JSON: numbers, switches, names and strings as they are, an object as its in-game path (BL2 writes a
subobject of a top-level object with ':' - `Pkg.Group.Obj:Sub.SubSub`), a Vector as [x, y, z], a struct as a dict and
an array as a list.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

CARRIED = "__carried__"          # the file's entry listing his Startup-carried objects (not a behaviour)
OBJECTS = "__objects__"          # the settings of TPS-only objects a behaviour's settings name (Blood Rush's definition)


def referenced_objects(pkg: Any, data: dict[str, Any], already: dict[str, Any] | None = None) -> dict[str, Any]:
    """The objects of `pkg` that the behaviours' settings in `data` name and BL2 can't load (a TPS-only class, which
    the converter leaves out): {in-game path: {"class", "settings"}}. Athena's Blood Rush keeps its dash in an
    OzBloodRushDefinition (2026-10-18)."""
    reader = _Reader(pkg)
    load = getattr(__import__("upkextract"), "_load")
    by_path = {game_path(pkg, e.index): e for e in pkg.exports}
    out: dict[str, Any] = dict(already or {})
    for entry in data.values():
        if not isinstance(entry, dict):
            continue
        for value in entry.get("settings", {}).values():
            export = by_path.get(value) if isinstance(value, str) else None
            if export is None or value in out:
                continue
            cls = pkg.class_of(export).split(".")[-1]
            if not cls.startswith(("Oz", "OZ")):
                continue
            load(pkg, export)
            tags, _end = pkg.tagged_properties(export)
            values = reader.tags(tags[0].tag_pos, export.serial_offset + export.serial_size)[0] if tags else {}
            out[value] = {"class": cls, "settings": values}
    return out

# immutable structs (serialised as raw members, no tags): name -> (struct format, size)
_RAW_STRUCTS = {"Vector": ("<3f", 12), "Rotator": ("<3i", 12), "Vector2D": ("<2f", 8), "LinearColor": ("<4f", 16),
                "Color": ("<4B", 4)}


def _class_name(pkg: Any, index: int) -> str:
    o = pkg.obj(index)
    if index < 0:
        return o.class_name
    return pkg.class_of(o).split(".")[-1]


def game_path(pkg: Any, index: int) -> str:
    """An object's path as the game writes it: ':' after the first object below the packages, '.' elsewhere."""
    chain = []
    while index:
        chain.append(index)
        index = pkg.obj(index).outer
    chain.reverse()
    out = pkg.obj(chain[0]).name
    for parent, child in zip(chain, chain[1:]):
        parent_is_package = _class_name(pkg, parent) == "Package"
        grand = pkg.obj(parent).outer
        sep = ":" if not parent_is_package and (grand == 0 or _class_name(pkg, grand) == "Package") else "."
        out += sep + pkg.obj(child).name
    return out


class _Reader:
    def __init__(self, pkg: Any) -> None:
        self.pkg = pkg
        self.buf = pkg.buf

    def fname(self, off: int) -> tuple[str, int]:
        return self.pkg._fname_at(off), off + 8

    def ref(self, off: int) -> str | None:
        idx = struct.unpack_from("<i", self.buf, off)[0]
        return game_path(self.pkg, idx) if idx else None

    def tags(self, off: int, end: int) -> tuple[dict[str, Any], int]:
        out: dict[str, Any] = {}
        while off < end:
            name, off = self.fname(off)
            if name == "None":
                return out, off
            typ, off = self.fname(off)
            size, aidx = struct.unpack_from("<ii", self.buf, off)
            off += 8
            extra = ""
            if typ == "StructProperty" or typ == "ByteProperty":
                extra, off = self.fname(off)
            if typ == "BoolProperty":
                out[name] = bool(self.buf[off])
                off += 1
                continue
            key = f"{name}[{aidx}]" if aidx else name
            out[key] = self.value(typ, extra, off, size)
            off += size
        return out, off

    def value(self, typ: str, extra: str, start: int, size: int) -> Any:
        if typ in ("ObjectProperty", "ClassProperty", "ComponentProperty", "InterfaceProperty"):
            return self.ref(start)
        if typ == "FloatProperty":
            return round(struct.unpack_from("<f", self.buf, start)[0], 6)
        if typ == "IntProperty":
            return struct.unpack_from("<i", self.buf, start)[0]
        if typ == "NameProperty":
            return self.fname(start)[0]
        if typ == "ByteProperty":
            return self.fname(start)[0] if size == 8 else self.buf[start]
        if typ == "StrProperty":
            n = struct.unpack_from("<i", self.buf, start)[0]
            if n >= 0:
                return bytes(self.buf[start + 4:start + 4 + max(n - 1, 0)]).decode("latin-1")
            return bytes(self.buf[start + 4:start + 4 - 2 * n - 2]).decode("utf-16-le")
        if typ == "StructProperty":
            return self.struct(extra, start, start + size)
        if typ == "ArrayProperty":
            return self.array(start, start + size)
        return None

    def struct(self, name: str, start: int, end: int) -> Any:
        raw = _RAW_STRUCTS.get(name)
        if raw is not None and end - start == raw[1]:
            return [round(v, 6) if isinstance(v, float) else v for v in struct.unpack_from(raw[0], self.buf, start)]
        try:
            return self.tags(start, end)[0]
        except (ValueError, struct.error, IndexError):
            return None

    def array(self, start: int, end: int) -> list[Any]:
        n = struct.unpack_from("<i", self.buf, start)[0]
        body = end - start - 4
        if n == 0:
            return []
        if body == 4 * n:                                     # object references (or ints: read as references)
            return [self.ref(start + 4 + 4 * k) for k in range(n)]
        items, p = [], start + 4
        try:
            for _ in range(n):
                item, p = self.tags(p, end)
                items.append(item)
        except (ValueError, struct.error, IndexError):
            return items
        return items


def settings(pkg: Any, classes: set[str], within: tuple[str, ...] = ()) -> dict[str, dict[str, Any]]:
    """Every export of these TPS classes in `pkg` (only inside the objects `within`, if given): {in-game path:
    {"class": short class name, "settings": {...}}}."""
    reader = _Reader(pkg)
    load = getattr(__import__("upkextract"), "_load")   # a lazily read package (findexport.PartialPackage) reads it now
    out: dict[str, dict[str, Any]] = {}
    for e in pkg.exports:
        cls = pkg.class_of(e)
        if cls not in classes:
            continue
        load(pkg, e)
        if within:
            path = pkg.path_of(e.index)
            if not any(path == o or path.startswith(o + ".") for o in within):
                continue
        try:
            tags, _end = pkg.tagged_properties(e)
            values = reader.tags(tags[0].tag_pos, e.serial_offset + e.serial_size)[0] if tags else {}
        except (ValueError, struct.error, IndexError):
            values = {}
        out[game_path(pkg, e.index)] = {"class": cls.split(".")[-1], "settings": values}
    return out


DIALOG = "__dialog__"            # the dialog tags his package names, with their TPS settings (core/hunter.py makes them)
DIALOG_CLASSES = ("WillowDialogEventTag", "WillowDialogNameTag")


def dialog_tags(pkg: Any, startup: Any, roots: tuple[str, ...] = (), within: tuple[str, ...] = ()) -> dict[str, Any]:
    """The dialog tags `pkg` imports that TPS keeps in its Startup.upk (`startup`), with their settings: {path:
    {"class", "settings"}}. BL2 has few of them loaded when a hunter's package loads (BL2 keeps its own in each
    class's package; TPS's aren't BL2's at all), so his body class's name tag and his dialog group's event tags were
    None: Wilhelm, Nisha and Athena had no name tag (2026-10-18). An event tag is a priority; a name tag a caller name
    and its name and class tags.

    `roots`: his own dialog carried from Startup.upk (Claptrap's group, character.dialog_targets): the tags those
    name are wanted too, except the ones inside `within`, which that package carries itself."""
    wanted = {pkg.path_of(imp.index) for imp in pkg.imports if imp.class_name in DIALOG_CLASSES}
    reader = _Reader(startup)
    load = getattr(__import__("upkextract"), "_load")
    if roots:
        by_path = {startup.path_of(e.index): e for e in startup.exports}
        for root in roots:
            export = by_path.get(root)
            if export is None:
                continue
            load(startup, export)
            tags, _end = startup.tagged_properties(export)
            values = reader.tags(tags[0].tag_pos, export.serial_offset + export.serial_size)[0] if tags else {}
            for value in values.values():
                wanted.update(v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str))
    inside = tuple(f"{w}." for w in within)
    wanted = {w for w in wanted if not w.startswith(inside)}
    if not wanted:
        return {}
    out: dict[str, Any] = {}
    for e in startup.exports:
        cls = startup.class_of(e).split(".")[-1]
        if cls not in DIALOG_CLASSES:
            continue
        path = startup.path_of(e.index)
        if path not in wanted:
            continue
        load(startup, e)
        try:
            tags, _end = startup.tagged_properties(e)
            values = reader.tags(tags[0].tag_pos, e.serial_offset + e.serial_size)[0] if tags else {}
        except (ValueError, struct.error, IndexError):
            values = {}
        out[path] = {"class": cls, "settings": values}
    return out


ICONS = "__icons__"              # each skill's TPS picture: {skill path: [its icon package, the picture's texture]}


def skill_icons(pkg: Any, within: tuple[str, ...] = ()) -> dict[str, list[str]]:
    """Each skill of `pkg` (only inside the objects `within`, if given) and the picture TPS shows for it: TPS draws a
    character's skill icons from one shared movie and picks each picture by name (`SkillIconTextureName`, a field
    BL2's SkillDefinition lacks), the textures sitting in the movie's package (`SkillIcon`'s). core/skillicons.py
    builds BL2's one-picture movie for each."""
    reader = _Reader(pkg)
    load = getattr(__import__("upkextract"), "_load")
    out: dict[str, list[str]] = {}
    for e in pkg.exports:
        if pkg.class_of(e) != "WillowGame.SkillDefinition":
            continue
        path = pkg.path_of(e.index)
        if within and not any(path == o or path.startswith(o + ".") for o in within):
            continue
        load(pkg, e)
        try:
            tags, _end = pkg.tagged_properties(e)
            values = reader.tags(tags[0].tag_pos, e.serial_offset + e.serial_size)[0] if tags else {}
        except (ValueError, struct.error, IndexError):
            continue
        picture, movie = values.get("SkillIconTextureName"), values.get("SkillIcon")
        if picture and picture != "None" and movie:
            out[game_path(pkg, e.index)] = [movie.split(".")[0], picture]
    return out


def write(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
