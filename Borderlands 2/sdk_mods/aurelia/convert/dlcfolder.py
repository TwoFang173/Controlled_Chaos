"""Our DLC/Aurelia/Compat folder's two tiny configs (M6): what they say, for the build to write.

The configs (RESEARCH.md §6.2):
- Config/WillowDlc.ini: `[DlcInstalledContent] +PackageId=31 .LicSet=1`, the section that ties an
  installed folder to a package id and the licence set it grants.
- contver.bin: FString name + uint32 cook version + 16-byte cooked GUID. The stamps are copied from
  the game's own DLC/Tulip/Compat/contver.bin (every BL2 DLC shares the GUID); only the name changes.

The startup scan flags this folder as corrupt (S1, 2026-09-30); src/aurelia/audio.py cleans our entry before the
game installs it, so without the mod the game shows a "Corrupt File" dialog: remove the folder with the mod.
From a shell, `python tools/cli.py dlcfolder <BL2 game root> [--audio build/audio] [--no-config]` writes the folder by
hand (`--audio` also copies tools/audiobuild.py's output into Compat/Audio; `--no-config` writes only the audio, to
test whether the scan leaves a folder without contver.bin alone).
"""

import struct
from pathlib import Path

DLC_NAME = "aurelia"
PACKAGE_ID = 31
LIC_SET = 1

INI = f"[DlcInstalledContent]\r\n+PackageId={PACKAGE_ID}\r\n.LicSet={LIC_SET}\r\n"


def read_contver(path: Path) -> tuple[str, int, bytes]:
    data = path.read_bytes()
    (n,) = struct.unpack_from("<i", data, 0)
    name = data[4 : 4 + n - 1].decode("ascii")
    (version,) = struct.unpack_from("<I", data, 4 + n)
    guid = data[8 + n : 24 + n]
    return name, version, guid


def contver(name: str, version: int, guid: bytes) -> bytes:
    encoded = name.encode("ascii") + b"\0"
    return struct.pack("<i", len(encoded)) + encoded + struct.pack("<I", version) + guid
