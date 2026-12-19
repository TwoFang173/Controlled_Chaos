"""Nisha's whip: what TPS's body class did that BL2's can't.

TPS's `BodyClass_Lawbringer` names her melee weapon as an animated skeletal mesh (`OverrideMeleeWeaponSkeletalMesh`,
its anim tree and anim set); BL2's body class only takes a static mesh (`MeleeWeaponMesh`), so the converter drops
them: her melee hit, but no whip was seen (a Nexus comment, 2026-11-18). Her melee animations still ask for it at
the right moments: TPS's `PlayerBehavior_ToggleMeleeWeapon` with its override switch (run by core/behaviours.py, which
hands those toggles here: `toggle`). So the whip is attached when they ask: on her first-person arms' melee socket
(`DetonatorSocket`) and her body's `WhipSocket`, each playing TPS's own swing (`Whip_Melee_1st` / `_3rd`) through the
whip's anim tree (`AnimTree_Whip`: one slot), and taken off when they say so (or once the swing is done). Its material
is TPS's (`Mati_NishaWhip`, on BL2's player master), carried by her build.
"""

from __future__ import annotations

import unrealsdk
from unrealsdk.unreal import UObject

from ...core import looks, timers

MESH = "Weap_Co_NishaWhip.Mesh.Skel_NishaWhip"
ANIMS = "Anim_Co_1st_Person.Anim_NishaWhip"
TREE = "GD_Lawbringer_Streaming.WhipAttachment.AnimTree_Whip"
MATERIAL = "Weap_Co_NishaWhip.Material.Mati_NishaWhip"
FIRST_PERSON_SOCKET = "DetonatorSocket"
WORLD_SOCKET = "WhipSocket"
SWING = {True: "Whip_Melee_1st", False: "Whip_Melee_3rd"}     # first person?
SWING_TIME = 1.35                                             # TPS's swings are 1.3 s
CLASS = "CharClass_Lawbringer"
# Only her body class's TPS-native properties named these: kept resident (core/hunter.keep_resident).
KEEP = (MESH, ANIMS, TREE, MATERIAL)

_shown: dict[tuple[int, bool], tuple[UObject, UObject, int]] = {}   # (pawn, first person) -> (parent, whip, ticket)


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] whip: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _slot(comp: UObject) -> UObject | None:
    tree = comp.Animations
    for child in (getattr(tree, "Children", None) or ()):
        node = child.Anim
        if node is not None and hasattr(node, "PlayCustomAnim"):
            return node
    return None


def show(pawn: UObject, first_person: bool) -> bool:
    """The whip in her hand for one swing (see above). True if shown."""
    key = (pawn._get_address(), first_person)
    hide(key)
    mesh, anims, tree = _find("SkeletalMesh", MESH), _find("AnimSet", ANIMS), _find("AnimTree", TREE)
    parent = getattr(pawn, "Arms", None) if first_person else pawn.Mesh
    socket = FIRST_PERSON_SOCKET if first_person else WORLD_SOCKET
    if mesh is None or parent is None or parent.SkeletalMesh is None:
        return False
    if not any(str(s.SocketName) == socket for s in parent.SkeletalMesh.Sockets):
        return False
    comp = unrealsdk.construct_object("SkeletalMeshComponent", pawn, looks.part_name("Whip"))
    if anims is not None:
        comp.AnimSets = [anims]
    if tree is not None:
        comp.SetAnimTreeTemplate(tree)
    comp.SetSkeletalMesh(mesh)
    material = _find("MaterialInstanceConstant", MATERIAL)
    if material is not None:
        comp.SetMaterial(0, material)
    if first_person:
        comp.SetOnlyOwnerSee(True)
    else:                                   # seen as her body is (BL2 shows it to her too in third person)
        comp.SetOwnerNoSee(bool(parent.bOwnerNoSee))
    comp.SetShadowParent(parent)
    if getattr(parent, "LightEnvironment", None) is not None:
        comp.SetLightEnvironment(parent.LightEnvironment)
    parent.AttachComponentToSocket(comp, socket)
    slot = _slot(comp)
    if slot is not None:
        slot.PlayCustomAnim(SWING[first_person], 1.0, 0.05, 0.1, False, True, 0.0, -1.0)
    ticket = timers.after(SWING_TIME, _end, key)
    _shown[key] = (parent, comp, ticket)
    return True


def hide(key: tuple[int, bool]) -> None:
    parent, comp, ticket = _shown.pop(key, (None, None, 0))
    if ticket:
        timers.cancel(ticket)
    if parent is not None and comp is not None:
        try:
            parent.DetachComponent(comp)
        except Exception:  # noqa: BLE001 - gone with her pawn
            pass


def _end(key: tuple[int, bool]) -> None:
    """The swing done: the whip off (its timer has run, nothing to cancel)."""
    parent, comp, _ticket = _shown.pop(key, (None, None, 0))
    if parent is not None and comp is not None:
        try:
            parent.DetachComponent(comp)
        except Exception:  # noqa: BLE001 - gone with her pawn
            pass


def toggle(pawn: UObject, attach: bool, first_person: bool, third_person: bool) -> None:
    """TPS's override-mesh toggle for her (core/behaviours.OVERRIDE_MELEE): the whip on or off."""
    for first, asked in ((True, first_person), (False, third_person)):
        if not asked:
            continue
        key = (pawn._get_address(), first)
        if not attach:
            hide(key)
        elif key not in _shown:
            try:
                show(pawn, first)
            except Exception as ex:  # noqa: BLE001 - a look: never worth her melee
                _log(f"not shown: {type(ex).__name__}: {ex}")


HOOKS = ()
