"""Smite's "while airborne": what TPS's physics resolver read, which BL2 has no class for.

Smite (Ceraunic Storm) fires only while Athena is in the air: its graph checks `D_Attributes.Movement.IsAirborne == 1`.
TPS's attribute read the pawn's physics through a TPS-only resolver; the build makes that a constant (0), so Smite
never fired (a play-tester's report, 2026-11-20: "athena's smite doesn't work"). BL2's pawns keep `OnGround`, a float
(1 standing, 0 in the air: measured mid-fall), which an attribute can read; BL2's resolver can't read a bool such as
`bWasFalling` (it read 0 in the air). So `BL2TPS_OnGround` reads it, and every check of IsAirborne asks it instead
with the answer turned round (airborne == 1 is on ground == 0). Smite also wants 10 Maelstrom stacks
(`Att_Smite_MinStacks`, TPS's own number).
"""

from __future__ import annotations

import unrealsdk
from unrealsdk.unreal import UObject

AIRBORNE = "D_Attributes.Movement.IsAirborne"
GROUP = "D_Attributes.Movement"
ON_GROUND = "BL2TPS_OnGround"
_RF_ROOTSET = 0x4000


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _on_ground() -> UObject | None:
    made = _find("AttributeDefinition", f"{GROUP}.{ON_GROUND}")
    if made is not None:
        return made
    group = _find("Package", GROUP)
    if group is None:
        return None
    made = unrealsdk.construct_object("AttributeDefinition", group, ON_GROUND)
    made.ContextResolverChain = [unrealsdk.construct_object("PawnAttributeContextResolver", made,
                                                            "PawnAttributeContextResolver_0")]
    reader = unrealsdk.construct_object("ObjectPropertyAttributeValueResolver", made,
                                        "ObjectPropertyAttributeValueResolver_0")
    reader.PropertyName = "OnGround"
    made.ValueResolverChain = [reader]
    made.ObjectFlags = int(made.ObjectFlags) | _RF_ROOTSET
    return made


def patch() -> bool:
    """Every loaded check of IsAirborne asks OnGround instead (idempotent). Returns True: nothing to wait for."""
    airborne = _find("AttributeDefinition", AIRBORNE)
    if airborne is None:
        return True
    on_ground = _on_ground()
    if on_ground is None:
        return True
    for evaluator in unrealsdk.find_all("AttributeExpressionEvaluator"):
        expression = evaluator.Expression
        if expression.AttributeOperand1 == airborne:
            expression.AttributeOperand1 = on_ground
            expression.ConstantOperand2 = 1.0 - float(expression.ConstantOperand2)
            evaluator.Expression = expression
    return True
