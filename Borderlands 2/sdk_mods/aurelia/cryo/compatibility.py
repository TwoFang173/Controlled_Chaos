"""User-configurable cryo exclusions for weapon and gear part-list collections."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import unrealsdk
from mods_base.settings import SETTINGS_DIR

SETTINGS_FILE = SETTINGS_DIR / "cryo_compatibility.json"
LEGACY_SETTINGS_FILE = SETTINGS_DIR / "aurelia_compatibility.json"
GAME_ROOT = SETTINGS_DIR.parent.parent
_DEFAULTS = {
    "gear_part_lists": frozenset({"GD_GrenadeMods.PartLists.Parts_Deathwish".casefold()}),
    # Transmogrify's element-dependent behaviors do not support cryo.
    "weapon_part_lists": frozenset({
        "GD_Orchid_RaidWeapons.SMG.Orchid_Seraph_Transmogrify_Balance:"
        "WeaponPartListCollectionDefinition_1000".casefold(),
    }),
}
_DEFAULT_PATCH_FILES = (r"Binaries\Patch_Chaos.blcm",)
_OBJECT_REFERENCE = re.compile(
    rb"(ItemPartListCollectionDefinition|ItemPartListDefinition|WeaponPartListCollectionDefinition)'([^']+)'",
    re.IGNORECASE,
)
_CODE_OPEN = re.compile(rb"<code\b[^>]*>", re.IGNORECASE)
_SET_COMMAND = re.compile(rb"^\s*set\s+(\S+)\s+(\S+)", re.IGNORECASE)
_GEAR_PART_DATA = frozenset({
    "weightedparts", "alphapartdata", "betapartdata", "gammapartdata", "deltapartdata", "epsilonpartdata",
    "zetapartdata", "etapartdata", "thetapartdata",
})
_WEAPON_PART_DATA = frozenset({
    "sightpartdata", "elementalpartdata", "barrelpartdata", "accessory1partdata", "accessory2partdata",
    "grippartdata", "stockpartdata", "bodypartdata",
})
_exclusions: dict[str, frozenset[str]] | None = None
_explicit_exclusions: dict[str, frozenset[str]] = {}
_patch_files: tuple[Path, ...] = ()


def _code_blocks(path: Path) -> Iterator[bytes]:
    buffer = bytearray()
    code = bytearray()
    in_code = False
    xml_closed = False
    xml_end = b"</BLCMM>"
    with path.open("rb") as patch:
        while chunk := patch.read(64 * 1024):
            buffer.extend(chunk)
            while True:
                if in_code:
                    end = buffer.find(b"</code>")
                    if end < 0:
                        code.extend(buffer)
                        buffer.clear()
                        break
                    code.extend(buffer[:end])
                    yield bytes(code)
                    code.clear()
                    del buffer[:end + len(b"</code>")]
                    in_code = False
                    continue

                opening = _CODE_OPEN.search(buffer)
                end = buffer.find(xml_end)
                if end >= 0 and (opening is None or end < opening.start()):
                    xml_closed = True
                    break
                if opening is None:
                    if len(buffer) > 64:
                        del buffer[:-64]
                    break
                if opening.start():
                    del buffer[:opening.start()]
                tag_end = buffer.find(b">")
                if tag_end < 0:
                    break
                del buffer[:tag_end + 1]
                in_code = True
            if xml_closed:
                break

    if not xml_closed:
        raise ValueError("BLCMM XML section is not closed")


def _scan_patch(path: Path) -> tuple[set[str], set[str]]:
    gear: set[str] = set()
    weapons: set[str] = set()
    for block in _code_blocks(path):
        command = _SET_COMMAND.match(block)
        if command is None:
            continue

        target = command.group(1).decode("ascii", "replace").casefold()
        property_name = command.group(2).decode("ascii", "replace").casefold()
        for class_name, object_path in _OBJECT_REFERENCE.findall(block):
            path_name = object_path.decode("ascii", "replace").casefold()
            if class_name.lower().startswith(b"weapon"):
                weapons.add(path_name)
            else:
                gear.add(path_name)

        if property_name in _GEAR_PART_DATA:
            gear.add(target)
        elif property_name in _WEAPON_PART_DATA:
            weapons.add(target)
        elif property_name == "materialpartdata":
            (weapons if "weap" in target else gear).add(target)

    return gear, weapons


def _load() -> dict[str, frozenset[str]]:
    global _explicit_exclusions, _patch_files
    try:
        try:
            settings_text = SETTINGS_FILE.read_text(encoding="utf-8")
        except FileNotFoundError:
            settings_text = LEGACY_SETTINGS_FILE.read_text(encoding="utf-8")
        settings = json.loads(settings_text)
    except FileNotFoundError:
        unrealsdk.logging.warning(
            f"[Aurelia] compatibility settings missing at {SETTINGS_FILE}; using built-in rules"
        )
        settings = {}
    except (OSError, UnicodeError, json.JSONDecodeError) as ex:
        unrealsdk.logging.warning(
            f"[Aurelia] compatibility settings could not be read ({type(ex).__name__}: {ex}); "
            "using built-in rules"
        )
        settings = {}

    if not isinstance(settings, dict):
        unrealsdk.logging.warning(
            "[Aurelia] compatibility settings must be a JSON object; using built-in rules"
        )
        settings = {}

    parsed: dict[str, frozenset[str]] = {}
    for key in _DEFAULTS:
        values = settings.get(key, list(_DEFAULTS[key]))
        if not isinstance(values, list):
            unrealsdk.logging.warning(
                f"[Aurelia] compatibility setting {key!r} must be a list; using built-in exclusions"
            )
            parsed[key] = _DEFAULTS[key]
            continue
        valid = set()
        has_invalid_value = False
        for value in values:
            if not isinstance(value, str) or not value.strip():
                unrealsdk.logging.warning(
                    f"[Aurelia] compatibility setting {key!r} entries must be non-empty strings; "
                    f"ignoring {value!r}"
                )
                has_invalid_value = True
                continue
            valid.add(value.strip().casefold())
        if has_invalid_value:
            valid.update(_DEFAULTS[key])
        parsed[key] = frozenset(valid)

    patch_files = settings.get("patch_files", list(_DEFAULT_PATCH_FILES))
    if not isinstance(patch_files, list):
        unrealsdk.logging.warning(
            "[Aurelia] compatibility setting 'patch_files' must be a list; using the built-in patch file"
        )
        patch_files = list(_DEFAULT_PATCH_FILES)

    _explicit_exclusions = parsed.copy()
    paths: list[Path] = []
    scanned = 0
    for filename in patch_files:
        if not isinstance(filename, str) or not filename.strip():
            unrealsdk.logging.warning(
                f"[Aurelia] compatibility setting 'patch_files' entries must be non-empty strings; "
                f"ignoring {filename!r}"
            )
            continue
        patch_path = Path(filename.strip())
        if not patch_path.is_absolute():
            patch_path = GAME_ROOT / patch_path
        paths.append(patch_path)
        try:
            gear_paths, weapon_paths = _scan_patch(patch_path)
        except (OSError, ValueError) as ex:
            unrealsdk.logging.warning(
                f"[Aurelia] compatibility patch {patch_path} was not scanned "
                f"({type(ex).__name__}: {ex})"
            )
            continue
        parsed["gear_part_lists"] = parsed["gear_part_lists"] | frozenset(gear_paths)
        parsed["weapon_part_lists"] = parsed["weapon_part_lists"] | frozenset(weapon_paths)
        scanned += 1

    _patch_files = tuple(paths)
    if scanned:
        unrealsdk.logging.info(
            f"[Aurelia] compatibility: scanned {scanned} BLCMM patch file(s); "
            f"excluding {len(parsed['gear_part_lists'])} gear and "
            f"{len(parsed['weapon_part_lists'])} weapon part-list paths"
        )
    return parsed


def excludes_part_list(kind: str, path: str) -> bool:
    """Whether an exact Unreal object path is excluded from cryo part-list changes."""
    global _exclusions
    if kind not in _DEFAULTS:
        raise ValueError(f"unknown cryo compatibility list kind: {kind!r}")
    if _exclusions is None:
        _exclusions = _load()
    return path.casefold() in _exclusions[kind]


def explicitly_excludes_part_list(kind: str, path: str) -> bool:
    """Manual/default exclusions, without the automatic exclusions for patch-owned lists."""
    excludes_part_list(kind, path)
    return path.casefold() in _explicit_exclusions[kind]


def patch_files() -> tuple[Path, ...]:
    """The configured patch files, in settings order, for repairing their explicit cryo references."""
    global _exclusions
    if _exclusions is None:
        _exclusions = _load()
    return _patch_files
