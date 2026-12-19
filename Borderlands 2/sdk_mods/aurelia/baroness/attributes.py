"""TPS-only attributes her packages import, built at runtime at TPS's paths (M4/M5; RESEARCH.md §6.14).

A reference to an attribute BL2 doesn't have loads as None, and a formula that reads None gets 0, or lets an event
through that should never fire. The ice attributes are cryo's own (cryo/attributes.py: cryo guns and gear use them
too). These are what her skills ask of TPS beyond cryo: Backhand's melee override, the player's shield capacity under
TPS's name, and conditions BL2 can never meet (lasers, vacuum), as constants.
"""

from __future__ import annotations

import unrealsdk
from unrealsdk.unreal import UObject

_RF_ROOTSET = 0x4000
_built: dict[str, UObject] = {}


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


# Backhand's melee override. Identical in TPS and BL2 (an int property of BL2's own player controller), but BL2 ships
# it only inside Salvador's package (RESEARCH.md §6.14 item 6); when his loads in co-op, one object serves both.
MELEE_OVERRIDE = "D_Attributes.SkillAttributes.IsSkillListeningForMeleeOverrideEvent"


def _build_melee_override() -> UObject:
    group, _, name = MELEE_OVERRIDE.rpartition(".")
    attribute = unrealsdk.construct_object("AttributeDefinition", unrealsdk.find_object("Package", group), name)
    attribute.AttributeDataType = unrealsdk.find_enum("EAttributeDataType").ADT_Int
    attribute.ContextResolverChain = [unrealsdk.construct_object("PlayerControllerAttributeContextResolver", attribute,
                                                                 "PlayerControllerAttributeContextResolver_0")]
    reader = unrealsdk.construct_object("ObjectPropertyAttributeValueResolver", attribute,
                                        "ObjectPropertyAttributeValueResolver_0")
    reader.PropertyName = "IsSkillListeningForMeleeOverrideEvent"
    attribute.ValueResolverChain = [reader]
    return attribute


# TPS-only conditions BL2 can never meet, as constants, so the checks that read them fail instead of reading "no
# attribute" (which lets an event fire for every weapon: Long Range Killer's, Wintertide's and the Servant helper's
# laser-only events), and TPS's oxygen, which BL2 doesn't have: never in vacuum, always full.
CONSTANTS = {
    "D_Attributes.WeaponType.Weapon_Is_Laser": ("WeaponAttributeContextResolver", 0.0),
    "D_Attributes.WeaponManufacturer.Weapon_Is_Hyperion_Old": ("WeaponAttributeContextResolver", 0.0),
    "D_Attributes.Oxygen.IsInVacuum": ("PawnAttributeContextResolver", 0.0),
    "D_Attributes.OxygenResourcePool.OxygenCurrentValue": ("PawnAttributeContextResolver", 100.0),
    "D_Attributes.OxygenResourcePool.OxygenMaxValue": ("PawnAttributeContextResolver", 100.0),
}
# Protect Your Assets reads the player's shield capacity under TPS's name: BL2's ShieldMaxValue, reached through the
# player controller first, as TPS's is.
SHIELD_MAX_PLAYER = "D_Attributes.ShieldResourcePool.ShieldMaxValue_Player"
_SHIELD_MAX = "D_Attributes.ShieldResourcePool.ShieldMaxValue"


def _package(path: str) -> UObject:
    """A group package, made (with its outers) if BL2 doesn't have it (D_Attributes.Oxygen...)."""
    pkg = _find("Package", path)
    if pkg is None:
        outer, _, name = path.rpartition(".")
        pkg = unrealsdk.construct_object("Package", _package(outer) if outer else None, name)
        pkg.ObjectFlags = int(pkg.ObjectFlags) | _RF_ROOTSET
    return pkg


def _build_constant(path: str, context_class: str, constant: float) -> UObject:
    group, _, name = path.rpartition(".")
    attribute = unrealsdk.construct_object("AttributeDefinition", _package(group), name)
    attribute.ContextResolverChain = [unrealsdk.construct_object(context_class, attribute, f"{context_class}_0")]
    resolver = unrealsdk.construct_object("ConstantAttributeValueResolver", attribute, "ConstantAttributeValueResolver_0")
    resolver.ConstantValue = constant
    attribute.ValueResolverChain = [resolver]
    return attribute


def _build_shield_max_player() -> UObject:
    template = unrealsdk.find_object("ResourcePoolAttributeDefinition", _SHIELD_MAX)
    group, _, name = SHIELD_MAX_PLAYER.rpartition(".")
    attribute = unrealsdk.construct_object(template.Class, _package(group), name, 0, template)
    pool = template.ContextResolverChain[0]
    attribute.ContextResolverChain = [
        unrealsdk.construct_object("PlayerControllerAttributeContextResolver", attribute,
                                   "PlayerControllerAttributeContextResolver_0"),
        unrealsdk.construct_object(pool.Class, attribute, f"{pool.Class.Name}_0", 0, pool)]
    reader = template.ValueResolverChain[0]
    attribute.ValueResolverChain = [unrealsdk.construct_object(reader.Class, attribute, f"{reader.Class.Name}_0", 0, reader)]
    return attribute


def ensure_attributes() -> dict[str, UObject]:
    """Her missing attributes, found or built in BL2's own attribute groups (D_Attributes is in Startup)."""
    builders = {path: (lambda p=path, c=context, v=value: _build_constant(p, c, v))
                for path, (context, value) in CONSTANTS.items()}
    builders[MELEE_OVERRIDE] = _build_melee_override
    builders[SHIELD_MAX_PLAYER] = _build_shield_max_player
    for path, build in builders.items():
        attribute = _built.get(path) or _find("AttributeDefinition", path) or build()
        flags = int(attribute.ObjectFlags)
        if not flags & _RF_ROOTSET:
            attribute.ObjectFlags = flags | _RF_ROOTSET
        _built[path] = attribute
    return dict(_built)
