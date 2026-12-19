"""TPS-only attributes the hunters' skills modify, built at run time at TPS's paths before their packages load.

A skill effect on an attribute BL2 doesn't have loads with no attribute and does nothing (dev/skill_audit.py lists
them). These matter in BL2 (2026-10-22):

- `D_Attributes.Movement.AirSpeed` (Wilhelm's Afterburner: Wolf's air speed). Every BL2 pawn has `AirSpeed` (UE3's
  flying speed, which Wolf flies by), so the attribute reads and writes it as TPS's did, and the effect works natively.
- `D_Attributes.SkillAttributes.MeleeHealthStealPercent` (Claptrap's Meat Unicycle: melee life steal). BL2's player
  has no such property: the effect's modifier carries the value and core/tpsdamage.py heals by it.
- `D_Attributes.BulletReflection.*` (Nisha's The Unforgiven: during Showdown her shots that hit an enemy ricochet to
  another). Likewise carried by the modifiers, acted on by core/tpsdamage.py.

The rest are left out on purpose: bleed and laser damage taken (no BL2 enemy deals either), oxygen (Aurelia's module
makes it a constant), TPS's bullet ricochet (Trick Shot and Mechromagician: BL2's own was judged close enough).
Made once, rooted; a game whose packages loaded first keeps None until the next load (the setup runs before a save).
"""

from __future__ import annotations

import unrealsdk
from unrealsdk.unreal import UObject

_RF_ROOTSET = 0x4000

# path -> (context resolver class, the property its value reads)
ATTRIBUTES = {
    "D_Attributes.Movement.AirSpeed": ("PawnAttributeContextResolver", "AirSpeed"),
    "D_Attributes.SkillAttributes.MeleeHealthStealPercent": ("PlayerControllerAttributeContextResolver",
                                                             "MeleeHealthStealPercent"),
    # Nisha's The Unforgiven (during Showdown, shots that hit an enemy ricochet to another): core/tpsdamage.py
    "D_Attributes.BulletReflection.BulletReflectionOffEnemyChance": ("PlayerControllerAttributeContextResolver",
                                                                     "BulletReflectionOffEnemyChance"),
    "D_Attributes.BulletReflection.BulletReflectedOffEnemyDamageScale": ("PlayerControllerAttributeContextResolver",
                                                                         "BulletReflectedOffEnemyDamageScale"),
}


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _package(path: str) -> UObject:
    pkg = _find("Package", path)
    if pkg is None:
        outer, _, name = path.rpartition(".")
        pkg = unrealsdk.construct_object("Package", _package(outer) if outer else None, name)
        pkg.ObjectFlags = int(pkg.ObjectFlags) | _RF_ROOTSET
    return pkg


def _build(path: str, context: str, prop: str) -> UObject:
    group, _, name = path.rpartition(".")
    attribute = unrealsdk.construct_object("AttributeDefinition", _package(group), name)
    attribute.ContextResolverChain = [unrealsdk.construct_object(context, attribute, f"{context}_0")]
    reader = unrealsdk.construct_object("ObjectPropertyAttributeValueResolver", attribute,
                                        "ObjectPropertyAttributeValueResolver_0")
    reader.PropertyName = prop
    attribute.ValueResolverChain = [reader]
    attribute.ObjectFlags = int(attribute.ObjectFlags) | _RF_ROOTSET
    return attribute


def ensure() -> bool:
    """The setup step (objects phase): each attribute made if the game hasn't it."""
    made = []
    for path, (context, prop) in ATTRIBUTES.items():
        if _find("AttributeDefinition", path) is None:
            _build(path, context, prop)
            made.append(path.rpartition(".")[2])
    if made:
        unrealsdk.logging.info(f"[BL2TPS] TPS-only skill attributes made: {', '.join(made)}")
    return True
