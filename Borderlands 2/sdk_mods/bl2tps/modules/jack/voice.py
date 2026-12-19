"""Jack's other voice: Handsome Jack, in the Doppelganger's head.

Two of his lines are spoken by Handsome Jack rather than by the Doppelganger: Inspire's "words of Greatness"
(`VOBD_Gen_Start_Inspiration`) and the disappointment when he bleeds out (`VOBD_Gen_React_Disappointment`). In his
player dialog group their talk acts name `GD_Dialog_NPC.Names.DialogName_Jack` as the speaker, said by the
instigator - the player's own body. BL2's dialog never let his body say a line under another speaker's name tag:
both were silent while his other 50 lines played (measured 2026-10-30, triggering each event on his body). Under his
own name tag (`DialogName_PL_Doppel`) both play, in Handsome Jack's recorded voice: the sound is the line's own
AkEvent, only the speaker named for it changes.
"""

from __future__ import annotations

import unrealsdk

GROUP = "GD_Quince_Dialog_Player.VOBD_Player_Doppel.DialogGroup_PL_Doppel"


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] Jack's voice: {msg}")


def own_lines() -> bool:
    """His body speaks every line of his dialog group that it is the talker of (idempotent; nothing to do until his
    dialog package is loaded). Returns True: there is nothing to wait for."""
    try:
        group = unrealsdk.find_object("GearboxDialogGroup", GROUP)
    except ValueError:
        return True
    own = group.NameTags[0] if len(group.NameTags) else None
    if own is None:
        return True
    acts = list(group.TalkActs)
    changed = 0
    for act in acts:
        if not act.bInstigatorTalker or act.TalkerVariable is not None:
            continue
        for talk in act.TalkData:
            if talk.NameTag is not None and talk.NameTag != own:
                talk.NameTag = own
                changed += 1
    if changed:
        group.TalkActs = acts
        _log(f"{changed} line(s) said by his own body")
    return True
