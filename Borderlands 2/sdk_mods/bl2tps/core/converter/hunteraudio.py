"""The TPS hunters' sounds and voices, built from the player's TPS into our DLC folder (core/audio.py plays them).

When a character's package loads as the player's pawn data, BL2 loads his banks by name: `<file>_SFX` from the
language-free pack and `<file>_Voice` from the game language's pack, `Audio_Banks_<DLCName>.pck` of a DLC whose package
definition exists when the startup DLC install finishes (Aurelia's measurements, modules/baroness/audio.py). Our
hunters' packages keep their TPS names, so their banks already carry the right names. Where TPS keeps them (measured
2026-10-18):
- Wilhelm, Nisha, Athena, Claptrap: in TPS's own packs, `WillowGame/CookedPCConsole/Audio/Audio_Banks.pck` (282 MB:
  every character and enemy) and per language `Audio/<Language>/Audio_Banks.pck`; the longer sounds are streamed
  from `Audio/Audio_Streaming.pck` (259 MB) and the voice lines from `Audio/<Language>/Audio_Streaming.pck` (538 MB).
  Only his two banks and the files they stream are taken, read file by file: the build runs in the game's 32-bit
  process;
- Jack: his DLC's own packs (`DLC/Quince/Compat/Audio/Audio_*_quince.pck`), taken whole.
Into `DLC/BL2TPS/Compat/Audio/[<Language>/]Audio_{Banks,Streaming}_<dlc>.pck`, `<dlc>` his DLCName. TPS's Init bank
is never carried: BL2's goes in the language-free bank pack (a pack without one hung the game, Aurelia 2026-10-01).
A bank that names a bus BL2's Init doesn't have isn't loaded at all (every event of it then gets playing id 0:
Claptrap's two banks and Jack's effects, 2026-10-18), so each TPS-only bus a bank names is pointed at its nearest
parent in TPS's Init that BL2 has (bus_map; the rule gives Aurelia's two remaps, audiobuild.BUS_REMAP, too).
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from pathlib import Path
from typing import Any

FOLDER = "BL2TPS"
COMPAT = Path("DLC") / FOLDER / "Compat"
TPS_AUDIO = Path("WillowGame/CookedPCConsole/Audio")
SOUND = 2                                   # HIRC object type: a sound


VERSION = "4"                               # in every target's code stamp: raise it when this file's output changes


def _engine() -> tuple[Any, Any]:
    from .build import engine  # noqa: PLC0415

    return engine("audiobuild", "wwise")


# TPS's shared sounds a hunter's files name (their AkEvents are in TPS's Startup.upk, their Wwise events in its
# Startup_SFX bank; BL2 has neither): every hunter's slam, air boost and vacuum, and each one's own in his build's
# SOUNDS (measured 2026-10-18, dev/missing_imports.py). Their Wwise events and all they play are merged into his
# effects bank (wwise.merge_events), and core/hunter.py makes the AkEvents before his package loads.
SHARED_SOUNDS = (
    "Ake_Cork_FX_Global.AirBoost.Ak_Play_Cork_FX_AirBoost_Boost",
    "Ake_Cork_FX_Global.AirBoost.Ak_Play_Cork_FX_AirBoost_End",
    "Ake_Cork_FX_Global.Ak_Play_Cork_FX_Vacumn_Extinguish",
    "Ake_Cork_FX_Global.Slam.Ak_Play_Cork_FX_Slam",
    "Ake_Cork_FX_Global.Slam.Ak_Play_Cork_FX_Slam_Corrosive",
    "Ake_Cork_FX_Global.Slam.Ak_Play_Cork_FX_Slam_Fart",
    "Ake_Cork_FX_Global.Slam.Ak_Play_Cork_FX_Slam_Ice",
    "Ake_Cork_FX_Global.Slam.Ak_Play_Cork_FX_Slam_Incendiary",
    "Ake_Cork_FX_Global.Slam.Ak_Play_Cork_FX_Slam_Shock",
    # TPS's cryo explosion, its three tiers (TPS's Explosion_IceMaster): modules/cryo/explosions.py puts them on cryo's
    # explosions, which played BL2's shock explosion sound before (the user, 2026-10-24)
    "Ake_Cork_Exp_Elemental.Cork_Exp_Ice.Ak_Play_Cork_Exp_Elemental_Ice_SM",
    "Ake_Cork_Exp_Elemental.Cork_Exp_Ice.Ak_Play_Cork_Exp_Elemental_Ice_MED",
    "Ake_Cork_Exp_Elemental.Cork_Exp_Ice.Ak_Play_Cork_Exp_Elemental_Ice_LG",
)
STARTUP_BANK = "Startup_SFX"
STARTUP_VOICE = "Startup_Voice"             # per language: TPS's player lines it keeps in Startup (Claptrap's)
_startup_events: dict[tuple[str, tuple[str, ...]], list[str]] = {}


def startup_events(tps: Path, groups: tuple[str, ...]) -> list[str]:
    """The AkEvents TPS's Startup.upk keeps in these groups (`Ake_Cork_VOBD.Cork_VOBD_PL_Prototype`: Claptrap's own
    lines), by path: only its tables are read."""
    key = (str(tps), groups)
    if key not in _startup_events:
        from .build import engine  # noqa: PLC0415

        (findexport,) = engine("findexport")
        pkg = findexport.PartialPackage.open(tps / "WillowGame" / "CookedPCConsole" / "Startup.upk")
        prefixes = tuple(f"{g}." for g in groups)
        _startup_events[key] = sorted(path for path in (pkg.path_of(e.index) for e in pkg.exports)
                                      if path.startswith(prefixes))
    return _startup_events[key]


def merge_voice(bank: bytes, lang_banks: Path, tps: Path, groups: tuple[str, ...]) -> tuple[bytes, str]:
    """His voice bank with the lines of these Startup groups merged in from TPS's Startup_Voice of that language, their
    streamed media staying in TPS's streaming pack (make_lines takes what the merged bank streams)."""
    _audiobuild, wwise = _engine()
    if not groups:
        return bank, ""
    source = wwise.read_bank(lang_banks, wwise.fnv1(STARTUP_VOICE))
    if source is None:
        return bank, f", his Startup lines left out (no {STARTUP_VOICE} bank)"
    have = {oid for kind, oid, _s, _n in wwise.hirc_objects(bank) if kind == wwise.EVENT}
    theirs = {oid for kind, oid, _s, _n in wwise.hirc_objects(source.data) if kind == wwise.EVENT}
    ids = [wwise.fnv1(wwise_name(path)) for path in startup_events(tps, groups)]
    wanted = [i for i in dict.fromkeys(ids) if i in theirs and i not in have]
    streamed: set[int] = set()
    try:
        bank, objects, media = wwise.merge_events(bank, source.data, wanted, streamed=streamed)
    except (wwise.MergeError, struct.error, IndexError) as ex:
        return bank, f", his Startup lines left out ({type(ex).__name__}: {ex})"
    return bank, f", {len(wanted)} of his Startup lines merged ({objects} objects, {len(streamed)} streamed)"


def wwise_name(path: str) -> str:
    """An AkEvent's Wwise event name: its object name without the "Ak_" (Ak_Play_Cork_FX_Slam: Play_Cork_FX_Slam)."""
    return path.rsplit(".", 1)[-1].removeprefix("Ak_")


def merge_sounds(bank: bytes, tps: Path, sounds: tuple[str, ...]) -> tuple[bytes, str]:
    """His effects bank with these shared sounds merged in from TPS's Startup_SFX (any his bank has already, or that
    can't be merged, left out: the note says which)."""
    _audiobuild, wwise = _engine()
    if not sounds:
        return bank, ""
    source = wwise.read_bank(tps / TPS_AUDIO / "Audio_Banks.pck", wwise.fnv1(STARTUP_BANK))
    if source is None:
        return bank, f", TPS's shared sounds left out (no {STARTUP_BANK} bank)"
    have = {oid for kind, oid, _s, _n in wwise.hirc_objects(bank) if kind == wwise.EVENT}
    theirs = {oid for kind, oid, _s, _n in wwise.hirc_objects(source.data) if kind == wwise.EVENT}
    ids = [wwise.fnv1(wwise_name(path)) for path in sounds]
    wanted = [i for i in dict.fromkeys(ids) if i in theirs and i not in have]
    missing = [wwise_name(p) for p, i in zip(sounds, ids) if i not in theirs]
    try:
        bank, objects, media = wwise.merge_events(bank, source.data, wanted)
    except (wwise.MergeError, struct.error, IndexError) as ex:
        return bank, f", TPS's shared sounds left out ({type(ex).__name__}: {ex})"
    return bank, (f", {len(wanted)} shared sounds merged ({objects} objects, {media} sounds)"
                  + (f", not in {STARTUP_BANK}: {missing}" if missing else ""))


_bus_maps: dict[tuple[str, str], dict[int, int]] = {}
BUS = 8                                     # HIRC object type: a bus; its body is its id, then its parent bus's


def bus_map(bl2: Path, tps: Path) -> dict[int, int]:
    """Each bus of TPS's Init that BL2's lacks -> its nearest parent that BL2's has."""
    key = (str(bl2), str(tps))
    if key not in _bus_maps:
        audiobuild, wwise = _engine()
        theirs = wwise.read_bank(tps / TPS_AUDIO / "Audio_Banks.pck", audiobuild.INIT)
        if theirs is None:
            _bus_maps[key] = dict(audiobuild.BUS_REMAP)
            return _bus_maps[key]
        ours = {oid for kind, oid, _s, _n in wwise.hirc_objects(audiobuild.bl2_init(bl2).data) if kind == BUS}
        parents = {oid: struct.unpack_from("<I", theirs.data, start + 4)[0]
                   for kind, oid, start, _n in wwise.hirc_objects(theirs.data) if kind == BUS}
        out = dict(audiobuild.BUS_REMAP)
        for bus in parents:
            up, seen = bus, set()
            while up not in ours and up in parents and up not in seen:
                seen.add(up)
                up = parents[up]
            if bus not in ours and up in ours:
                out[bus] = up
        _bus_maps[key] = out
    return _bus_maps[key]


def streamed_media(bank: bytes) -> set[int]:
    """The media ids a bank's sounds stream (their lines live in a streaming pack, not in the bank)."""
    _audiobuild, wwise = _engine()
    out = set()
    for kind, _id, start, _size in wwise.hirc_objects(bank):
        if kind == SOUND and struct.unpack_from("<I", bank, start + wwise._SOUND_STREAM)[0] != 0:
            out.add(struct.unpack_from("<I", bank, start + wwise._SOUND_MEDIA)[0])
    return out


def _header(path: Path) -> tuple[int, bytes]:
    """A pack's version and language map, without reading the rest."""
    _audiobuild, wwise = _engine()
    with wwise.open_shared(path) as f:
        head = f.read(28)
        _hdr, version, lang_sz = struct.unpack_from("<3I", head, 4)
        return version, f.read(lang_sz)


def read_streams(path: Path, ids: set[int]) -> list[Any]:
    """These streamed files of a pack, read one by one (TPS's English one is 538 MB)."""
    _audiobuild, wwise = _engine()
    out = []
    with wwise.open_shared(path) as f:
        head = f.read(28)
        _hdr, _version, lang_sz, banks_sz, streams_sz, _ext = struct.unpack_from("<6I", head, 4)
        f.seek(28 + lang_sz + banks_sz)
        table = f.read(streams_sz)
        for i in range(struct.unpack_from("<I", table, 0)[0]):
            fid, block, size, start, lang = struct.unpack_from("<5I", table, 4 + 20 * i)
            if fid in ids:
                f.seek(start * block)
                out.append(wwise.Entry(fid, block, lang, f.read(size)))
    return sorted(out, key=lambda e: e.id)


def _pack(path: Path, version: int, lang_map: bytes, banks: list[Any], streams: list[Any]) -> None:
    _audiobuild, wwise = _engine()
    pck = wwise.Pck(version, lang_map)
    pck.banks = sorted(banks, key=lambda e: e.id)               # Wwise looks files up by binary search
    pck.streams = sorted(streams, key=lambda e: e.id)
    wwise.write_pck(pck, path)


def base_targets(key: str, dlc: str, character_file: str, recipe: str, sounds: tuple[str, ...] = (),
                 voice_groups: tuple[str, ...] = ()) -> Callable[[Path, Path], list[Any]]:
    """A TPS base-game hunter's banks (`character_file`: his streaming package's file name, without `.upk`), with
    `sounds` (TPS's shared ones he names) merged into his effects bank and the lines of `voice_groups` (his own
    lines TPS keeps in Startup, merge_voice) into his voice bank."""
    from .build import Target  # noqa: PLC0415

    def targets(bl2: Path, tps: Path) -> list[Any]:
        audiobuild, wwise = _engine()
        audio = tps / TPS_AUDIO
        banks_pck = audio / "Audio_Banks.pck"
        if not banks_pck.is_file():
            return []
        out = []
        sfx_id = wwise.fnv1(f"{character_file}_SFX")
        voice_id = wwise.fnv1(f"{character_file}_Voice")

        def make_sfx(tmp: Path) -> str:
            sfx = wwise.read_bank(banks_pck, sfx_id)
            if sfx is None:
                return "no effects bank of his in TPS's pack"
            sfx.data, merged = merge_sounds(sfx.data, tps, sounds)
            sfx.data, remapped = wwise.replace_ids(sfx.data, bus_map(bl2, tps))
            init = audiobuild.bl2_init(bl2)
            version, lang_map = _header(banks_pck)
            _pack(tmp, version, lang_map, [sfx, wwise.Entry(init.id, init.block, sfx.lang, init.data)], [])
            return (f"his effects bank ({len(sfx.data)} bytes, {remapped} bus reference(s) remapped{merged}) and "
                    "BL2's Init")

        streams_pck = audio / "Audio_Streaming.pck"

        def make_sfx_streams(tmp: Path) -> str:
            sfx = wwise.read_bank(banks_pck, sfx_id)
            wanted = streamed_media(sfx.data) if sfx is not None else set()
            files = read_streams(streams_pck, wanted) if wanted else []
            version, lang_map = _header(streams_pck)
            _pack(tmp, version, lang_map, [], files)
            return f"{len(files)} of his {len(wanted)} streamed effects"

        out.append(Target((COMPAT / "Audio" / f"Audio_Banks_{dlc}.pck").as_posix(), recipe, [banks_pck],
                          make_sfx, code_extra=f"{key}|audio|sfx|{VERSION}|{'|'.join(sounds)}"))
        if streams_pck.is_file():
            out.append(Target((COMPAT / "Audio" / f"Audio_Streaming_{dlc}.pck").as_posix(), recipe,
                              [banks_pck, streams_pck], make_sfx_streams, code_extra=f"{key}|audio|sfxs|{VERSION}"))
        for lang_dir in sorted(p for p in audio.iterdir() if p.is_dir() and (p / "Audio_Banks.pck").is_file()):
            lang_banks, lang_streams = lang_dir / "Audio_Banks.pck", lang_dir / "Audio_Streaming.pck"

            def his_voice(lang_banks: Path) -> tuple[Any, str]:
                voice = wwise.read_bank(lang_banks, voice_id)
                if voice is None:
                    return None, ""
                voice.data, merged = merge_voice(voice.data, lang_banks, tps, voice_groups)
                voice.data, remapped = wwise.replace_ids(voice.data, bus_map(bl2, tps))
                return voice, f"{remapped} bus reference(s) remapped{merged}"

            def make_voice(tmp: Path, lang_banks: Path = lang_banks) -> str:
                voice, note = his_voice(lang_banks)
                if voice is None:
                    return "no voice bank of his in this language"
                version, lang_map = _header(lang_banks)
                _pack(tmp, version, lang_map, [voice], [])
                return f"his voice bank ({len(voice.data)} bytes, {note})"

            def make_lines(tmp: Path, lang_banks: Path = lang_banks, lang_streams: Path = lang_streams) -> str:
                voice, _note = his_voice(lang_banks)
                wanted = streamed_media(voice.data) if voice is not None else set()
                lines = read_streams(lang_streams, wanted) if wanted and lang_streams.is_file() else []
                version, lang_map = _header(lang_streams if lang_streams.is_file() else lang_banks)
                _pack(tmp, version, lang_map, [], lines)
                return f"{len(lines)} of his {len(wanted)} streamed lines"

            rel = COMPAT / "Audio" / lang_dir.name
            out.append(Target(f"{(rel / f'Audio_Banks_{dlc}.pck').as_posix()}", recipe, [lang_banks], make_voice,
                              code_extra=f"{key}|audio|voice|{VERSION}|{'|'.join(voice_groups)}"))
            sources = [lang_banks] + ([lang_streams] if lang_streams.is_file() else [])
            out.append(Target(f"{(rel / f'Audio_Streaming_{dlc}.pck').as_posix()}", recipe, sources, make_lines,
                              code_extra=f"{key}|audio|lines|{VERSION}|{'|'.join(voice_groups)}"))
        return out
    return targets


def dlc_targets(key: str, dlc: str, source: Path, tps_dlc: str, recipe: str, character_file: str = "",
                sounds: tuple[str, ...] = ()) -> Callable[[Path, Path], list[Any]]:
    """A DLC hunter's packs (Jack's `DLC/Quince/Compat/Audio/Audio_*_quince.pck`), every one his: converted whole
    (Init swapped, buses remapped) and renamed for our folder, `sounds` merged into his effects bank
    (`<character_file>_SFX`)."""
    from .build import Target  # noqa: PLC0415

    def targets(bl2: Path, tps: Path) -> list[Any]:
        audiobuild, wwise = _engine()
        root = tps / source
        out = []
        for src in sorted(root.rglob(f"Audio_*_{tps_dlc}.pck")):
            rel = src.relative_to(root)
            dst = COMPAT / "Audio" / rel.parent / src.name.replace(f"_{tps_dlc}.pck", f"_{dlc}.pck")

            def make(tmp: Path, src: Path = src) -> str:
                """audiobuild.convert_pck's work with the whole bus map: TPS's Init swapped for BL2's."""
                pck = wwise.read_pck(src)
                dropped = [b for b in pck.banks if b.id == audiobuild.INIT]
                pck.banks = [b for b in pck.banks if b.id != audiobuild.INIT]
                remapped, merged = 0, ""
                for bank in pck.banks:
                    if character_file and bank.id == wwise.fnv1(f"{character_file}_SFX"):
                        bank.data, merged = merge_sounds(bank.data, tps, sounds)
                    bank.data, n = wwise.replace_ids(bank.data, bus_map(bl2, tps))
                    remapped += n
                if dropped:
                    init = audiobuild.bl2_init(bl2)
                    pck.banks.append(wwise.Entry(init.id, init.block, dropped[0].lang, init.data))
                pck.banks.sort(key=lambda e: e.id)
                wwise.write_pck(pck, tmp)
                return (f"{len(pck.banks)} banks, {len(pck.streams)} streamed files, {remapped} bus reference(s) "
                        f"remapped" + (", TPS's Init swapped for BL2's" if dropped else "") + merged)

            out.append(Target(dst.as_posix(), recipe, [src], make,
                              code_extra=f"{key}|audio|dlc|{VERSION}|{'|'.join(sounds)}"))
        return out
    return targets


def folder_configs(entries: Callable[[], list[tuple[int, int]]], recipe: str) -> Callable[[Path, Path], list[Any]]:
    """Our folder's two configs (dlcfolder: what they say): its contver.bin, copied from Gaige's with our name, and
    Config/WillowDlc.ini naming each enabled hunter's package id."""
    from .build import Target  # noqa: PLC0415

    def targets(bl2: Path, _tps: Path) -> list[Any]:
        from .build import engine  # noqa: PLC0415

        (dlcfolder,) = engine("dlcfolder")

        template = bl2 / "DLC" / "Tulip" / "Compat" / "contver.bin"

        def make_contver(tmp: Path) -> str:
            _name, version, guid = dlcfolder.read_contver(template)
            tmp.write_bytes(dlcfolder.contver(FOLDER.lower(), version, guid))
            return "contver.bin from Gaige's"

        listed = sorted(entries())          # the same file whatever order the hunters' modules were imported in

        def make_ini(tmp: Path) -> str:
            lines = ["[DlcInstalledContent]"] + [f"+PackageId={pid}\r\n.LicSet={lic}" for pid, lic in listed]
            tmp.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))
            return f"{len(listed)} package ids"

        if not template.is_file():
            return []
        ids = "|".join(f"{p}:{lic}" for p, lic in listed)
        return [Target((COMPAT / "contver.bin").as_posix(), recipe, [template], make_contver, code_extra="contver"),
                Target((COMPAT / "Config" / "WillowDlc.ini").as_posix(), recipe, [template], make_ini,
                       code_extra=f"ini|{ids}")]
    return targets
