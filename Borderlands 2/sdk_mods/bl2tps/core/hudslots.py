"""The skill icons on the HUD: TPS has more places for them than BL2.

A skill that shows an icon while it works (Nisha's High Noon, Athena's Ephodos...) names its place on the HUD
(`SkillDefinition.TrackedSkillHUDSlot`; a tree skill and its _Active/_Effect share one). BL2's HUD has 11 places,
0 to 10: at a higher one, its native sort (`WillowHUDGFxMovie.SortAvailableTrackedSkills`, as the HUD is made again
after a menu closes) stopped the game on an array assertion (Array.h:605). Measured 2026-11-20 in the dev copy:
Nisha in Showdown with High Noon (13) and Jurisdiction (11) working, the inventory opened and closed: the game
stopped every time, at 11 too; at 10 never. A play-tester's "a skill in the green or blue tree crashes the game"
(Athena's Ephodos is 11) and Nisha's crash with One For Each Of Ya were this.

TPS's places above 10 (Nisha 11-14 and 17, Athena's and Wilhelm's 11) are moved into BL2's, from 10 down, one place
per TPS place: two skills that share a place keep sharing it, and the moved ones share with BL2's own (an icon may
sit on another if both work at once: never a stopped game).
"""

from __future__ import annotations

import unrealsdk

TOP = 10                                    # BL2's HUD places: 0..TOP


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] HUD skill icons: {msg}")


def fit() -> bool:
    """Every loaded skill's HUD place within BL2's, per skill package (one hunter's tree)."""
    over: dict[str, dict[int, list[unrealsdk.unreal.UObject]]] = {}
    for skill in unrealsdk.find_all("SkillDefinition", exact=False):
        slot = int(skill.TrackedSkillHUDSlot)
        if slot > TOP:
            package = skill._path_name().split(".", 1)[0]
            over.setdefault(package, {}).setdefault(slot, []).append(skill)
    for package, slots in over.items():
        moved = []
        for n, slot in enumerate(sorted(slots)):
            place = max(TOP - n, 0)
            for skill in slots[slot]:
                skill.TrackedSkillHUDSlot = place
            moved.append(f"{slot}->{place}")
        _log(f"{package}: {', '.join(moved)}")
    return True
