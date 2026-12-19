"""Build her audio for BL2 from the player's TPS files (M6; RESEARCH.md §6.17).

BL2 and TPS share the Wwise format (AKPK v1, bank v62), so nothing is transcoded. When a seek-free package loads,
the engine loads its banks by name: `<file>_SFX` from `Audio/Audio_Banks_<dlc>.pck` and `<file>_Voice` from the
game language's `Audio/<Language>/Audio_Banks_<dlc>.pck` (Doppelganger's measurements, RESEARCH.md §4.5). Her
converted packages keep their TPS names, so her banks already carry the right names:
- `Crocus_Baroness_Streaming_SF_SFX` (skills, action skill, effects);
- `Crocus_Baroness_Streaming_SF_Voice` (her combat lines; the lines themselves are streamed WEMs);
- `GD_Crocus_Dialog_SF_Voice` (story and side-quest dialog), `Crocus_Startup_SF_Voice` (a stub).

What changes:
- TPS's `Init` bank is swapped for BL2's own in the SFX package (from the player's BL2 install): every BL2 DLC's SFX
  pack carries the game's Init, and a pack without one hung the game when her banks loaded (2026-10-01). It is read
  from the game's own bank pack, or, when that can't be read, from one of the game's DLC packs (`bl2_init`);
- two TPS-only buses her combat-voice bank uses are pointed at their parent buses, which BL2 has (the parents
  are measured from TPS's Init bank);
- TPS's slam sounds (the plain slam's and the cryo slam's) are added to her effects bank. They live in TPS's base
  game, in its Startup bank, not in her pack (`slam_bank`, wwise.merge_events; RESEARCH.md §6.40);
- the packages are renamed for our DLC folder, `Audio_*_aurelia.pck`, with every language TPS ships.

From a shell: python tools/cli.py audiobuild [--tps <TPS dir>] [--out build/audio]   -> <out>/Audio/...
"""

from __future__ import annotations

import struct
import time
from collections.abc import Callable
from pathlib import Path

from wwise import Entry, MergeError, Pck, fnv1, hirc_objects, merge_events, read_bank, read_pck, replace_ids, write_pck

BL2_BANKS = Path("WillowGame/CookedPCConsole/Audio_Banks.pck")
# BL2's DLCs whose sound pack carries the game's Init bank too, in the order they are tried when the game's own pack
# can't be read. Measured on the current Steam build: Tulip's and Orchid's are the base pack's Init byte for byte
# (Tulip's `Compat` folder is on every install, owned or not); the others carry the Init of their own day, 23,372 to
# 23,855 bytes, which the game keeps beside the base one as it is.
INIT_DLCS = ("Tulip", "Orchid", "Sage", "Lilac", "Aster", "Iris", "Flax", "Allium", "Lobelia", "Nasturtium", "Anemone")
INIT_TRIES = (0.0, 0.4, 1.2)          # seconds before each round over the packs: a file held for a moment gets free
SOURCE = "DLC/Crocus/Compat/Audio"
TPS_DLC = "crocus"
DLC = "aurelia"
INIT = fnv1("Init")
# TPS-only bus -> its parent bus in TPS's Init bank, which BL2's Init bank also has (measured 2026-10-01).
BUS_REMAP = {0x2F5CD8A3: 0x09FC13CC, 0x0BA98175: 0x1BCCB565}
# TPS's slam sounds: its base game's bank pack, the bank that holds them, their events, and her bank they go into.
# Their bus and their first/third person switch are BL2's too (measured 2026-10-04: both ids are in BL2's own banks).
TPS_BANKS = Path("WillowGame/CookedPCConsole/Audio/Audio_Banks.pck")
SLAM_BANK = fnv1("Startup_SFX")
SLAM_EVENTS = ("Play_Cork_FX_Slam", "Play_Cork_FX_Slam_Ice")
# TPS's cryo explosion sounds (its Explosion_IceMaster's three tiers), from the same bank: cryo's explosions - grenades,
# rockets, a Maliwan gun's splash, novas - played BL2's shock explosion sound before (the user, 2026-10-24).
ICE_EXPLOSION_EVENTS = ("Play_Cork_Exp_Elemental_Ice_SM", "Play_Cork_Exp_Elemental_Ice_MED",
                        "Play_Cork_Exp_Elemental_Ice_LG")
TPS_EVENTS = SLAM_EVENTS + ICE_EXPLOSION_EVENTS
# The slam's own recordings end in the Oz kit's hiss (the user, 2026-10-04: "a small oxygen filling sound effect
# towards the end"; BL2 has no oxygen). Measured in bl2-test (dev/audiotest.py, six plays): the impact is over by
# 1.0 s, and from 1.1 s to about 2.1 s a sound a fifth as loud goes on. So the event stops what it plays 650 ms in,
# over 400 ms. The cryo slam's own sound is one even shimmer for two seconds, with no such tail: left whole.
SLAM_CUT = {"Play_Cork_FX_Slam": (650, 400)}
HER_EFFECTS = fnv1("Crocus_Baroness_Streaming_SF_SFX")


def sources(tps: Path) -> list[Path]:
    """Her audio packs in the TPS install, every language."""
    return sorted((tps / SOURCE).rglob(f"Audio_*_{TPS_DLC}.pck"))


def output_name(src: Path, tps: Path) -> Path:
    """Where a TPS pack goes, relative to the DLC folder's Compat: Audio/<language>/Audio_*_aurelia.pck."""
    rel = src.relative_to(tps / SOURCE)
    return Path("Audio") / rel.parent / src.name.replace(f"_{TPS_DLC}.pck", f"_{DLC}.pck")


class InitUnavailable(OSError):
    """BL2's Init bank couldn't be read from any of the game's sound packs."""


def init_sources(bl2: Path) -> list[Path]:
    """The packs that hold BL2's Init bank, the game's own first, then its DLCs' that are on this install."""
    out = [bl2 / BL2_BANKS]
    for name in INIT_DLCS:
        out += sorted((bl2 / "DLC" / name).glob(f"*/Audio/Audio_Banks_{name.lower()}.pck"))
    return out


def bl2_init(bl2: Path, tries: tuple[float, ...] = INIT_TRIES, source: list[str] | None = None) -> Entry:
    """BL2's own Init bank, from the player's BL2 install: the base game's bank pack, or, when that can't be read, a
    DLC's (`INIT_DLCS`). Only the bank is read, not the pack (wwise.read_bank). `source` gets the pack it came from.

    The build runs while the game does, and the game has these packs open. It shares them for reading (measured), but
    on a player's machine the base pack's read was refused ("permission error", the 0.3.4 report): both neutral packs
    failed for it, and with them all of her sound. Raises InitUnavailable, saying what each pack answered."""
    answers: dict[str, str] = {}
    for pause in tries:
        time.sleep(pause)
        for path in init_sources(bl2):
            rel = path.relative_to(bl2).as_posix()
            try:
                bank = read_bank(path, INIT)
            except (OSError, ValueError, struct.error) as ex:
                answers[rel] = f"{type(ex).__name__}: {ex.strerror if isinstance(ex, OSError) and ex.strerror else ex}"
                continue
            if bank is not None and bank.data[:4] == b"BKHD":
                if source is not None:
                    source.append(rel)
                return bank
            answers[rel] = "holds no Init bank"
    first = BL2_BANKS.as_posix()
    raise InitUnavailable(f"BL2's Init sound bank can't be read from {first} ({answers.get(first, 'not there')}) "
                          f"nor from {len(answers) - 1} DLC pack(s) "
                          f"({'; '.join(f'{rel}: {why}' for rel, why in answers.items() if rel != first) or 'none found'})")


def slam_bank(tps: Path) -> bytes | None:
    """TPS's bank with its slam sounds, from its base game's bank pack (only that bank is read), or None."""
    pack = tps / TPS_BANKS
    if not pack.is_file():
        return None
    bank = read_bank(pack, SLAM_BANK)
    return bank.data if bank is not None else None


def bank_has(pack: Path, names: tuple[str, ...]) -> bool:
    """Whether her effects bank in this built pack holds these events (a pack built before they were added doesn't,
    and an AkEvent of a bank that lacks it plays nothing at all)."""
    bank = read_bank(pack, HER_EFFECTS)
    if bank is None:
        return False
    ids = {obj[1] for obj in hirc_objects(bank.data) if obj[0] == 4}     # 4: an event
    return all(fnv1(name) in ids for name in names)


def _add_slam(pck: Pck, slam: Callable[[], bytes | None]) -> str:
    """TPS's slam sounds into her effects bank, if this pack holds it. They are an extra: where TPS's bank can't be
    read, or isn't laid out as the merge expects, her pack is written without them (a slam then sounds as BL2's
    explosions do) and the note says why."""
    bank = next((b for b in pck.banks if b.id == HER_EFFECTS), None)
    if bank is None:
        return ""
    try:
        source = slam()
        if source is None:
            return f", TPS's slam sounds left out ({TPS_BANKS.as_posix()} holds no Startup bank)"
        bank.data, objects, media = merge_events(bank.data, source, [fnv1(name) for name in TPS_EVENTS],
                                                 {fnv1(name): cut for name, cut in SLAM_CUT.items()})
    except (OSError, MergeError, struct.error, IndexError) as ex:
        return f", TPS's slam sounds left out ({type(ex).__name__}: {ex})"
    return f", TPS's slam sounds added ({objects} objects, {media} sounds)"


def convert_pck(src: Path, dst: Path, init: Entry | Callable[[], Entry] | None = None,
                slam: Callable[[], bytes | None] | None = None) -> str:
    """One pack: the TPS-only buses pointed at their parents, TPS's Init swapped for BL2's (`init`, or a call that
    gets it: only her language-neutral bank pack carries an Init, so only that one asks), and TPS's slam sounds added
    to her effects bank (`slam`, a call that gets TPS's bank with them).

    Every BL2 DLC's SFX pack carries the game's Init bank next to its own (Tulip's, Lilac's), as TPS's does; a pack
    without one hung the game when it loaded her banks (2026-10-01, a busy loop in native code). So a pack that
    carries TPS's is never written without BL2's. Wwise looks files up by binary search, so the bank table stays
    sorted by id."""
    pck = read_pck(src)
    dropped = [b for b in pck.banks if b.id == INIT]
    pck.banks = [b for b in pck.banks if b.id != INIT]
    remapped = 0
    for bank in pck.banks:
        bank.data, n = replace_ids(bank.data, BUS_REMAP)
        remapped += n
    added = _add_slam(pck, slam) if slam is not None else ""
    if dropped:
        if init is None:
            raise ValueError(f"{src.name} carries TPS's Init bank, and BL2's wasn't given to put in its place")
        entry = init() if callable(init) else init
        pck.banks.append(Entry(entry.id, entry.block, dropped[0].lang, entry.data))
        pck.banks.sort(key=lambda e: e.id)
    write_pck(pck, dst)
    return (f"{len(pck.banks)} banks, {len(pck.streams)} streamed files"
            + (", TPS Init swapped for BL2's" if dropped else "")
            + (f", {remapped} bus reference(s) remapped" if remapped else "") + added)
