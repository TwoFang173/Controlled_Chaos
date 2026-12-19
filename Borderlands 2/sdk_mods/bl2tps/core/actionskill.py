"""Shared action-skill helper: make BL2's base ActionSkill instantiable.

BL2 declares its base `ActionSkill` abstract, so the engine refuses to create an archetype whose class is the
base ActionSkill ("Can't create object ActionSkill_X: class ActionSkill is abstract", a fatal error while the
package loads). Every from-scratch hunter whose TPS action-skill class is RENAMED to BL2's base ActionSkill
(Wilhelm's ActionSkill_AirPower, Jack's, Nisha's, Athena's, ...) hits this - exactly as Aurelia's Cold as Ice
does. The flag is cleared once, in place (the class object isn't reflected): UClass::ClassFlags at 0xD0, whose
bit 0 separates abstract classes from concrete ones. Lifted from Aurelia's baroness/actionskill.py; generic, so
it belongs in core and every hunter runs it as an early, ungated setup step before its package loads.
"""

from __future__ import annotations

import unrealsdk

CLASS_FLAGS_OFFSET = 0xD0
CLASS_ABSTRACT = 0x1
EXPECTED_FLAGS = 0x8800093          # ActionSkill's measured flags; anything else and nothing is written


def allow_base_class() -> bool:
    """Make BL2's ActionSkill instantiable (idempotent). True once it is."""
    import ctypes  # noqa: PLC0415 - only needed here

    flags = ctypes.c_uint32.from_address(unrealsdk.find_class("ActionSkill")._get_address() + CLASS_FLAGS_OFFSET)
    if flags.value == EXPECTED_FLAGS & ~CLASS_ABSTRACT:
        return True
    if flags.value != EXPECTED_FLAGS:
        unrealsdk.logging.info(f"[BL2TPS] ActionSkill class flags read {flags.value:#x}, not the measured "
                               f"{EXPECTED_FLAGS:#x}; left alone (renamed action skills can't load)")
        return False
    flags.value = EXPECTED_FLAGS & ~CLASS_ABSTRACT
    unrealsdk.logging.info("[BL2TPS] base ActionSkill made instantiable for a renamed action skill")
    return True
