"""Resolve cryo parts explicitly requested by a saved BLCMM patch, without changing its other rolls.

Read the executable commands after </BLCMM>, so unselected code and Spark hotfix payloads are not replayed.
Only SDK cryo references are repaired. Part metadata comes from the patch; existing non-cryo entries and the
live slot's enabled state are preserved. A truncated array can regain its declared suffix once all parts load.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import unrealsdk

from . import compatibility

_COMMAND = re.compile(rb"^set\s+(\S+)\s+(ElementalPartData|DeltaPartData)\s+(.+)", re.IGNORECASE)
_PROPERTIES = {"elementalpartdata": "ElementalPartData", "deltapartdata": "DeltaPartData"}
_INDICES = ("MinGameStageIndex", "MaxGameStageIndex", "DefaultWeightIndex")
_cache: dict[Path, tuple[tuple[int, int], dict]] = {}
_said: set[str] = set()


def _once(key: str, message: str) -> None:
    if key not in _said:
        _said.add(key)
        unrealsdk.logging.warning(f"[Cryo patch parts] {message}")


def _split(text: str) -> list[str]:
    """Comma-separated fields or array entries, respecting nested tuples and quoted references."""
    result, start, depth, quote = [], 0, 0, ""
    for i, char in enumerate(text):
        if quote:
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced tuple")
        elif char == "," and depth == 0:
            result.append(text[start:i].strip())
            start = i + 1
    if depth or quote:
        raise ValueError("unterminated tuple or reference")
    if text[start:].strip():
        result.append(text[start:].strip())
    return result


def _array(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if not (text.startswith("(") and text.endswith(")")):
        raise ValueError("expected a parenthesized value")
    return _split(text[1:-1])


def _fields(text: str) -> dict[str, str]:
    result = {}
    for item in _array(text):
        key, separator, value = item.partition("=")
        if not separator or key.strip() in result:
            raise ValueError("invalid or duplicate field")
        result[key.strip()] = value.strip()
    return result


def _reference(text: str) -> str | None:
    text = text.strip()
    if text.lower() == "none":
        return None
    if "'" in text:
        match = re.fullmatch(r"\w+'([^']+)'", text)
        if match is None:
            raise ValueError("invalid object reference")
        return match[1]
    if not text or any(c.isspace() for c in text):
        raise ValueError("invalid object path")
    return text


def _is_cryo(path: str | None, prop: str) -> bool:
    path = (path or "").casefold()
    return (path.startswith("gd_aureliacryo.") if prop == "ElementalPartData"
            else path.startswith("gd_aureliacryogear.accessory_ice"))


def _parse(value: str) -> list[dict[str, Any]]:
    data = _fields(value)
    if set(data) != {"bEnabled", "WeightedParts"} or data["bEnabled"].lower() not in {"true", "false"}:
        raise ValueError("unsupported part-data fields")
    entries = []
    for text in _array(data["WeightedParts"]):
        fields = _fields(text)
        if not {"Part", "Manufacturers", *_INDICES} <= fields.keys() or fields.keys() - {
                "Part", "Manufacturers", "bDisabled", *_INDICES}:
            raise ValueError("unsupported weighted-part fields")
        entry = {"Part": _reference(fields["Part"]), **{key: int(fields[key]) for key in _INDICES}}
        makers = []
        for text in _array(fields["Manufacturers"]):
            maker = _fields(text)
            if set(maker) != {"Manufacturer", "DefaultWeightIndex"}:
                raise ValueError("unsupported manufacturer fields")
            makers.append({"Manufacturer": _reference(maker["Manufacturer"]),
                           "DefaultWeightIndex": int(maker["DefaultWeightIndex"])})
        entry["Manufacturers"] = makers
        if "bDisabled" in fields:
            if fields["bDisabled"].lower() not in {"true", "false"}:
                raise ValueError("invalid disabled flag")
            entry["bDisabled"] = fields["bDisabled"].lower() == "true"
        entries.append(entry)
    return entries


def _read(path: Path) -> dict:
    """Last executable assignment wins, including a later assignment that removes cryo."""
    commands = {}
    executable = False
    with path.open("rb") as source:
        for line in source:
            if not executable:
                executable = b"</BLCMM>" in line
                continue
            command = _COMMAND.match(line)
            if command is not None:
                target, prop, value = (s.decode("ascii") for s in command.groups())
                commands[target.casefold(), _PROPERTIES[prop.lower()]] = (target, value)
    if not executable:
        raise ValueError("missing BLCMM executable section")
    result = {}
    for key, (target, value) in commands.items():
        result[key] = None
        if "gd_aureliacryo" not in value.casefold():
            continue
        try:
            entries = _parse(value)
        except ValueError as ex:
            _once(f"parse:{path}:{key}:{value}", f"{target}: explicit cryo parts not read: {ex}")
            continue
        if any(_is_cryo(e["Part"], key[1]) for e in entries):
            result[key] = (target, entries)
    return result


def _targets() -> dict:
    result = {}
    for path in compatibility.patch_files():
        try:
            stat = path.stat()
            signature = stat.st_mtime_ns, stat.st_size
            cached = _cache.get(path)
            if cached is None or cached[0] != signature:
                cached = signature, _read(path)
                _cache[path] = cached
            result.update(cached[1])
        except (OSError, UnicodeError, ValueError) as ex:
            _once(f"file:{path}:{ex}", f"{path}: explicit cryo parts not read: {ex}")
    return result


def _path(obj: Any) -> str | None:
    return obj._path_name().casefold() if obj is not None else None


def _object(path: str | None, objects: dict) -> Any:
    if path is None:
        return None
    key = path.casefold()
    if key not in objects:
        objects[key] = unrealsdk.find_object("Object", path)
    if objects[key] is None:
        raise LookupError(f"part or manufacturer not loaded: {path}")
    return objects[key]


def _entry(spec: dict, objects: dict) -> dict:
    """Resolve every reference before changing live memory; keep the staged data in Python containers."""
    fields = dict(spec)
    fields["Part"] = _object(spec["Part"], objects)
    fields["Manufacturers"] = [dict(m, Manufacturer=_object(m["Manufacturer"], objects))
                               for m in spec["Manufacturers"]]
    return fields


def _write_entry(entry: Any, fields: dict) -> None:
    """Write scalar fields in place. Never copy a parent part-data struct or its nested arrays."""
    for name, value in fields.items():
        if name not in {"Part", "Manufacturers"}:
            setattr(entry, name, value)
    makers = entry.Manufacturers
    wanted = fields["Manufacturers"]
    while len(makers) > len(wanted):
        makers.pop()
    for i, values in enumerate(wanted):
        if i == len(makers):
            makers.emplace_struct(i, **values)
        else:
            for name, value in values.items():
                setattr(makers[i], name, value)
    entry.Part = fields["Part"]


def _repair_list(coll: Any, prop: str, specs: list[dict], objects: dict) -> bool:
    data = getattr(coll, prop)
    entries = data.WeightedParts
    current = [_path(e.Part) for e in entries]
    # A different layout can mean the patch has not executed yet, or another mod owns the live list.
    # Never replace unrelated entries to make it fit. Nulls are accepted only at declared cryo positions.
    for actual, spec in zip(current, specs):
        expected = spec["Part"].casefold() if spec["Part"] is not None else None
        if actual != expected and not (actual is None and _is_cryo(expected, prop)):
            return False
    missing = len(current) < len(specs)
    broken = [i for i, spec in enumerate(specs[:len(current)])
              if _is_cryo(spec["Part"], prop) and current[i] is None]
    if not missing and not broken:
        return False
    indices = [*broken, *range(len(current), len(specs))]
    prepared = {i: _entry(specs[i], objects) for i in indices}
    for i in broken:
        _write_entry(entries[i], prepared[i])
    for i in range(len(current), len(specs)):
        # emplace_struct initializes the actual array's own struct type in place. Reacquire its
        # entry after each resize; a view of an earlier entry can point to the old allocation.
        entries.emplace_struct(len(entries))
        try:
            _write_entry(entries[i], prepared[i])
        except Exception:
            entries.pop()
            raise
    return True


def _repair(kind: str, prop: str, parts: dict) -> int:
    objects = {_path(p): p for p in parts.values()}
    cls = "WeaponPartListCollectionDefinition" if prop == "ElementalPartData" else "ItemPartListCollectionDefinition"
    count = 0
    for (_key, field), record in _targets().items():
        if field != prop or record is None:
            continue
        target, specs = record
        if compatibility.explicitly_excludes_part_list(kind, target):
            continue
        try:
            coll = unrealsdk.find_object(cls, target)
        except ValueError:
            # Objects belonging to an unloaded map/DLC are retried on the next registration.
            continue
        if coll is None:
            continue
        try:
            count += _repair_list(coll, prop, specs, objects)
        except Exception as ex:  # noqa: BLE001 - one unavailable part never blocks other lists
            _once(f"repair:{target}:{type(ex).__name__}:{ex}", f"{target}: repair deferred: {ex}")
    if count:
        unrealsdk.logging.info(f"[Cryo patch parts] repaired {count} {prop} lists from saved patch commands")
    return count


def repair_weapons(parts: dict) -> int:
    return _repair("weapon_part_lists", "ElementalPartData", parts)


def repair_grenades(parts: dict) -> int:
    return _repair("gear_part_lists", "DeltaPartData", parts)
