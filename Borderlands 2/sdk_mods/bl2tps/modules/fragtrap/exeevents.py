"""VaultHunter.EXE's own show: the sequence of his player-events graph that each action package starts and stops.

TPS keeps it in his body class's player-events graph (`GD_Prototype_Streaming.PlayerEvents_Prototype`, sequence
`VaultHunterExe_Events`): each package raises `CE_<mode>_Start` / `_End` there, and it puts the mode's props on him
(the Clap-in-the-Box bomb, the pirate sail, the hats; instance-data switches), its screen particles (the bomb in his
hand, the four cannons, the rubber screen), its sounds and his lines. The converter cut every TPS player-events graph
(TPS numbers player events differently from BL2 from 23 on, so its numbered reactions would answer the wrong events),
and none of that showed: "Clap-in-the-Box is missing", ".exe doesn't have any of its interface" (Nexus reports).

His graph is kept now (build.py `keep_player_events`); here, before he spawns, every other sequence of it is kept
from starting (Default, Slam, AirBoost, QCS_Analyzer and Fragstacks: numbered events, or what the mod does itself), and
the EXE sequence's own numbered-event entry is switched off. What is left answers the named events only.
"""

from __future__ import annotations

import unrealsdk

GRAPH = "GD_Prototype_Streaming.PlayerEvents_Prototype"
KEEP = "VaultHunterExe_Events"
NUMBERED = "OnPlayerEvent"


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] VaultHunter.EXE events: {msg}")


def prepare() -> bool:
    """Only the EXE sequence of his player-events graph runs (see above). Idempotent; True once done."""
    try:
        events = unrealsdk.find_object("PlayerEventProviderDefinition", GRAPH)
    except ValueError:
        return False                    # an older build: the graph is cut, nothing to do
    bpd = events.BehaviorProviderDefinition
    if bpd is None:
        return False
    sequences = bpd.BehaviorSequences
    off, muted = [], 0
    for seq in sequences:
        name = str(seq.BehaviorSequenceName)
        if name != KEEP:
            if seq.bEnabledOnSpawn:
                seq.bEnabledOnSpawn = False
                off.append(name)
            continue
        for event in seq.EventData2:
            if str(event.UserData.EventName) == NUMBERED and event.UserData.bEnabled:
                data = event.UserData
                data.bEnabled = False
                event.UserData = data
                muted += 1
    bpd.BehaviorSequences = sequences
    _log(f"sequences kept from starting: {off}; numbered events muted in {KEEP}: {muted}")
    return True
