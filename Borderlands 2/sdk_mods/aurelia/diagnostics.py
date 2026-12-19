import unrealsdk
from mods_base import BoolOption


DEBUG_OPTION = BoolOption(
    "Loading trace",
    False,
    description="Write [Aurelia DEBUG] loading checkpoints to the SDK log while reproducing an issue.",
)

AUDIO_BYPASS_OPTION = BoolOption(
    "Bypass audio integration",
    False,
    description="Diagnostic: skip Aurelia's audio bundle and event binding; restart the game to apply.",
)

CRYO_GEAR_BYPASS_OPTION = BoolOption(
    "Bypass cryo gear",
    False,
    description="Diagnostic: skip cryo grenades, shields, relics, and grenade/gear part-list patching.",
)

CRYO_GUNS_BYPASS_OPTION = BoolOption(
    "Bypass cryo guns",
    False,
    description="Diagnostic: skip cryo gun parts and weapon part-list patching.",
)


def log_debug(message: str) -> None:
    if DEBUG_OPTION.value:
        unrealsdk.logging.info(f"[Aurelia DEBUG] {message}")
