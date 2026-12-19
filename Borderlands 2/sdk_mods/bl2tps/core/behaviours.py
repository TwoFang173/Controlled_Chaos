"""The TPS behaviours several hunters' graphs use, run by core/natives.py (each is a stand-in in his built package).

What each does is read from its name, its TPS settings (the build's natives file) and how the graphs link it
(dev/standin_links.py, 2026-10-18): which properties are inputs and outputs, of what kind, and which output links leave
it. BL2's own functions do the work wherever it has one.
"""

from __future__ import annotations

import math
import random
from typing import Any

import unrealsdk
from mods_base import hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from . import actors, calls, kernel, natives

VAR_ALL_PLAYERS, VAR_INSTANCE_DATA = 6, 8


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] behaviours: {msg}")


# --- helpers -----------------------------------------------------------------------------------------------------------
def pawn_of(thing: UObject | None) -> UObject | None:
    """The pawn behind an actor a graph hands over: itself, or a controller's pawn."""
    if thing is None:
        return None
    pawn = actors.pawn_of(thing)
    if pawn is not None:
        return pawn
    return thing if hasattr(thing, "Controller") else None


def controller_of(thing: UObject | None) -> UObject | None:
    if thing is None:
        return None
    if hasattr(thing, "PlayerReplicationInfo") and hasattr(thing, "Pawn") and not hasattr(thing, "Controller"):
        return thing                            # a controller
    return getattr(thing, "Controller", None)


def where(thing: Any) -> tuple[float, float, float] | None:
    """A place: an actor's location, a Vector struct, or a 3-list. None for nothing (or the zero vector)."""
    if thing is None:
        return None
    if isinstance(thing, (list, tuple)):
        x, y, z = (float(v) for v in thing[:3])
    elif hasattr(thing, "X"):
        x, y, z = float(thing.X), float(thing.Y), float(thing.Z)
    elif hasattr(thing, "Location"):
        loc = thing.Location
        x, y, z = float(loc.X), float(loc.Y), float(loc.Z)
    else:
        return None
    return None if x == y == z == 0.0 else (x, y, z)


def players() -> list[UObject]:
    """The players' pawns that are alive, in the order the game holds them."""
    cls = unrealsdk.find_class("WillowPlayerPawn")
    return [p for p in actors.pawns() if p.Class._inherits(cls) and not p.bDeleteMe and p.Controller is not None]


def hostile(pawn: UObject, to: UObject | None) -> bool:
    if to is None:
        return pawn.Class.Name != "WillowPlayerPawn"
    try:
        return str(getattr(pawn.GetOpinion(to), "name", "")) == "OPINION_Enemy"
    except Exception:  # noqa: BLE001 - no opinion to ask (a dying pawn): not a target
        return False


def enemies_near(center: tuple[float, float, float], radius: float, of: UObject | None,
                 exclude: UObject | None = None) -> list[UObject]:
    """The living enemies of `of` (a pawn) within `radius` of a place."""
    out = []
    for p in actors.live_ai_pawns_within(of, *center, radius):
        if p == exclude or p.GetHealth() <= 0:
            continue
        if hostile(p, of):
            out.append(p)
    return out


def array_of(call: natives.Call, prop: str) -> list[UObject]:
    """The objects of an array input, read from its linked variable: all players, or a list of instance data."""
    for name, kind in call.variables(prop):
        if kind == VAR_ALL_PLAYERS:
            return players()
        if kind == VAR_INSTANCE_DATA:
            for holder in (call.self_object, call.context):
                if holder is None or not hasattr(holder, "GetInstanceData"):
                    continue
                found, data = holder.GetInstanceData(name, [])
                if found:
                    return [d.Object for d in data if d.Object is not None]
    return []


def run_behaviour(behaviour: UObject, call: natives.Call, context: UObject | None) -> None:
    """Run one behaviour on `context`, as the graph would (a list a TPS behaviour holds: ActorList's)."""
    function = behaviour.ApplyBehaviorToContext
    kwargs = dict(ContextObject=context, KernelInfo=call.args.KernelInfo, SelfObject=call.self_object,
                  MyInstigatorObject=call.instigator, OtherEventParticipantObject=call.other,
                  EventData=call.args.EventData)
    calls.script(function, **kwargs)


# --- the behaviours ----------------------------------------------------------------------------------------------------
@natives.handles("OzBehavior_ArrayAt", inputs={"Index": "int", "ContextArray": "raw"},
                 outputs={"AtObject": "object", "Length": "int"})
def _array_at(call: natives.Call) -> int | None:
    """An array's length and the object at an index (the array: all players, or a named list of instance data)."""
    items = array_of(call, "ContextArray")
    index = int(call.get("Index", 0) or 0)
    call.put("Length", len(items))
    call.put("AtObject", items[index] if 0 <= index < len(items) else None)
    return natives.DEFAULT_OUTPUT


@natives.handles("OzBehavior_GetRandomEnemyInRange", inputs={"ExcludeEnemy": "object", "ReferenceLocation": "vector"},
                 outputs={"Target": "object"})
def _random_enemy(call: natives.Call) -> int | None:
    """One enemy at random within `Radius` of a place (the linked one, else the context's), not `ExcludeEnemy`."""
    me = pawn_of(call.instigator) or pawn_of(call.context)
    center = (where(call.get("ReferenceLocation")) if call.linked("ReferenceLocation") else None) or where(call.context)
    found = enemies_near(center, float(call.get("Radius", 1000.0)), me, call.get("ExcludeEnemy")) if center else []
    call.put("Target", random.choice(found) if found else None)
    return natives.DEFAULT_OUTPUT


def is_badass(pawn: UObject) -> bool:
    """A badass: BL2 marks them with a badass balance (its name says so) or the badass rank flag."""
    balance = getattr(pawn, "BalanceDefinitionState", None)
    definition = getattr(balance, "BalanceDefinition", None) if balance is not None else None
    name = definition.Name if definition is not None else pawn.Name
    return "badass" in name.lower() or "ultimatebadass" in name.lower()


def is_boss(pawn: UObject) -> bool:
    try:
        from ..modules.cryo import rules  # noqa: PLC0415 - the curated boss list (BL2 marks few of them itself)
        return bool(rules.is_boss(pawn))
    except Exception:  # noqa: BLE001
        return bool(getattr(pawn, "bIsBoss", False))


@natives.handles("Behavior_EnemyInRange", inputs={"Range": "float"})
def _enemy_in_range(call: natives.Call) -> int | None:
    """Who is within `Range` of the context, as one of four outputs (VaultHunter.EXE's analyzer switches its
    situation skills by them: Weight_EnemyPresent, _BadassPresent, _BossPresent): 0 nobody, 1 an enemy, 2 a badass,
    3 a boss - the strongest present."""
    me = pawn_of(call.context) or pawn_of(call.instigator)
    center = where(me)
    if center is None:
        return 0
    found = enemies_near(center, float(call.get("Range", 1000.0) or 1000.0), me)
    if not found:
        return 0
    if any(is_boss(p) for p in found):
        return 3
    return 2 if any(is_badass(p) for p in found) else 1


@natives.handles("OzBehavior_ActorList", inputs={"SearchLocation": "vector"})
def _actor_list(call: natives.Call) -> int | None:
    """Every actor of `BaseClass` within `SearchRadius` (of the linked place, else the context): each of its
    behaviour lists whose condition holds for that actor is run on it (Saint's buff to players near him)."""
    base = call.settings.get("BaseClass") or "WillowGame.WillowPlayerPawn"
    try:
        cls = unrealsdk.find_class(base.split(".")[-1])
    except ValueError:
        return natives.DEFAULT_OUTPUT
    center = (where(call.get("SearchLocation")) if call.linked("SearchLocation") else None) or where(call.context)
    radius = float(call.settings.get("SearchRadius", 1000.0))
    if center is None:
        return natives.DEFAULT_OUTPUT
    found = [a for a in actors.pawns() if a.Class._inherits(cls) and not a.bDeleteMe
             and math.dist(where(a) or (1e9, 0, 0), center) <= radius]
    for group in call.settings.get("Behaviors") or []:
        condition = call.find("ExpressionEvaluator", group.get("Condition"))
        behaviours = [call.find("BehaviorBase", path) for path in group.get("Behaviors") or []]
        for actor in found:
            if condition is not None and not condition.Evaluate(actor):
                continue
            for behaviour in behaviours:
                if behaviour is not None:
                    run_behaviour(behaviour, call, actor)
    return natives.DEFAULT_OUTPUT


_EFFECT_WORDS = {"STATUS_EFFECT_Shock": ("Shock",), "STATUS_EFFECT_Ignite": ("Burn", "Fire", "Incendiary", "Ignite"),
                 "STATUS_EFFECT_Corrosive": ("Corrosive", "Corrode"), "STATUS_EFFECT_Slag": ("Slag", "Amp"),
                 "STATUS_EFFECT_Freeze": ("Ice", "Cryo", "Freeze")}


@natives.handles("OzBehavior_ForceSpreadStatusEffect", inputs={"Source": "object", "OverrideEventInstigator": "raw"})
def _spread(call: natives.Call) -> int | None:
    """The `Effect` kind of status on `Source` put on the context too, as a spread (Hazmat Containment, Overload)."""
    target, source = pawn_of(call.context), pawn_of(call.get("Source"))
    if target is None or source is None or target == source:
        return natives.DEFAULT_OUTPUT
    words = _EFFECT_WORDS.get(call.settings.get("Effect", ""), ())
    component = source.GetStatusEffectsComponent() if hasattr(source, "GetStatusEffectsComponent") else None
    if component is None:
        return natives.DEFAULT_OUTPUT
    for effect in component.ActiveStatusEffects:
        definition = effect.StatusEffectDefinition
        if definition is not None and any(w.lower() in definition.Name.lower() for w in words):
            instigator = controller_of(call.instigator) or controller_of(effect.InstigatedBy)
            target.GetStatusEffectsComponent().ApplyStatusEffect(
                InstigatedBy=instigator, DamageType=None, StatusEffectDefinition=definition, DamageCauser=None,
                HitRegion=None, bIsFromSpreading=True, SpreadSource=source)
            break
    return natives.DEFAULT_OUTPUT


@natives.handles("OzBehavior_ActivateSkillWithGradeOf")
def _skill_with_grade_of(call: natives.Call) -> int | None:
    """`SkillToActivate` switched on for the context's player at the grade they have in `SkillOfGradeToCopy`."""
    pc = controller_of(call.context) or controller_of(call.instigator)
    skill = call.find("SkillDefinition", call.settings.get("SkillToActivate"))
    graded = call.find("SkillDefinition", call.settings.get("SkillOfGradeToCopy"))
    if pc is None or skill is None or not hasattr(pc, "Behavior_ActivateSkill"):
        return natives.DEFAULT_OUTPUT
    grade = int(pc.GetSkillGradeByDef(graded)) if graded is not None else 1
    if grade <= 0:
        return natives.DEFAULT_OUTPUT
    manager = pc.GetSkillManager()
    if call.settings.get("bNoSkillStacking") and manager.IsSkillActive(pc, skill):
        calls.script(pc.Behavior_DeactivateSkill, skill, False)
    calls.script(pc.Behavior_ActivateSkill, skill, None, grade)
    return natives.DEFAULT_OUTPUT


@natives.handles("OzBehavior_Gib", inputs={"OverrideInstigator": "object"})
def _gib(call: natives.Call) -> int | None:
    """The context's body burst (BL2's own full-body gib), in the name of `OverrideInstigator` if linked."""
    pawn = pawn_of(call.context)
    if pawn is None or not hasattr(pawn, "TryFullBodyGib"):
        return natives.DEFAULT_OUTPUT
    zero = unrealsdk.make_struct("Vector", X=0.0, Y=0.0, Z=0.0)
    instigator = controller_of(call.get("OverrideInstigator")) if call.linked("OverrideInstigator") else None
    pawn.TryFullBodyGib(Damage=float(pawn.GetMaxHealth()), InstigatedBy=instigator or controller_of(call.instigator),
                        DamageType=unrealsdk.find_class("WillowDmgSource_Skill"), DamageTypeDefinition=None,
                        HitLocation=pawn.Location, Momentum=zero)
    return natives.DEFAULT_OUTPUT


@natives.handles("Behavior_Knockback", inputs={"Direction": "vector", "Momentum": "float"})
def _knockback(call: natives.Call) -> int | None:
    """The context pushed: `Momentum` along `Direction` (from the instigator outwards when it isn't linked)."""
    pawn = pawn_of(call.context)
    if pawn is None or not hasattr(pawn, "AddVelocity"):
        return natives.DEFAULT_OUTPUT
    momentum = float(call.get("Momentum", 0.0) or 0.0)
    direction = where(call.get("Direction")) if call.linked("Direction") else None
    if direction is None:
        source, target = where(pawn_of(call.instigator)), where(pawn)
        if source is None or target is None:
            return natives.DEFAULT_OUTPUT
        direction = (target[0] - source[0], target[1] - source[1], max(target[2] - source[2], 0.0) + 100.0)
    length = math.sqrt(sum(d * d for d in direction)) or 1.0
    velocity = unrealsdk.make_struct("Vector", X=direction[0] / length * abs(momentum),
                                     Y=direction[1] / length * abs(momentum), Z=direction[2] / length * abs(momentum))
    pawn.AddVelocity(velocity, pawn.Location, None, None, unrealsdk.make_struct("TraceHitInfo"))
    return natives.DEFAULT_OUTPUT


_EFFECT_WORDS["STATUS_EFFECT_Bleeding"] = ("Bleed",)


@natives.handles("OzBehavior_IsStatusEffectInstigator", inputs={"StatusEffectTarget": "object"})
def _is_status_instigator(call: natives.Call) -> int | None:
    """Output 0 when the context (a player) put a status of `EffectType` on `StatusEffectTarget`, else 1 (You've Got
    Red On You asks it of Athena's bleed before it bursts a body)."""
    target = pawn_of(call.get("StatusEffectTarget"))
    me = controller_of(call.context) or controller_of(call.instigator)
    words = _EFFECT_WORDS.get(call.settings.get("EffectType", ""), ())
    component = target.GetStatusEffectsComponent() if target is not None and hasattr(target, "GetStatusEffectsComponent") else None
    if component is None or me is None:
        return 1
    for effect in component.ActiveStatusEffects:
        definition = effect.StatusEffectDefinition
        if definition is None or (words and not any(w.lower() in definition.Name.lower() for w in words)):
            continue
        # BL2's active status names its instigator EventInstigator (a controller); `InstigatedBy` raised on every
        # ask, so the bleed burst never went off (2026-10-30)
        by = effect.EventInstigator
        if by is not None and (by == me or controller_of(by) == me):
            return 0
    return 1


@natives.handles("OzBehavior_TeleportDoppel", inputs={"TeleportLocation": "vector"})
def _teleport(call: natives.Call) -> int | None:
    """The context (a helper: Wolf) put at `TeleportLocation` - his own way home when he strays from his master."""
    pawn = pawn_of(call.context) or pawn_of(call.self_object)
    place = where(call.get("TeleportLocation"))
    if pawn is None or place is None:
        return natives.DEFAULT_OUTPUT
    pawn.PlayTeleportEffect(True, True)
    pawn.Location = unrealsdk.make_struct("Vector", X=place[0], Y=place[1], Z=place[2])
    pawn.PlayTeleportEffect(False, True)
    return natives.DEFAULT_OUTPUT


@natives.handles("OzBehavior_SetAITarget", inputs={"TargetContext": "object"})
def _set_ai_target(call: natives.Call) -> int | None:
    """The graph's AI (its self: a Digi-Jack) told to target `TargetContext`, by its own AI component."""
    ai = pawn_of(call.self_object) or pawn_of(call.context)
    target = call.get("TargetContext")
    component = getattr(getattr(ai, "Controller", None), "AIComponent", None)
    if component is not None and target is not None:
        component.SetTarget(pawn_of(target) or target)
    return natives.DEFAULT_OUTPUT


@natives.handles("OzBehavior_AddAmmoToClip", inputs={"AmmoToAdd": "int"}, outputs={"AddedAmmo": "int"})
def _add_ammo_to_clip(call: natives.Call) -> int | None:
    """Rounds put back in the gun's magazine (the context, or the player's gun in hand): `AmmoToAdd`, up to a full
    magazine. BL2's `ReloadCnt` is what is left in it (measured: a fresh copy 15, 6 after nine shots)."""
    weapon = call.context if call.context is not None and hasattr(call.context, "ReloadCnt") else None
    if weapon is None:
        pawn = pawn_of(call.context) or pawn_of(call.instigator)
        weapon = getattr(pawn, "Weapon", None)
    if weapon is None or not hasattr(weapon, "ReloadCnt"):
        call.put("AddedAmmo", 0)
        return natives.DEFAULT_OUTPUT
    left = int(weapon.ReloadCnt)
    room = max(0, int(round(float(weapon.ClipSize))) - left)
    added = max(0, min(int(call.get("AmmoToAdd", 0) or 0), room))
    if added:
        weapon.ReloadCnt = left + added
        weapon.UpdateLastReloadCnt()
    call.put("AddedAmmo", added)
    return natives.DEFAULT_OUTPUT


@natives.handles("Behavior_ShowSubroutineLoadedMessage")
def _subroutine_message(call: natives.Call) -> int | None:
    """"<subroutine> loaded" (or unloaded) on the player's HUD: the subroutine is the skill whose graph this is."""
    skill = call.behaviour.Outer.Outer if call.behaviour.Outer is not None else None
    name = str(getattr(skill, "SkillName", "") or "") if skill is not None else ""
    pc = controller_of(call.context) or controller_of(call.instigator)
    hud = getattr(pc, "myHUD", None) if pc is not None else None
    if not name or hud is None or not hasattr(hud, "DisplayCustomMessage"):
        return natives.DEFAULT_OUTPUT
    text = f"{name} {'unloaded' if call.settings.get('bUnloaded') else 'loaded'}"
    white = unrealsdk.make_struct("Color", R=255, G=255, B=255, A=255)
    hud.DisplayCustomMessage(0, text, 2.5, white, None, 0, None, None)
    return natives.DEFAULT_OUTPUT


@natives.handles("OzBehavior_Freeze")
def _freeze(call: natives.Call) -> int | None:
    """TPS's freeze, by its `Mode`: thawing the context (Wolf, when Wolf & Saint ends) is the cryo module's thaw."""
    pawn = pawn_of(call.context)
    if pawn is None:
        return 1
    try:
        from ..modules.cryo import element  # noqa: PLC0415 - the cryo freeze, if the cryo module is in
    except ImportError:
        return 1
    if "Thaw" in str(call.settings.get("Mode", "")):
        return 0 if element.is_frozen(pawn) and element.thaw(pawn) else 1
    return 1


def ai_provider(pawn: UObject) -> UObject | None:
    """An AI pawn's behaviour graph (its AI definition's), the one its custom events run on."""
    for path in (("AIClass", "AIDef"),):                # measured 2026-10-18 on a bullymong
        holder = pawn
        for name in path:
            holder = getattr(holder, name, None)
            if holder is None:
                break
        if holder is not None:
            provider = getattr(holder, "BehaviorProviderDefinition", None)
            if provider is not None:
                return provider
    return None


@natives.handles("OzBehavior_BroadcastCustomEventToList")
def _broadcast(call: natives.Call) -> int | None:
    """`CustomEventName` raised on every AI within `SearchRadius` of the context (a player down: their helpers
    hear "PlayerDown" and come)."""
    from . import kernel  # noqa: PLC0415

    center = where(call.context) or where(call.instigator)
    name = call.settings.get("CustomEventName")
    if center is None or not name:
        return natives.DEFAULT_OUTPUT
    radius = float(call.settings.get("SearchRadius", 2500.0))
    for pawn in actors.live_ai_pawns_within(pawn_of(call.context), *center, radius):
        provider = ai_provider(pawn)
        if provider is not None:
            kernel.raise_event(pawn.GetBehaviorConsumerHandle(), provider, name, call.context)
    return natives.DEFAULT_OUTPUT


def equipped_items(pawn: UObject | None) -> list[UObject]:
    """A pawn's equipped items (shield, grenade mod, class mod, relic): its inventory manager's item chain."""
    out: list[UObject] = []
    manager = getattr(pawn, "InvManager", None) if pawn is not None else None
    item = getattr(manager, "ItemChain", None) if manager is not None else None
    while item is not None and len(out) < 16:
        out.append(item)
        item = getattr(item, "Inventory", None)
    return out


@natives.handles("OzBehavior_GiveEquipmentToAI")
def _give_equipment(call: natives.Call) -> int | None:
    """A copy of its master's shield (`bGiveShield`) or grenade mod (`bGiveGrenade`) for the AI (a Digi-Jack: Jack's
    own gear, as TPS's skills give it): BL2's own item copy (`CreateClone`) added to the AI's inventory, ready."""
    # the graph's self is the AI; its context the giver, the player whose gear it copies (measured on a Digi-Jack)
    ai = pawn_of(call.self_object)
    master = controller_of(call.context) or (getattr(ai, "PlayerMaster", None) if ai is not None else None)
    if ai is None or master is None or master.Pawn is None or getattr(ai, "InvManager", None) is None:
        return natives.DEFAULT_OUTPUT
    wanted = [cls for flag, cls in (("bGiveShield", "WillowShield"), ("bGiveGrenade", "WillowGrenadeMod"))
              if call.settings.get(flag)]
    have = {item.Class.Name for item in equipped_items(ai)}
    for item in equipped_items(master.Pawn):
        if item.Class.Name in wanted and item.Class.Name not in have:
            copy = item.CreateClone()
            if copy is not None:
                ai.InvManager.AddInventory(copy, True, False, False)
                have.add(item.Class.Name)
    return natives.DEFAULT_OUTPUT


@natives.handles("Behavior_Trace", outputs={"HitComponent": "object"})
def _trace(call: natives.Call) -> int | None:
    """TPS's line trace. BL2's traces are native-table functions Python can't call (core/calls.py), so this takes
    the clear-path branch (1), which the one live use wants on open ground: a Digi-Jack's spawn looks 400 up and,
    clear, may lob grenades up (`CanFireUp`). Under a low roof a Digi-Jack may lob where TPS wouldn't have."""
    call.put("HitComponent", None)
    return 1


# The offhand copy was in the hand that fires but never drawn (One For Each Of Ya: no second pistol, a play-tester's
# report, 2026-11-20): BL2 draws a second gun only for the Gunzerker's skill, which opens the arms' and body's
# off-hand branch (their `DualWieldSwitch` blend: Behavior_SetDualWieldBlendState asks a DualWieldActionSkill, as for
# Athena's Aspis) and hangs the gun on the left hand's weapon bone.
DUAL_WIELD_SWITCH = "DualWieldSwitch"
LEFT_WEAPON_BONE = "L_Weapon_Bone"


def dual_wield(pawn: UObject, on: bool, blend: float = 0.1) -> None:
    for comp in (getattr(pawn, "Arms", None), getattr(pawn, "Mesh", None)):
        node = comp.FindAnimNode(DUAL_WIELD_SWITCH) if comp is not None and comp.Animations is not None else None
        if node is not None and hasattr(node, "SetBlendTarget"):
            node.SetBlendTarget(1.0 if on else 0.0, blend)


SHOW_AFTER = 0.3        # the copy is drawn once its equip is over (One For Each Of Ya clones the pistol as it is
                        # equipped); the array assertion once blamed on drawing it was the HUD's (core/hudslots.py)


def show_offhand(pawn: UObject, weapon: UObject) -> None:
    """The offhand gun drawn in the left hand, a moment later (SHOW_AFTER)."""
    from unrealsdk.unreal import WeakPointer  # noqa: PLC0415

    from . import timers  # noqa: PLC0415

    timers.after(SHOW_AFTER, _show_offhand, WeakPointer(pawn), WeakPointer(weapon))


def _show_offhand(pawn_ref: Any, weapon_ref: Any) -> None:
    """In first person on the arms for the one who plays, else on the body; only if it is still his offhand gun."""
    pawn, weapon = pawn_ref(), weapon_ref()
    if (pawn is None or weapon is None or pawn.bDeleteMe or weapon.bDeleteMe
            or getattr(pawn, "OffHandWeapon", None) != weapon or weapon.Owner != pawn):
        return
    first = bool(pawn.IsLocallyControlled()) and getattr(pawn, "Arms", None) is not None
    comp = pawn.Arms if first else pawn.Mesh
    if comp is None or comp.MatchRefBone(LEFT_WEAPON_BONE) < 0:
        return
    dual_wield(pawn, True)
    weapon.SetHidden(False)
    weapon.AttachWeaponTo(comp, LEFT_WEAPON_BONE)


@natives.handles("OZBehavior_CloneMainhandWeaponToOffhand", outputs={"SpawnedWeapon": "object"})
def _clone_to_offhand(call: natives.Call) -> int | None:
    """A copy of the gun in hand in the other hand (One For Each Of Ya, the Funzerker)."""
    pawn = pawn_of(call.context) or pawn_of(call.instigator)
    if pawn is None or getattr(pawn, "OffHandWeapon", None) is not None:
        call.put("SpawnedWeapon", getattr(pawn, "OffHandWeapon", None) if pawn is not None else None)
        return natives.DEFAULT_OUTPUT
    call.put("SpawnedWeapon", clone_offhand(pawn))
    return natives.DEFAULT_OUTPUT


_clones: set[int] = set()                   # the offhand copies made here (their addresses)


def clone_offhand(pawn: UObject) -> UObject | None:
    """BL2's own item copy (`CreateClone`) of the gun in hand, equipped in the offhand (the Gunzerker's way)."""
    main = getattr(pawn, "Weapon", None)
    if main is None or pawn.InvManager is None:
        return None
    copy = main.CreateClone()
    if copy is None:
        return None
    # BL2's own offhand equip (SetCurrentWeapon(..., True)) refuses outside the Gunzerker's dual wield; set as its
    # skill leaves it, the copy fires on the offhand trigger (measured: 9 shots on alt fire)
    pawn.InvManager.AddInventory(copy, False, True, False)
    copy.QuickSelectSlot = 0                # in no weapon slot (added, it took the next free one: slot 2)
    pawn.OffHandWeapon = copy
    copy.bOffHand = True
    calls.script(copy.Activate, True)
    calls.script(pawn.TryOffHandWeaponChanged)
    kernel.give_weapons(pawn.Controller)
    _clones.add(copy._get_address())
    show_offhand(pawn, copy)
    return copy


def remove_offhand(pawn: UObject) -> bool:
    """The offhand copy gone again. True if there was one."""
    off = getattr(pawn, "OffHandWeapon", None)
    if off is None:
        return False
    if pawn.InvManager is not None:
        calls.script(pawn.InvManager.RemoveFromInventory, off, False)
    if getattr(pawn, "OffHandWeapon", None) == off:
        pawn.OffHandWeapon = None
    _clones.discard(off._get_address())
    calls.script(off.Behavior_Destroy)
    dual_wield(pawn, False)
    calls.script(pawn.TryOffHandWeaponChanged)
    kernel.give_weapons(pawn.Controller)
    return True


@natives.handles("OZBehavior_DestroyOffhandWeapon")
def _destroy_offhand(call: natives.Call) -> int | None:
    """The offhand copy gone again (the skill's end)."""
    pawn = pawn_of(call.context) or pawn_of(call.instigator)
    if pawn is not None:
        remove_offhand(pawn)
    return natives.DEFAULT_OUTPUT


# The status menus (inventory, skills...) with an offhand copy of ours in her hand: in the menu the copy would be in
# her inventory, to drop or sell. So it is put away as the menu opens and a new one made just after it closes (not
# inside the close). The array assertion that came with menus in Showdown was the HUD's skill icons
# (core/hudslots.py), and the floating gun in her figure was looks.own_figure dressing the guns' parts.
_put_away: set[int] = set()                 # pawns whose copy was put away for a menu


def _menu_pawn(movie: UObject) -> UObject | None:
    controller = movie.GetPrimaryPlayerWPC() if hasattr(movie, "GetPrimaryPlayerWPC") else None
    return getattr(controller, "Pawn", None) if controller is not None else None


@hook("WillowGame.StatusMenuExGFxMovie:Start")
def _menu_opens(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    pawn = _menu_pawn(obj)
    off = getattr(pawn, "OffHandWeapon", None) if pawn is not None else None
    if off is not None and off._get_address() in _clones and remove_offhand(pawn):
        _put_away.add(pawn._get_address())


@hook("WillowGame.StatusMenuExGFxMovie:OnClose", Type.POST)
def _menu_closes(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    pawn = _menu_pawn(obj)
    if pawn is None or pawn._get_address() not in _put_away:
        return
    _put_away.discard(pawn._get_address())
    from unrealsdk.unreal import WeakPointer  # noqa: PLC0415

    from . import timers  # noqa: PLC0415

    timers.after(BACK_AFTER, _back_in_hand, WeakPointer(pawn))      # not inside the menu's own close


BACK_AFTER = 0.5


def _back_in_hand(pawn_ref: Any) -> None:
    pawn = pawn_ref()
    if pawn is not None and not pawn.bDeleteMe and getattr(pawn, "OffHandWeapon", None) is None:
        clone_offhand(pawn)


@natives.handles("PlayerBehavior_ToggleForceFire")
def _force_fire(call: natives.Call) -> int | None:
    """Firing held down for the player (`bEnable`) or let go: the Funzerker's guns don't stop."""
    pc = controller_of(call.context) or controller_of(call.instigator)
    if pc is None or not hasattr(pc, "StartFire"):
        return natives.DEFAULT_OUTPUT
    if call.settings.get("bEnable"):
        calls.script(pc.StartFire, 0)
    else:
        calls.script(pc.StopFire, 0)
    return natives.DEFAULT_OUTPUT


@natives.handles("Behavior_SpawnWeapon", inputs={"WeaponBalanceDef": "object"}, outputs={"SpawnedWeapon": "object"})
def _spawn_weapon(call: natives.Call) -> int | None:
    """A weapon made from `WeaponBalanceDef` at the player's level and put in their hands (Meat Unicycle's buzz axe,
    Med Bot's gun): BL2's own item pools make it."""
    pawn = pawn_of(call.context) or pawn_of(call.instigator)
    balance = call.get("WeaponBalanceDef")
    if pawn is None or balance is None or getattr(pawn, "InvManager", None) is None:
        call.put("SpawnedWeapon", None)
        return natives.DEFAULT_OUTPUT
    level = int(pawn.GetExpLevel())
    maker = unrealsdk.find_class("ItemPool").ClassDefaultObject
    made = maker.SpawnBalancedInventoryFromInventoryBalanceDefinition(balance, 1, level, 0, pawn, [])
    items = list(made[1]) if isinstance(made, tuple) and len(made) > 1 else []
    weapon = items[0] if items else None
    if weapon is not None:
        pawn.InvManager.AddInventory(weapon, False, True, False)
        calls.script(pawn.InvManager.SetCurrentWeapon, weapon, False)
    call.put("SpawnedWeapon", weapon)
    return natives.DEFAULT_OUTPUT


@natives.handles("OzBehavior_TriggerShield")
def _trigger_shield(call: natives.Call) -> int | None:
    """The context's shield triggered (its nova, spike or booster effect), BL2's own way."""
    pawn = pawn_of(call.context) or pawn_of(call.instigator)
    if pawn is not None and hasattr(pawn, "ShieldTriggered"):
        calls.script(pawn.ShieldTriggered)
    return natives.DEFAULT_OUTPUT


# TPS behaviours that only steer TPS's own animation and dual-wield rigs (BL2's bodies have neither): nothing to do,
# and registered so they don't count as missing.
# Also: Wanted's particle owner (who sees Nisha's mark: cosmetic) and the Aspis's hand-throw event (athena/aspis.py
# throws the shield itself).
for _name in ("OzBehavior_SetForceDualWieldBlendState", "OZPlayerBehavior_PlayAnimationOnMeleeWeaponMesh",
              "Behavior_SetPawnSliceDeath", "Engine.OzBehavior_ChangeOwnerVisibility", "OzBehavior_ChangeOwnerVisibility",
              "PlayerBehavior_BlockDueling", "OZBehavior_SetParticlePlayerOwner",
              "OzBehavior_TriggerSpawnProjectileFromHandsEvent"):
    natives.register(natives.Native(_name, lambda _call: natives.DEFAULT_OUTPUT))

# --- melee meshes ------------------------------------------------------------------------------------------------------
# TPS's PlayerBehavior_ToggleMeleeWeapon has two switches BL2's (same name) lacks: bUseOverrideMeleeMesh (the body
# class's animated melee weapon: Nisha's whip, Athena's Aspis at a catch) and bApplyToSecondaryWeapon (its second
# socket: Athena's sword is in her right hand). Run by BL2's, every toggle attached the plain mesh (her detonator on
# each whip swing). A hunter whose graphs need them has the class as a stand-in (his build), run here: the plain mesh
# by a component of the mod's own (PLAIN_MELEE), the override by the hunter's handler (OVERRIDE_MELEE).
OVERRIDE_MELEE: dict[str, Any] = {}     # class name -> handler(pawn, attach, first person, third person)
# The plain mesh (Athena's sword, Nisha's detonator: TPS static meshes) is drawn here too, on a component of the mod's
# own: her build carries it converted in a package apart (character.mesh_targets). Converted in her streaming package,
# where her body class named it, BL2's native melee code reached it and stopped the game on an array assertion whenever
# a gun was equipped or Showdown began (2026-11-20); drawn on a component it is fine.
# class name -> (mesh, material, socket, second socket or "")
PLAIN_MELEE: dict[str, tuple[str, str, str, str]] = {
    "CharClass_Gladiator": ("BL2TPS_Athena_Meshes.Meshes.athena_sword",
                            "Weap_Co_AthenaSword.Material.Mati_Gladiator_Attachment", "Sword_L", "Sword_R"),
    "CharClass_Lawbringer": ("BL2TPS_Nisha_Meshes.Meshes.Prop_Co_Detonator", "Prop_Co_Detonator.Materials.Detonator_M",
                             "DetonatorSocket", ""),
}
PLAIN_MELEE_KEEP = tuple(f"StaticMesh'{mesh}'" for mesh, _m, _s, _t in PLAIN_MELEE.values())
_plain_shown: dict[tuple[int, bool], tuple[UObject, UObject]] = {}     # (pawn, first person) -> (parent, component)
# Athena's sword swing (TPS's Sword_Melee_*) takes her right hand far out to the side and low: in BL2's first-person
# layer, drawn at the gun's FOV (WeaponTypeDefinition.FirstPersonMeshFOV, 45 for a pistol, as in TPS), the hand and gun
# left the screen while the sword stayed - "her arm is missing" (a play-tester and the user, 2026-11-20). So the layer
# is widened while her sword is out, eased in and out: build 3 jumped to the world's FOV (77.5), and her raised Aspis
# visibly shrank and grew at each melee (the play-tester, 2026-11-21). Measured in frozen frames: at the game's unarmed
# FOV (60) the hand still left the screen; at 70 the hand and sword stay in view through the swing.
WIDE_SWING = frozenset({"CharClass_Gladiator"})
WIDE_EASE = 12.0                    # per second: about 0.25 s to settle either way
WIDE_FOV = 70.0
_widened: dict[int, list[Any]] = {}     # controller address -> [controller, FOV to put back, seconds of the clock]


def _widen(pawn: UObject) -> None:
    pc = getattr(pawn, "Controller", None)
    if pc is None or not hasattr(pc, "ForegroundFOV") or not pc.IsLocalPlayerController():
        return
    key = pc._get_address()
    if key not in _widened:
        _widened[key] = [WeakPointer(pc), float(pc.ForegroundFOV), float(pc.WorldInfo.RealTimeSeconds)]
        _hold_wide(key, pawn._get_address())


def _hold_wide(key: int, pawn_key: int) -> None:
    """Her first-person layer eased toward the unarmed FOV each frame her sword is out, and back to the gun's after
    (BL2 sets the gun's back as it pleases, so it is held every frame)."""
    from . import timers  # noqa: PLC0415

    entry = _widened.get(key)
    pc = entry[0]() if entry is not None else None
    if pc is None:
        _widened.pop(key, None)
        return
    now = float(pc.WorldInfo.RealTimeSeconds)
    step = min(1.0, max(now - entry[2], 0.0) * WIDE_EASE)
    entry[2] = now
    out = (pawn_key, True) in _plain_shown
    target = WIDE_FOV if out else entry[1]
    fov = float(pc.ForegroundFOV)
    fov += (target - fov) * step
    if not out and abs(fov - target) < 0.5:
        pc.ForegroundFOV = target
        _widened.pop(key, None)
        return
    pc.ForegroundFOV = fov
    timers.after(0.0, _hold_wide, key, pawn_key)


def _class_name(pawn: UObject) -> str:
    controller = getattr(pawn, "Controller", None)
    klass = getattr(controller, "PlayerClass", None) if controller is not None else None
    if klass is None:
        pri = getattr(pawn, "PlayerReplicationInfo", None)
        klass = getattr(pri, "PlayerClass", None) if pri is not None else None
    return str(klass.Name) if klass is not None else ""


@natives.handles("PlayerBehavior_ToggleMeleeWeapon")
def _toggle_melee_weapon(call: natives.Call) -> int | None:
    pawn = pawn_of(call.context) or pawn_of(call.instigator)
    if pawn is None or not hasattr(pawn, "AttachMeleeWeaponMesh"):
        return natives.DEFAULT_OUTPUT
    attach = bool(call.get("bAttach", True))
    first, third = bool(call.get("bApplyToFirstPerson", True)), bool(call.get("bApplyToThirdPerson", True))
    cls = _class_name(pawn)
    if call.get("bUseOverrideMeleeMesh", False):
        handler = OVERRIDE_MELEE.get(cls)
        if handler is not None:
            handler(pawn, attach, first, third)
        return natives.DEFAULT_OUTPUT
    plain = PLAIN_MELEE.get(cls)
    if plain is None:                   # no mesh of ours: BL2's own (it has none to attach for him)
        if attach:
            pawn.AttachMeleeWeaponMesh(third, first)
        else:
            pawn.DetachMeleeWeaponMesh(third, first)
        return natives.DEFAULT_OUTPUT
    second = bool(call.get("bApplyToSecondaryWeapon", False))
    for first_person, asked in ((True, first), (False, third)):
        if asked:
            _plain_melee(pawn, first_person, attach, plain, second)
    return natives.DEFAULT_OUTPUT


def _plain_melee(pawn: UObject, first: bool, attach: bool, plain: tuple[str, str, str, str], second: bool) -> None:
    key = (pawn._get_address(), first)
    parent, comp = _plain_shown.pop(key, (None, None))
    if parent is not None and comp is not None:
        try:
            parent.DetachComponent(comp)
        except Exception:  # noqa: BLE001 - gone with his pawn
            pass
    if not attach:
        return
    mesh_path, material_path, socket, second_socket = plain
    parent = getattr(pawn, "Arms", None) if first else pawn.Mesh
    socket = second_socket if second and second_socket else socket
    try:
        mesh = unrealsdk.find_object("StaticMesh", mesh_path)
    except ValueError:
        return
    if parent is None or parent.SkeletalMesh is None:
        return
    if not any(str(s.SocketName) == socket for s in parent.SkeletalMesh.Sockets):
        return
    from . import looks  # noqa: PLC0415

    comp = unrealsdk.construct_object("StaticMeshComponent", pawn, looks.part_name("Melee"))
    comp.SetStaticMesh(mesh)
    try:
        comp.SetMaterial(0, unrealsdk.find_object("MaterialInstanceConstant", material_path))
    except ValueError:
        pass
    if first:
        comp.SetOnlyOwnerSee(True)
        # In her arms' first-person layer (its own FOV and view), or it floats away from her hand.
        comp.bInWorldForeground = bool(parent.bInWorldForeground)
    else:
        comp.SetOwnerNoSee(bool(parent.bOwnerNoSee))
    comp.SetShadowParent(parent)
    if getattr(parent, "LightEnvironment", None) is not None:
        comp.SetLightEnvironment(parent.LightEnvironment)
    parent.AttachComponentToSocket(comp, socket)
    _plain_shown[key] = (parent, comp)
    if first and _class_name(pawn) in WIDE_SWING:
        _widen(pawn)


HOOKS = (_menu_opens, _menu_closes)
