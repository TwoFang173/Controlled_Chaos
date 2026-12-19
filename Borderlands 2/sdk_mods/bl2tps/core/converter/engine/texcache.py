"""A hunter's own texture file caches: his look packages' textures, compressed and stored once.

Lifted from bl2-claptrap's tools/texcache.py (the Fragtrap port, which showed all of Claptrap's skins in BL2 this way),
for every from-scratch hunter. A TPS hunter's heads and skins keep their big mips in TPS's base caches
(`CharTextures.tfc`, `Textures.tfc`): shared with the whole game, so the build can't carry those files, and BL2 has
caches of the same names. `tps2bl2.inline_textures` stores each mip inline and uncompressed instead: 17 MB a skin
(measured 2026-10-30, Athena's), and a skin package built so crashed the game the moment it was asked for.

A texture file cache keeps the mips LZO-compressed, and a hunter's skins are recolours of the same maps. So each
texture's compressed mip blocks are copied verbatim out of the player's TPS cache into a cache of the hunter's,
named after the texture's own top-level group (`Char_Co_Gladiator`, `CD_Skins_Gladiator_MainGame`,
`CD_Heads_Gladiator_MainGame`: names already in every such package's table, and his alone, so no BL2 cache has
them), each source block stored once. Only the mip header's offset and the texture's cache name change in a package.

**A plan, the same for every package.** A build makes its files one at a time (core/converter/build.py), so a cache
can't be filled as packages go. `Plan` lists, once per build, every block that the hunter's packages name, in one
order, from the source packages alone: each package build reads its offsets from it, and the cache build writes the
blocks in that order. Both come out the same from the same TPS.
"""

from __future__ import annotations

import struct
from collections import Counter
from pathlib import Path

import texdump
import tps2bl2
from upk import Package

SEPARATE_FILE, UNUSED = texdump.SEPARATE_FILE, texdump.UNUSED


def _mips(pkg: Package, export) -> list[tuple[int, int, int, int]]:
    """A texture's mip headers: (position of the header, flags, size, offset) of each."""
    _values, end = texdump._tags(pkg, export)  # noqa: SLF001
    pos = end
    flags, _c, size, _o = struct.unpack_from("<Iiii", pkg.buf, pos)
    pos += 16
    if not flags & (SEPARATE_FILE | UNUSED) and size > 0:
        pos += size                                       # an inline SourceArt payload (cooked textures: none)
    n = struct.unpack_from("<i", pkg.buf, pos)[0]
    pos += 4
    out = []
    for _ in range(n):
        header = pos
        flags, _c, size, offset = struct.unpack_from("<Iiii", pkg.buf, pos)
        pos += 16
        out.append((header, flags, size, offset))
        if flags & UNUSED:
            pos += 8
        elif flags & SEPARATE_FILE:
            pos += 8
        else:
            pos += size + 8
    return out


def cached_textures(pkg: Package, groups: tuple[str, ...]) -> list[tuple[object, str, str]]:
    """The textures of `pkg` that go into a cache of his: (export, his cache name, the TPS cache they stream from)."""
    out = []
    for export in pkg.exports:
        if pkg.class_of(export) != "Engine.Texture2D":
            continue
        values, _end = texdump._tags(pkg, export)  # noqa: SLF001
        cache = values.get("TextureFileCacheName", "None")
        if cache in ("None", *tps2bl2.CARRIED_CACHES):
            continue
        group = pkg.path_of(export.index).split(".")[0]
        if group.lower().startswith(tuple(g.lower() for g in groups)):   # names ignore case (cd_skins_enforcer_...)
            out.append((export, group, cache))
    return out


class Plan:
    """Every compressed block the hunter's look packages stream, in one order, and where each lands in his caches."""

    def __init__(self, sources: list[Path], groups: tuple[str, ...], cache: str | None = None) -> None:
        """`cache`: one cache of that name for every group (a hunter's own name, added to each package's names: a
        group's name may be a cache another mod already writes, the Fragtrap port's `Char_Co_Prototype`)."""
        self.groups = groups
        self.cache = cache
        self.blocks: dict[str, list[tuple[str, int, int]]] = {}       # his cache -> [(TPS cache, offset, size)]
        self.at: dict[tuple[str, str, int, int], int] = {}             # (his cache, TPS cache, offset, size) -> offset
        self.tfc: dict[str, Path] = {}                                 # TPS cache name -> its file
        for src in sorted(sources):
            pkg = Package.load(src)
            dirs = tps2bl2._texture_cache_dirs(src)  # noqa: SLF001
            for export, name, cache in cached_textures(pkg, groups):
                name = self.cache or name
                if cache not in self.tfc:
                    found = next((d / f"{cache}.tfc" for d in dirs if (d / f"{cache}.tfc").is_file()), None)
                    if found is None:
                        continue
                    self.tfc[cache] = found
                for _header, flags, size, offset in _mips(pkg, export):
                    if flags & UNUSED or not flags & SEPARATE_FILE:
                        continue
                    key = (name, cache, offset, size)
                    if key in self.at:
                        continue
                    blocks = self.blocks.setdefault(name, [])
                    self.at[key] = sum(s for _c, _o, s in blocks)
                    blocks.append((cache, offset, size))

    def apply(self, pkg: Package, kept: set[int]) -> Counter[str]:
        """The kept textures of a converted package point at his caches (offsets and cache names)."""
        done: Counter[str] = Counter()
        for export, name, cache in cached_textures(pkg, self.groups):
            if export.index not in kept or cache not in self.tfc:
                continue
            if self.cache:
                name = self.cache
                name_idx = pkg.add_names([name])[0]
            else:
                name_idx = next((i for i, n in enumerate(pkg.names) if n.text == name), None)
            if name_idx is None:
                done[f"cache name not in the package's table, left for inlining: {name}"] += 1
                continue
            for header, flags, size, offset in _mips(pkg, export):
                if flags & UNUSED or not flags & SEPARATE_FILE:
                    continue
                struct.pack_into("<i", pkg.buf, header + 12, self.at[(name, cache, offset, size)])
            tags, _end = pkg.tagged_properties(export)
            tag = next((t for t in tags if t.name == "TextureFileCacheName"), None)
            if tag is not None:
                struct.pack_into("<ii", pkg.buf, tag.value_pos, name_idx, 0)
            done[f"textures in his cache {name}"] += 1
        return done

    def names(self) -> list[str]:
        return sorted(self.blocks)

    def write(self, name: str, out: Path) -> int:
        """His cache `name`, its blocks copied from TPS's caches in the plan's order. Returns its size."""
        files = {}
        try:
            with out.open("wb") as dst:
                for cache, offset, size in self.blocks.get(name, []):
                    src = files.get(cache) or files.setdefault(cache, self.tfc[cache].open("rb"))
                    src.seek(offset)
                    raw = src.read(size)
                    if len(raw) != size:
                        raise ValueError(f"short read in {cache}.tfc at {offset}")
                    dst.write(raw)
        finally:
            for f in files.values():
                f.close()
        return out.stat().st_size
