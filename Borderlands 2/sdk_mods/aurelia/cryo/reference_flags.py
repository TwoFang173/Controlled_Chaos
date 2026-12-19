"""Make named SDK cryo assets usable by BL2's native property/text importer."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject

# Verified with native `set` in this BL2 build on 2026-12-18: root-only and 0x4 fail;
# 0x400000000 succeeds. Match Command Extensions' 0x400004000 construction flags.
# Do not substitute mods_base.ObjectFlags.ALLOW_CROSS_PACKAGE_REFERENCES (0x4).
PUBLIC = 0x400000000
KEEP_ALIVE = 0x4000
CONSTRUCTION_FLAGS = PUBLIC | KEEP_ALIVE


def publish(obj: UObject) -> UObject:
    """Keep this asset alive and make it and its outer chain externally referenceable.

    Preserve every existing flag. Existing outer packages receive visibility only; their
    lifetimes are still managed by the game or their owning SDK module.
    """
    flags = int(obj.ObjectFlags)
    if (flags & CONSTRUCTION_FLAGS) != CONSTRUCTION_FLAGS:
        obj.ObjectFlags = flags | CONSTRUCTION_FLAGS
    parent = obj.Outer
    while parent is not None:
        flags = int(parent.ObjectFlags)
        if not flags & PUBLIC:
            parent.ObjectFlags = flags | PUBLIC
        parent = parent.Outer
    return obj


def publish_all(objects: Iterable[UObject]) -> None:
    """Also cover definitions found in an existing runtime cache."""
    for obj in objects:
        publish(obj)


def construct_object(cls: Any, outer: UObject | None, name: str, flags: int = 0,
                     template: UObject | None = None) -> UObject:
    """Construct a named cryo asset with native reference visibility from the outset."""
    flags = int(flags) | CONSTRUCTION_FLAGS
    obj = (unrealsdk.construct_object(cls, outer, name, flags, template) if template is not None
           else unrealsdk.construct_object(cls, outer, name, flags))
    return publish(obj)
