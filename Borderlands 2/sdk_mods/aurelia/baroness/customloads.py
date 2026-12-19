"""Custom Loads (Huntress capstone; M5, RESEARCH.md §6.14, options §6.11).

TPS: zoomed in with a sniper rifle, a wheel of element icons turns; the shot fired on an element carries it (and so does
every shot after it until she zooms out); a crit with it sets off a small nova of that element.

Her graph still does what BL2 can run (decoded with tools/bpdgraph.py):
- the clock: while she is zoomed in it raises an "<element> on" event about every 0.5 s, and stops once she fires;
- the state: OnResumed/OnPaused follow the zoom, OnWeaponFired locks, OnWeaponUnzoomed and OnWeaponStartReload unlock.

The rest is here:
- **The wheel's look.** TPS draws it with a screen particle whose highlighted icon is set by
  `Behavior_SetScreenParticleParameters`. That class is TPS-only, so the effect never shows; this draws the wheel on the
  HUD canvas instead.
- **Its elements.** TPS's five (Fire, Shock, Cryo, Explosive, Corrosive), and Slag after them, which BL2 adds: the
  one setting, on by default (0.4.2; up to 0.4.1 each of the six had a switch of its own). Her graph only knows
  TPS's five, so its "on" events are just the clock. Each one moves our wheel to the next element.
- **Its damage.** Her graph's OnShotEnemy path (a bonus hit, plus a nova on crits) hung BL2 in a native loop the moment it
  ran (measured 2026-10-01, twice). `skillpatches.py` turns that event off, and the same effect is applied from the
  damage pipeline:
  - a bonus hit of the element worth `Att_CustomLoads_BonusDamage` (30%) of the shot;
  - on a crit, a nova worth `Att_CustomLoads_NovaDamage` (15%) on every enemy within 256 units.

  It is applied a tick later, never inside the shot's own pipeline.
- **How much of it is drawn** is a setting (0.4.14; the user, 2026-10-05: "The novas that happen when Custom Loads
  hit is extremely visually polluting with fast firing snipers"). The nova's blast is a shield nova's, drawn at
  every critical hit as TPS draws it. Reduced draws it small and at most once a second for each player, Off not at
  all; the nova's damage is dealt the same.

Co-op: the graph, the lock and the damage run on the host. The wheel is drawn for the local player only (M10).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

import unrealsdk
from mods_base import BoolOption, SpinnerOption, get_pc, hook
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from .. import cryo
from ..core import actors, calls
from . import behaviours, skilldamage

SKILL = "Crocus_Baroness_Huntress.Skills.CustomLoads"
# Wheel order: TPS's own cycle (Fire, Shock, Cryo, Explosive, Corrosive; read from the order its graph lights them),
# with slag after corrosive.
ELEMENTS = ("Fire", "Shock", "Cryo", "Explosive", "Corrosive", "Slag")
DAMAGE_TYPES = {
    "Fire": "GD_Incendiary.DamageType.DmgType_Incendiary_Impact",
    "Shock": "GD_Shock.DamageType.DmgType_Shock_Impact",
    "Corrosive": "GD_Corrosive.DamageType.DmgType_Corrosive_Impact",
    "Cryo": cryo.IMPACT,
    "Explosive": "GD_Explosive.DamageType.DmgType_Explosive_Impact",
    "Slag": "GD_Amp.DamageType.DmgType_Amp_Impact",
}
# Her nova explosions (her package), for their particle effect. Slag has none in TPS: corrosive's shape, a slag colour later.
NOVAS = {
    "Fire": "Crocus_Baroness_Huntress.Explosions.Explosion_CustomLoads_Incindiary",
    "Shock": "Crocus_Baroness_Huntress.Explosions.Explosion_CustomLoads_Shock",
    "Corrosive": "Crocus_Baroness_Huntress.Explosions.Explosion_CustomLoads_Corrosive",
    "Cryo": "Crocus_Baroness_Huntress.Explosions.Explosion_CustomLoads_Ice",
    "Explosive": "Crocus_Baroness_Huntress.Explosions.Explosion_CustomLoads_Explosive",
    "Slag": "Crocus_Baroness_Huntress.Explosions.Explosion_CustomLoads_Corrosive",
}
COLORS = {"Fire": (255, 120, 30), "Shock": (70, 160, 255), "Corrosive": (120, 230, 40), "Cryo": (39, 255, 199),
          "Explosive": (255, 220, 60), "Slag": (190, 80, 255)}
BONUS_DAMAGE = 0.3          # Att_CustomLoads_BonusDamage
NOVA_DAMAGE = 0.15          # Att_CustomLoads_NovaDamage
NOVA_RADIUS = 256.0         # the nova's DamageRadiusFormula variable
# Her graph's "<element> on" stubs (TPS ParameterName / FloatValue = 1 per export, read from her package): the clock.
CLOCK_STUBS = frozenset({"Behavior_SetScreenParticleParameters_897", "Behavior_SetScreenParticleParameters_898",
                         "Behavior_SetScreenParticleParameters_890", "Behavior_SetScreenParticleParameters_891",
                         "Behavior_SetScreenParticleParameters_895"})
FONT = "UI_Fonts.Font_Willowbody_18pt"       # the 8pt head font measures 0 wide (no glyphs loaded)
TEXT_SCALE = 0.9
BACKING = "EngineResources.WhiteSquareTexture"     # drawn black and translucent behind the wheel
# TPS's own wheel art, kept in her streaming package by the `skills` build (tps2bl2 SKILLS_EXTRA_ROOTS): a 512x128 strip of
# six glyphs (shock, fire, corrosive, explosive, cryo, and a heart Custom Loads never shows) and the 512x256 diamond that
# frames the picked one. BL2's own element icons exist only as vector art inside its Scaleform movies (weapon card, HUD),
# which a canvas can't draw; TPS's glyphs are the same set.
# The build turns both into cut-outs (tps2bl2 CUTOUT_TEXTURES: DXT1 with 1-bit alpha, all mips inline) and paints a slag
# splat over the heart, because TPS has no slag. Those are drawn solid in their element colour, as TPS's masked material
# draws them, with a small shadow. A build from before that (white on black, FirstResourceMemMip still 3) is drawn
# additively on dark discs, with BL2's slag splat from its barrel explosions.
ICONS = "Crocus_Baroness_FX.Textures.T_FX_CustomLoads_Icons_M"
FRAME = "Crocus_Baroness_FX.Textures.T_FX_CustomLoads_E"
SLAG_ICON = "FX_Shared_Explosions.Textures.Tex_Barrel_Explosion_Slag"
ICON_CELLS = {"Shock": 0, "Fire": 1, "Corrosive": 2, "Explosive": 3, "Cryo": 4, "Slag": 5}
SHADOW_OFFSET = 0.035       # of the icon's height
SHADOW_ALPHA = 0.7
# The ring, from TPS's screen particle (PS_CustomLoads_Screen, decoded 2026-10-01): its icons sit on a circle of radius 2
# around the crosshair, cryo at the top and the others clockwise in cycle order (a pentagon: cryo 90 deg, explosive 18,
# corrosive -54, fire -126, shock 162), so the highlight walks clockwise. Icons are about 1.1 tall; the picked one gets
# a diamond 3 x 1.5 that pops in (scale 0, 0.75, 1.5, 1.25, 1 over its first moments). With slag it is a hexagon (slag
# at the bottom); with elements turned off, the ring closes up (five on is TPS's pentagon).
RING_RADIUS = 0.14          # of the screen height
ICON_HEIGHT = 0.55          # of the radius
DIAMOND = (1.5, 0.75)       # of the radius (TPS 3 x 1.5 at radius 2)
DIAMOND_INSET = 0.95        # the diamond sits a little inside the icon (TPS radius 1.9 against 2)
POP = ((0.0, 0.0), (0.06, 0.75), (0.12, 1.5), (0.2, 1.25), (0.3, 1.0))      # (seconds, scale)
BLEND_TRANSLUCENT = 2       # EBlendMode: the texture's alpha
BLEND_ADDITIVE = 3          # EBlendMode: white glyphs on black add their tint, black adds nothing
# Older builds only: additive glyphs wash out to white on bright snow, so each one sits on a soft dark disc (BL2's 8x8
# spark, whose alpha is a round falloff, stretched and drawn black).
DISC = "FX_Shared_Energy.GreyPack.Tex_Spark_8"
DISC_SIZE = 1.75            # of the icon's height
DISC_ALPHA = 0.8

SLAG = "Slag"
# The description fits the options menu's three lines (0.4.2).
slag_option = BoolOption(
    "Custom Loads: Slag", True, true_text="Yes", false_text="No",       # the identifier it had as one of the six
    description=("Yes: Custom Loads' wheel has slag after The Pre-Sequel's five elements (fire, shock, cryo, "
                 "explosive, corrosive). No: only those five."))


VISUALS_ON, VISUALS_REDUCED, VISUALS_OFF = "On", "Reduced", "Off"
REDUCED_SCALE = 0.4         # of the blast's size
REDUCED_EVERY = 1.0         # seconds between two blasts of one player
# The user's name for it and its choices (2026-10-05). The description fits the options menu's three lines.
visuals_option = SpinnerOption(
    "Custom Loads Visuals", VISUALS_ON, [VISUALS_ON, VISUALS_REDUCED, VISUALS_OFF], wrap_enabled=True,
    description=("On: every critical hit's nova is drawn. Reduced: small, and one a second at most. Off: none is "
                 "drawn. The nova's damage stays the same."))


@dataclass
class Wheel:
    index: int = -1
    locked: str | None = None
    turned: float = 0.0                  # monotonic time of the last turn


_wheels: dict[str, Wheel] = {}           # controller path -> its wheel
_drawn: dict[str, float] = {}            # controller path -> when its last nova was drawn (Reduced)
_pending: list[tuple[Any, ...]] = []    # effects to apply a tick later
_cache: dict[str, Any] = {}


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] custom loads: {msg}")


def _find(cls: str, path: str) -> Any:
    key = f"{cls}:{path}"
    if key not in _cache:
        try:
            _cache[key] = unrealsdk.find_object(cls, path)
        except ValueError:
            _cache[key] = None
    return _cache[key]


def keep_textures() -> list[str]:
    """Root the wheel art right after her package loads. Nothing in her package references it (its screen particle
    is cut), so the next garbage collection dropped it (measured 2026-10-01: loaded, then gone after the map load)."""
    kept = []
    for path in (ICONS, FRAME):
        _cache.pop(f"Texture2D:{path}", None)
        texture = _find("Texture2D", path)
        if texture is not None:
            texture.ObjectFlags = int(texture.ObjectFlags) | 0x4000          # RF_RootSet
            kept.append(texture.Name)
    _log(f"wheel textures kept: {kept or 'none (an older build: the wheel shows names)'}")
    return kept


def enabled() -> list[str]:
    """The wheel's elements, in order: TPS's five, and slag where the setting has it."""
    return [name for name in ELEMENTS if name != SLAG or slag_option.value]


_OWNER = actors.Field("Actor", "Owner")


def _controller(obj: Any) -> Any:
    if obj is None:
        return None
    if obj.Class._inherits(unrealsdk.find_class("Controller")):
        return obj
    if obj.Class._inherits(unrealsdk.find_class("Pawn")):
        return actors.CONTROLLER_OF(obj)
    return getattr(obj, "Controller", None)


def _active(pc: Any) -> bool:
    """Custom Loads running, not paused: she has it and is zoomed in with a sniper rifle (its constraints).

    Asked of the game's skill manager (her copy of the skill: the first in its list that is hers). Up to 0.6.1 the
    list was walked here, and the wheel's drawing asks at every frame once she has turned it: 0.4 ms a frame with
    all her skills running, for the rest of the session (measured 2026-10-07, RESEARCH.md §6.84)."""
    definition = _find("SkillDefinition", SKILL)
    if definition is None or pc is None:
        return False
    entry = pc.GetSkillManager().GetActiveSkillForInstigatorByDefinition(pc, definition)
    return entry is not None and int(entry.SkillState) == 1


def wheel_for(pc: Any) -> Wheel:
    return _wheels.setdefault(pc._path_name(), Wheel())


def current(pc: Any) -> str | None:
    wheel = _wheels.get(pc._path_name()) if pc is not None else None
    if wheel is None or wheel.index < 0:
        return None
    names = enabled()
    return names[wheel.index % len(names)]


# --- the clock: her graph's "<element> on" stubs -------------------------------------------------------------------
def _on_wheel_stub(stub: UObject, args: WrappedStruct, _skill: str) -> None:
    if stub.Name not in CLOCK_STUBS:
        return
    pc = _controller(args.ContextObject)
    if pc is None:
        return
    wheel = wheel_for(pc)
    wheel.locked = None                  # it only turns while nothing is locked (a fresh zoom after a lock)
    wheel.index = (wheel.index + 1) % len(enabled())
    wheel.turned = time.monotonic()


behaviours.HANDLERS[("Behavior_SetScreenParticleParameters", "CustomLoads")] = _on_wheel_stub
behaviours.STUB_PREFIXES = tuple({prefix for prefix, _ in behaviours.HANDLERS})


# --- the lock: the shot fired on an element ------------------------------------------------------------------------
@hook("WillowGame.WillowWeapon:ConsumeAmmo")
def _on_shot(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if not _wheels:
        return                          # nobody has turned the wheel: every gun fired in the game comes through here
    owner = _OWNER(obj)                 # ... the enemies' too: through the field (by name 0.13 ms in a gunfight)
    pc = _controller(owner)
    if pc is None or pc._path_name() not in _wheels or not _active(pc):
        return
    wheel = _wheels[pc._path_name()]
    if wheel.locked is None and wheel.index >= 0:
        wheel.locked = current(pc)


# --- the effect ------------------------------------------------------------------------------------------------------
def _on_hit(hit: cryo.Hit) -> None:
    """A hit, once cryo has made its own changes to it (cryo.AFTER_DAMAGE): the bonus is a share of the shot's final
    damage, a frozen target's bonuses included."""
    if not _wheels:
        return
    pc = hit.instigator
    if pc is None:
        return
    wheel = _wheels.get(pc._path_name())
    if wheel is None or wheel.locked is None:
        return
    source = hit.pipeline.DamageSource
    if source is None or source.Name != "WillowDmgSource_Sniper":
        return
    if not _active(pc):                  # zoomed out since: the lock is over
        wheel.locked = None
        return
    target = hit.target
    summary = hit.summary
    if target is None or float(summary.FinalDamage) <= 0.0:
        return
    _pending.append((WeakPointer(pc), WeakPointer(target), wheel.locked, float(summary.FinalDamage),
                     bool(summary.bWasCrit)))


def _deal(pawn: Any, amount: float, element: str, pc: Any) -> None:
    definition = cryo.ensure_objects()[cryo.IMPACT] if element == "Cryo" else _find(
        "WillowDamageTypeDefinition", DAMAGE_TYPES[element])
    pawn, amount = actors.hit_for(pawn, amount)      # a turret riding on a robot: the robot takes its share
    if pawn is None or definition is None or amount <= 0.0 or pawn.bDeleteMe or pawn.GetHealth() <= 0:
        return
    amount = min(amount, skilldamage.non_lethal_cap(pawn, pc))   # a Python-dealt kill on an exploder hangs the game
    if amount <= 0.0:
        return
    pipe = pawn.GetDamagePipeline(InDamageTypeDef=definition, InImpactDef=None, inCanHitFriendly=False, InHitObject=None)
    zero = unrealsdk.make_struct("Vector", X=0.0, Y=0.0, Z=0.0)
    try:
        # calls.script: the SDK's native mark off for this call, so whatever the hit sets off (a death
        # explosion, a body riding on another) calls TakeDamage again safely (RESEARCH 6.111; Nexus 1157613)
        calls.script(pawn.TakeDamage, Damage=float(amount), InstigatedBy=pc, HitLocation=pawn.Location, Momentum=zero,
                        DamageType=unrealsdk.find_class("WillowDmgSource_Skill"),
                        HitInfo=unrealsdk.make_struct("TraceHitInfo"), DamageCauser=None, Pipeline=pipe)
    finally:
        if pipe is not None:
            pawn.ReleaseDamagePipeline(pipe)


def _nova_effect(pc: Any, element: str, where: Any) -> Any:
    """The nova's blast, as "Custom Loads Visuals" has it. Returns what draws it (None: nothing was drawn)."""
    look = visuals_option.value
    if look == VISUALS_OFF:
        return None
    explosion = _find("ExplosionDefinition", NOVAS[element])
    scales = list(explosion.ExplosionScale) if explosion is not None else []
    template = scales[0].ExplosionPSTemplate if scales else None
    pool = pc.WorldInfo.MyEmitterPool if pc.WorldInfo is not None else None
    if template is None or pool is None:
        return None
    if look == VISUALS_REDUCED:
        now, key = time.monotonic(), pc._path_name()
        if now - _drawn.get(key, -REDUCED_EVERY) < REDUCED_EVERY:
            return None
        _drawn[key] = now
    blast = pool.SpawnEmitter(EmitterTemplate=template, SpawnLocation=where)
    if blast is not None and look == VISUALS_REDUCED:
        blast.SetScale(REDUCED_SCALE)
    return blast


def _enemies_near(pc: Any, where: Any, radius: float) -> list[Any]:
    out = []
    for pawn in actors.live_ai_pawns(pc):           # the level's pawns (every object in memory until 0.4.5: 7 ms)
        if pawn.GetHealth() <= 0:
            continue
        loc = pawn.Location
        if (loc.X - where.X) ** 2 + (loc.Y - where.Y) ** 2 + (loc.Z - where.Z) ** 2 <= radius * radius:
            if str(getattr(pawn.GetOpinion(pc.Pawn), "name", "")) != "OPINION_Friendly":
                out.append(pawn)
    return out


@hook("WillowGame.WillowPlayerController:PlayerTick", Type.POST)
def _apply_pending(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    while _pending:
        shooter, hit, element, damage, crit = _pending.pop(0)
        pc, target = shooter(), hit()
        if pc is None or target is None:
            continue                             # gone since the shot
        try:
            _deal(target, damage * BONUS_DAMAGE, element, pc)
            if crit:
                where = unrealsdk.make_struct("Vector", X=target.Location.X, Y=target.Location.Y, Z=target.Location.Z)
                _nova_effect(pc, element, where)
                for pawn in _enemies_near(pc, where, NOVA_RADIUS):
                    _deal(pawn, damage * NOVA_DAMAGE, element, pc)
        except Exception as ex:  # noqa: BLE001 - a skill effect must never take the game down
            _log(f"effect failed: {type(ex).__name__}: {ex}")


# --- the wheel on screen -------------------------------------------------------------------------------------------
# BL2's HUD is Scaleform; WillowHUD.PostRender never reaches script. The viewport client's PostRender does, with the
# frame's canvas (the route SDK mods draw text with). Drawn before it runs: after it, the frame's canvas is done and
# nothing shows (measured 2026-10-01).
@hook("WillowGame.WillowGameViewportClient:PostRender", Type.PRE)
def _draw(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if not _wheels:
        return
    pc = get_pc()
    if pc is None or pc._path_name() not in _wheels or not _active(pc):
        return
    canvas = args.Canvas
    if canvas is None:
        return
    wheel = _wheels[pc._path_name()]
    if _find("Texture2D", ICONS) is not None:
        _draw_icons(canvas, wheel, pc)
    else:
        _draw_text(canvas, wheel, pc)


def _tint(name: str, level: float, alpha: float = 1.0) -> WrappedStruct:
    r, g, b = COLORS[name]
    return unrealsdk.make_struct("LinearColor", R=r / 255.0 * level, G=g / 255.0 * level, B=b / 255.0 * level, A=alpha)


def _cut_out(texture: Any) -> bool:
    """A cut-out build of her wheel art (tps2bl2 CUTOUT_TEXTURES) keeps every mip resident; TPS's original streams."""
    return texture is not None and int(getattr(texture, "FirstResourceMemMip", 3)) == 0


def _backing(canvas: Any, x: float, y: float, width: float, height: float) -> None:
    backing = _find("Texture2D", BACKING)
    if backing is not None:
        canvas.SetDrawColor(R=0, G=0, B=0, A=150)
        canvas.SetPos(PosX=x, PosY=y, PosZ=1.0)
        canvas.DrawRect(RectX=width, RectY=height, Tex=backing)


def _pop(age: float) -> float:
    if age >= POP[-1][0]:
        return POP[-1][1]
    for (t0, s0), (t1, s1) in zip(POP, POP[1:]):
        if t0 <= age < t1:
            return s0 + (s1 - s0) * (age - t0) / (t1 - t0)
    return 1.0


def ring(names: list[str]) -> dict[str, float]:
    """Each element's angle on the ring, in degrees (0 = right, 90 = up), clockwise in cycle order, cryo on top."""
    anchor = names.index("Cryo") if "Cryo" in names else 0
    step = 360.0 / len(names)
    return {name: 90.0 - (k - anchor) * step for k, name in enumerate(names)}


def _tile(canvas: Any, texture: Any, cx: float, cy: float, width: float, height: float, uv: tuple[float, ...],
          color: WrappedStruct, blend: int = BLEND_ADDITIVE) -> None:
    canvas.SetPos(PosX=cx - width / 2.0, PosY=cy - height / 2.0, PosZ=1.0)
    u, v, ul, vl = uv
    canvas.DrawTile(Tex=texture, XL=width, YL=height, U=u, V=v, UL=ul, VL=vl, LColor=color, ClipTile=False,
                    Blend=blend)


def _solid(canvas: Any, texture: Any, cx: float, cy: float, width: float, height: float, uv: tuple[float, ...],
           name: str, alpha: float) -> None:
    """A cut-out shape in its element colour over a small dark shadow (what TPS's masked material draws)."""
    shift = height * SHADOW_OFFSET
    black = unrealsdk.make_struct("LinearColor", R=0.0, G=0.0, B=0.0, A=SHADOW_ALPHA * alpha)
    _tile(canvas, texture, cx + shift, cy + shift, width, height, uv, black, BLEND_TRANSLUCENT)
    _tile(canvas, texture, cx, cy, width, height, uv, _tint(name, 1.0, alpha), BLEND_TRANSLUCENT)


def _draw_icons(canvas: Any, wheel: Wheel, pc: Any) -> None:
    icons = _find("Texture2D", ICONS)
    frame = _find("Texture2D", FRAME)
    solid = _cut_out(icons)
    names = enabled()
    shown = wheel.locked or current(pc)
    radius = RING_RADIUS * canvas.SizeY
    cx, cy = canvas.SizeX / 2.0, canvas.SizeY / 2.0
    cell = 512.0 / 6.0
    for name, angle in ring(names).items():
        picked = name == shown
        rad = math.radians(angle)
        x, y = cx + radius * math.cos(rad), cy - radius * math.sin(rad)
        if picked and frame is not None:
            scale = 1.0 if wheel.locked is not None else _pop(time.monotonic() - wheel.turned)
            if scale > 0.0:
                fx = cx + radius * DIAMOND_INSET * math.cos(rad)
                fy = cy - radius * DIAMOND_INSET * math.sin(rad)
                size = (radius * DIAMOND[0] * scale, radius * DIAMOND[1] * scale)
                if _cut_out(frame):
                    _solid(canvas, frame, fx, fy, *size, (0.0, 0.0, 512.0, 256.0), name, 0.9)
                else:
                    _tile(canvas, frame, fx, fy, *size, (0.0, 0.0, 512.0, 256.0), _tint(name, 0.85))
        height = radius * ICON_HEIGHT * (1.15 if picked else 1.0)
        width = height * cell / 128.0
        uv = (ICON_CELLS[name] * cell, 0.0, cell, 128.0)
        if solid:
            _solid(canvas, icons, x, y, width, height, uv, name,
                   1.0 if picked else (0.3 if wheel.locked is not None else 0.7))
            continue
        # an older build: white-on-black art drawn additively, on a dark disc so it shows on snow
        level = 1.0 if picked else (0.2 if wheel.locked is not None else 0.55)
        disc = _find("Texture2D", DISC)
        if disc is not None:
            size = height * DISC_SIZE
            _tile(canvas, disc, x, y, size, size, (0.0, 0.0, 8.0, 8.0),
                  unrealsdk.make_struct("LinearColor", R=0.0, G=0.0, B=0.0, A=DISC_ALPHA), BLEND_TRANSLUCENT)
        if name == "Slag":
            slag = _find("Texture2D", SLAG_ICON)
            if slag is not None:
                _tile(canvas, slag, x, y, height, height, (0.0, 0.0, 512.0, 512.0), _tint(name, level))
        elif icons is not None:
            _tile(canvas, icons, x, y, width, height, uv, _tint(name, level))


def _draw_text(canvas: Any, wheel: Wheel, pc: Any) -> None:
    """Without her textures (an older build): the element names."""
    font = _find("Font", FONT)
    if font is None:
        return
    names = enabled()
    shown = wheel.locked or current(pc)
    canvas.Font = font
    scale = TEXT_SCALE
    widths = []
    for name in names:
        label = f"[{name.upper()}]" if name == shown else name.upper()
        result = canvas.TextSize(String=label, XL=0.0, YL=0.0)
        values = list(result) if isinstance(result, tuple) else [result]
        floats = [v for v in values if isinstance(v, float)]
        widths.append((label, (floats[0] if floats else 60.0) * scale))
    gap = 18.0
    total = sum(w for _, w in widths) + gap * (len(widths) - 1)
    x = canvas.SizeX / 2.0 - total / 2.0
    y = canvas.SizeY * 0.68                 # below the scope's centre marks
    _backing(canvas, x - 12.0, y - 6.0, total + 24.0, 34.0 * scale)
    for (label, width), name in zip(widths, names):
        r, g, b = COLORS[name]
        alpha = 255 if name == shown else 110
        if wheel.locked is not None and name != shown:
            alpha = 50
        canvas.SetDrawColor(R=r, G=g, B=b, A=alpha)
        canvas.SetPos(PosX=x, PosY=y, PosZ=1.0)
        canvas.DrawText(Text=label, CR=False, XScale=scale, YScale=scale,
                        RenderInfo=unrealsdk.make_struct("FontRenderInfo"))
        x += width + gap


@hook("Engine.WorldInfo:NotifyMatchStarted", Type.POST)
def _new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _wheels.clear()
    _pending.clear()


if _on_hit not in cryo.AFTER_DAMAGE:
    cryo.AFTER_DAMAGE.append(_on_hit)

HOOKS = (_on_shot, _apply_pending, _draw, _new_map)
OPTIONS = (slag_option, visuals_option)
