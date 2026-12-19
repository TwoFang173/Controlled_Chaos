"""Explosions of the hunters' skills that lost their particle: BL2's nova of the same element stands in.

TPS draws some of the hunters' skill explosions with particle systems of its own (Jack's pack, Quince_FX: Potential's
Shock Nova `PS_DigiJack_Potential`, Optimism's blast `PS_DigiJack_Optimism`). The build doesn't carry TPS's particle
systems, so each kept its damage, radius and sound but showed nothing ("the shock nova effect of Potential doesn't
appear": a play-tester, 2026-11-21). Each is given BL2's nova-shield explosion particle of its element (BL2 keeps them
in GD_Explosions, always in memory), at its own sizes: a stand-in, not TPS's look, until TPS's particles are carried.
Only explosions read in TPS's files as having a particle are listed: a TPS explosion with none (a heal's pulse) stays so.
"""

from __future__ import annotations

import unrealsdk

# a hunter's explosion -> BL2's explosion whose particle stands in (both read 2026-11-21)
STAND_INS = {
    "GD_Quince_JackClone.Explosion.Explosion_Digijack_Potential": "GD_Explosions.shock.Explosion_ShockMaster_ShieldNova",
    "GD_Quince_JackClone.Explosion.Explosion_Digijack_Optimism":
        "GD_Explosions.explosive.Explosion_ExplosiveMaster_ShieldNova",
}


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] explosion effects: {msg}")


def _find(path: str) -> unrealsdk.unreal.UObject | None:
    try:
        return unrealsdk.find_object("ExplosionDefinition", path)
    except ValueError:
        return None


def fit() -> bool:
    """Each listed explosion that is loaded and has no particle given its stand-in's (idempotent)."""
    fitted = []
    for path, source_path in STAND_INS.items():
        explosion, source = _find(path), _find(source_path)
        if explosion is None or source is None:
            continue
        particle = next((s.ExplosionPSTemplate for s in source.ExplosionScale if s.ExplosionPSTemplate is not None), None)
        scales = list(explosion.ExplosionScale)
        if particle is None or not scales or any(s.ExplosionPSTemplate is not None for s in scales):
            continue
        for k, scale in enumerate(scales):
            scale.ExplosionPSTemplate = particle
            explosion.ExplosionScale[k] = scale
        fitted.append(f"{explosion.Name} ({particle.Name})")
    if fitted:
        _log(", ".join(fitted))
    return True
