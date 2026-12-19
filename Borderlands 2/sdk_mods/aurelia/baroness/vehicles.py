"""Her seat animations in BL2's vehicles (M2; RESEARCH.md §6.19, §6.34).

BL2 (like TPS) picks a rider's seat animations in native code (`WillowVehicle.AddCrewAnimSetToOccupant`): first the
rider's body class (`DLCVehicleAnimSetMappings`: a vehicle archetype's name -> one AnimSet), then the vehicle's
`CrewAnimSetLookupTable` (by the rider's pawn archetype name, or a None wildcard). Each seat then plays its animations
by name from the sets the rider's mesh holds. Her converted body maps TPS's vehicles (Moon Buggy, Stingray), so in BL2's
Runner, Technical and Sandskiff she had none and stood upright in the seat; the Fan Boat and the turrets fell back to
wildcard rows (Axton's boat set, the bandits' turret sets).

So her body gets rows for BL2's vehicles:
- **Runner and Bandit Technical:** her Moon Buggy set. TPS built the Moon Buggy from the Runner, so its driver and
  gunner names are BL2's, and its poses fit the Runner's seats as they are: she drives sitting low with her hands on
  the wheel, and rides the turret the way she does in TPS, sitting on the ring's rim (checked in game 2026-10-03).
  The Technical has the same names; its driver's seat fits too, but its turret is one to stand in, lower than the
  Runner's, so there she is moved down onto its rim (`SEAT_OFFSETS`). The Technical's bed riders fight with their own
  guns and have no seat pose; only their climbing in and out has no Moon Buggy animation.
- **Sandskiff and Fan Boat (hover):** Maya's set for that vehicle when it's loaded (it comes with the vehicle's own
  package, and covers every seat), else her Stingray set (a hover bike; only its driver idle shares BL2's names).
- **Turrets and the cannon:** the vehicles' own wildcard rows (the bandits' sets) already fit her 27 bones.

**When.** Her body definition doesn't live through a map change: nothing holds it while the next map loads, and it
comes back fresh from her package when her pawn is spawned, after the map has started (measured 2026-10-03: at
`NotifyMatchStarted` there is no such object yet). Rows written at the setup or at map start were therefore never
there in play (0.1.0 to 0.3.2: she stood in every car). They are written when they are needed instead: script calls
the native lookup at every sit and every few seconds of riding, and a hook before it gives the rider's own body its
rows if it lacks them.

**The turrets' view.** On a rim she sits higher than BL2's own gunners, and BL2's Runner turret camera is half as
far back as the Moon Buggy's (300 against 600): her head covered the crosshair. While the player's own Aurelia mans
such a turret, its camera takes other numbers (`SEAT_CAMERAS`: the Moon Buggy's on the Runner, 25 higher on the
saw-blade Technical), and gets BL2's back when she leaves the seat.

Copies of her sequences under BL2's names would cover every seat with her own animations, but a sequence made from a
template lacks the codec pointers loading sets up: the game crashed at exit, twice, with them in memory (2026-10-02).
"""

from __future__ import annotations

import copy
from typing import Any

import unrealsdk
from mods_base import get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from ..core import maps

ANIMS = "Crocus_Anim_Baroness"
MOONBUGGY = f"{ANIMS}.Anim_Baroness_Moonbuggy"
STINGRAY = f"{ANIMS}.Anim_Baroness_Stingray"
BODY = "Crocus_Baroness_Streaming.BodyClass_Baroness"
BODY_NAME = BODY.rsplit(".", 1)[1]

# BL2's player vehicles by archetype name (Krieg's body lists them all) -> the sets to try, in order.
VEHICLES: dict[str, tuple[str, ...]] = {
    "Vehicle_LightRunnerMG": (MOONBUGGY,), "Vehicle_RocketRunner": (MOONBUGGY,),
    "Vehicle_SawBladeTechnical": (MOONBUGGY,), "Vehicle_CatapultTechnical": (MOONBUGGY,),
    **dict.fromkeys(("Vehicle_HarpoonHovercraft", "Vehicle_RocketHovercraft", "Vehicle_SawBladeHovercraft",
                     "Pawn_Orchid_BrokenHovercraft"), ("Char_Orchid_Siren.Orchid_Anim_Siren", STINGRAY)),
    **dict.fromkeys(("Vehicle_CorrosiveFanBoat", "Vehicle_IncendiaryFanBoat", "Vehicle_ShockFanBoat"),
                    ("Sage_Anim_Siren.FanBoat_Siren", STINGRAY)),
}

# Where a Moon Buggy pose needs moving to fit BL2's seat: vehicle archetype -> seat index -> (forward, right, up)
# from the seat's anchor, in the seat's own frame. The Technical's turret: its grips are 57 lower from the anchor
# than the Runner's and 3 further forward (the two meshes' `TurretGunnerLeftHand` sockets), so that puts her on its
# ring as she sits on the Runner's (unmoved she sat in the air above it); 8 to her left clears the ring's back plate.
TURRET_RIM = (3.0, -8.0, -57.0)
SEAT_OFFSETS: dict[str, dict[int, tuple[float, float, float]]] = {
    "Vehicle_SawBladeTechnical": {1: TURRET_RIM}, "Vehicle_CatapultTechnical": {1: TURRET_RIM},
}

# The view from a seat where her pose needs another: vehicle archetype -> seat index -> the seat's camera
# definition's values. The Runner's turret: TPS's `GD_MoonBuggy_Streaming.CameraDefs.Camera_GunnerSeat` (BL2's own
# has BaseCameraPosition (75, 0, 100) and CameraOffset -300). The saw-blade Technical's: BL2's own (0, 0, 75) raised
# by what her head is above a standing gunner's there (24); the catapult's camera looks past her from the side.
MOONBUGGY_GUNNER_VIEW: dict[str, Any] = {"BaseCameraPosition": (75.0, 0.0, 125.0), "CameraOffset": -600.0}
SEAT_CAMERAS: dict[str, dict[int, dict[str, Any]]] = {
    "Vehicle_LightRunnerMG": {1: MOONBUGGY_GUNNER_VIEW}, "Vehicle_RocketRunner": {1: MOONBUGGY_GUNNER_VIEW},
    "Vehicle_SawBladeTechnical": {1: {"BaseCameraPosition": (0.0, 0.0, 100.0)}},
}

_said: set[str] = set()
_view: list[tuple[WeakPointer, str, Any]] = []      # camera definitions' own values, while hers are in: (it, field, value)
_viewer: list[WeakPointer] = []                     # the pawn they were changed for


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] vehicles: {msg}")


def _once(key: str, msg: str) -> None:
    if key not in _said:
        _said.add(key)
        _log(msg)


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _set_for(vehicle: str) -> UObject | None:
    """The first of a vehicle's sets that is loaded."""
    return next((s for s in (_find("AnimSet", path) for path in VEHICLES[vehicle]) if s is not None), None)


def apply(body: UObject | None = None) -> int:
    """Her rows for BL2's vehicles on her body definition (the one in memory, or the rider's own), with whichever
    sets are loaded now. Idempotent: rows that are already right are left alone."""
    if body is None:
        body = _find("BodyClassDefinition", BODY)
    if body is None:
        return 0
    wanted = {vehicle: anim_set for vehicle in VEHICLES if (anim_set := _set_for(vehicle)) is not None}
    have = {str(r.VehicleArchetypeName): r.AnimSet for r in body.DLCVehicleAnimSetMappings}
    if all(have.get(vehicle) == anim_set for vehicle, anim_set in wanted.items()):
        return len(wanted)
    # copies: struct elements read from an array point into it (assigning such a list back corrupts arrays inside them)
    rows = [copy.copy(r) for r in body.DLCVehicleAnimSetMappings if str(r.VehicleArchetypeName) not in VEHICLES]
    rows += [unrealsdk.make_struct("VehicleCrewMappingStruct", VehicleArchetypeName=vehicle, AnimSet=anim_set)
             for vehicle, anim_set in wanted.items()]
    body.DLCVehicleAnimSetMappings = rows
    _once("mapped", f"{len(wanted)} of BL2's {len(VEHICLES)} player vehicles mapped")
    return len(wanted)


def _her_body(pawn: UObject | None) -> UObject | None:
    """The rider's body definition if she is an Aurelia (any player's: they share the one object)."""
    body = getattr(pawn, "BodyClass", None) if pawn is not None else None
    return body if body is not None and body.Name == BODY_NAME else None


def _archetype(vehicle: UObject) -> str:
    arch = vehicle.ObjectArchetype
    return str(arch.Name) if arch is not None else ""


def _is_own(pawn: UObject) -> bool:
    """Whether this rider is the player at this machine (the view is theirs alone). While she is being seated her
    controller still holds her; once seated it holds what she rides (the vehicle, or a seat's own pawn)."""
    pc = get_pc(possibly_loading=True)
    if pc is None:
        return False
    seat = pawn.DrivenVehicle
    return pawn.Controller == pc or (seat is not None and seat.Controller == pc)


def restore_view() -> None:
    """BL2's own values back on the camera definitions hers were put on."""
    while _view:
        ref, field, value = _view.pop()
        camera = ref()
        if camera is not None:
            setattr(camera, field, value)
    _viewer.clear()


def _her_view(pawn: UObject, vehicle: UObject, seat: int) -> None:
    """The seat's camera for the player's own Aurelia: hers where her pose needs another (`SEAT_CAMERAS`)."""
    restore_view()
    values = SEAT_CAMERAS.get(_archetype(vehicle), {}).get(seat)
    definition = vehicle.GetSeatDefinition(seat) if values else None
    camera = definition.CameraDef if definition is not None else None
    if camera is None:
        return
    for field, value in values.items():
        now = getattr(camera, field)
        if isinstance(value, tuple):
            _view.append((WeakPointer(camera), field, unrealsdk.make_struct("Vector", X=now.X, Y=now.Y, Z=now.Z)))
            setattr(camera, field, unrealsdk.make_struct("Vector", X=value[0], Y=value[1], Z=value[2]))
        else:
            _view.append((WeakPointer(camera), field, now))
            setattr(camera, field, value)
    _viewer.append(WeakPointer(pawn))


@hook("WillowGame.WillowVehicle:AddCrewAnimSetToOccupant", Type.PRE)
def _before_lookup(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """The game is about to look a rider's seat animations up (at every sit, and every few seconds of riding): if
    she is an Aurelia in one of BL2's vehicles, her body gets its row first when it lacks it or a better set has
    been loaded since."""
    try:
        body = _her_body(args.WillowP)
        vehicle = _archetype(obj) if body is not None else ""
        if vehicle not in VEHICLES:
            return
        anim_set = _set_for(vehicle)
        if anim_set is None or any(str(r.VehicleArchetypeName) == vehicle and r.AnimSet == anim_set
                                   for r in body.DLCVehicleAnimSetMappings):
            return
        apply(body)
    except Exception as ex:  # noqa: BLE001 - looks only; never let it break a ride
        _once("row-error", f"seat animations not mapped: {type(ex).__name__}: {ex}")


@hook("WillowGame.WillowVehicle:SitDriver", Type.POST)
def _seated(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A rider has just been attached to a seat's anchor: where her Moon Buggy pose doesn't fit that seat, she is
    moved (`SEAT_OFFSETS`; the game sets her place afresh at every sit, so there is nothing to undo), and the
    player's own Aurelia gets the seat's view (`SEAT_CAMERAS`)."""
    try:
        pawn = args.WillowP
        if _her_body(pawn) is None or pawn.Base != obj:
            return
        seat = int(args.SeatIndex)
        offset = SEAT_OFFSETS.get(_archetype(obj), {}).get(seat)
        if offset is not None:
            at = pawn.RelativeLocation
            pawn.SetRelativeLocation(unrealsdk.make_struct("Vector", X=at.X + offset[0], Y=at.Y + offset[1],
                                                           Z=at.Z + offset[2]))
        if _is_own(pawn):
            _her_view(pawn, obj, seat)
    except Exception as ex:  # noqa: BLE001 - looks only; never let it break a ride
        _once("seat-error", f"seat not adjusted: {type(ex).__name__}: {ex}")


@hook("Engine.Pawn:StopDriving", Type.POST)
def _unseated(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A rider has left a seat (for the ground or for another seat): if the view was changed for her, it goes back."""
    try:
        if _viewer and _viewer[0]() == obj:
            restore_view()
    except Exception as ex:  # noqa: BLE001 - looks only; never let it break a ride
        _once("view-error", f"seat view not put back: {type(ex).__name__}: {ex}")


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _on_new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """A new map: a view changed in the last one (she rode into the next map) goes back, if its definition lived."""
    try:
        restore_view()
    except Exception as ex:  # noqa: BLE001 - looks only; never let it break a map load
        _once("view-error", f"seat view not put back: {type(ex).__name__}: {ex}")


HOOKS = (_before_lookup, _seated, _unseated, _on_new_map)
