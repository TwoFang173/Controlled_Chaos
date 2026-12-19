"""The Contract held up: Contract Mode "Control an Enemy", where the enemy she shows it to serves her until it dies
or she lets it go (0.4.15, the letting go 0.4.16; RESEARCH.md §6.61, §6.63), and Contract Mode "Signing", TPS's own,
where a player who melees her while she holds it up signs it (0.4.18; §6.70).

The user, 2026-10-05: 'In "Contract Mode", have it "Auto" or "Control an Enemy" [...] Control an Enemy - applies the
Phaselock AI script to an enemy.' Asked how the enemy is picked and for how long: "When she holds up the scroll,
then she controls the enemy, till they die." And what when its time is up: "Once the enemy becomes a Servant, they
stay a servant."

**The gesture is TPS's own.** There, holding Melee presents the Contract (the skill
`ContractualObligations_PresentContract`: 8 seconds at most, then a second's rest): her hand comes up (the special
moves `Anim_Contract_Start`, `_Loop`, `_Stop`) and a scroll hangs from her fingers, a particle system her
player-events graph attaches to her first-person arms (`PS_Crocus_IndenturedServitude`, at the socket
`Contract1st`). An ally who melees her then signs. In BL2:
- nothing raises TPS's "Melee held" events, and her player-events graph isn't carried over. So the key is read
  where BL2 keeps it (`WillowPlayerInput.Buttons`, a state for each key; `GetKeyForAction("Melee")` names hers,
  whatever she has bound), and the gesture is played from here: the special moves through her pawn's own component,
  the scroll from the emitter pool onto her arms' socket. Two things the pool doesn't do for it: the scroll's turn
  against the socket has to be set on the component once it is made (the pool takes one and ignores it), and the
  component has to be marked as part of the first-person view (`SetInWorldForeground`), or it is drawn with the
  world's field of view, a hand's width from her fingers.
- Her melee stays her melee: a press swings as always, and the scroll comes up if the key is still down after the
  game's own hold time (a third of a second) and the swing. TPS has the swing first too.

**Signing.** The enemy under her crosshair (found as Cold as Ice finds its target), within `RANGE`, shown the scroll
for `READ_TIME` without a break, signs:
- it is given the players' allegiance (`SetAllegiance`). Measured on a psycho among psychos: she and it see each
  other as friends, its old friends and it see each other as enemies, and they are at each other within seconds.
  BL2's own charm, which Thoughtlock uses (`WillowPawn.Charm`), sets it on its friends as well but leaves it an
  enemy to her: her shots, her novas and Cold as Ice would hit it. For a Servant that stays, that is the wrong half;
- `ThoughtlockMaster` names her: with it the game gives her the experience for what it kills, as it does for a
  Thoughtlocked enemy's kills (measured: nothing without, a level 20 psycho's 180 with it);
- from then on contract.py has it as her Servant, as it has a partner: the sliders' two "for Servant" values, the
  Servant's stat bonuses (her instance data reaches an enemy as it reaches a player: a nomad's health 2444 to 2542
  with Protect Your Assets at 4), and its hits and kills, for which the engine names its controller.
Bosses can't be signed (the mod's full boss list, `cryo.rules.is_boss` - BL2's native `IsBoss` flags only ~12
classes, so BNK3R and most story/DLC/raid bosses are not flagged), nor another player's Servant.

**One at a time, until it dies or she lets it go.** She lets it go by showing the scroll to another enemy (that
one signs in its place) or by holding it up for `DISMISS_TIME` at no one. The user, 2026-10-05: "When you dismiss an
earlier summon, they shouldn't die, but if they were an enemy before, they become an enemy again." So it lives, and
has the allegiance again that it had when it signed. (0.4.15 ended it by its death there, with nothing dropped: an
addition of mine, which they asked about.) That Contract is over as with a death: contract.py asks `let_go`, and
ends it, stacks and all, before a new one is signed.

**"Signing", just like TPS** (the user's fourth mode, 2026-10-05; built 2026-10-06). The same gesture, shown to no
enemy: while the scroll is up, a player who melees her signs and is her Servant (contract.py sees the melee where
the host deals it, at her pawn's `TakeDamage`, and BL2's slap-to-duel is answered "no" for as long as she holds the
scroll up, as TPS's `PlayerBehavior_BlockDueling` does). One at a time: another player who signs takes the place of
the one before, and that Contract is over as with a death (`let_go` again). It lasts until either dies or leaves;
there is no letting go by gesture, as there is none in TPS. The signer is a player's controller, held weakly, and
kept across maps for as long as that controller lives.

**With other players** (0.5.4; RESEARCH.md §6.79). The Contract runs in the host's game, for every Aurelia in it:
- **A joined Aurelia's key.** The host's game has no input of hers to read (her controller has no `PlayerInput`
  there, and the game runs `PlayerTick` only for the player at its own keys). So her own game reads the key
  (`report`) and tells the host's (contract.py sends it, over the SDK's networking library): "held", once it has been
  down for the hold time and her swing is over, and "let go". The host's game then runs this module's `tick` for her
  as for its own player (`tick_joined`), the said state standing in for the key (`_held`).
- **Her crosshair.** `actionskill.crosshair_pawn` asks what the renderer drew, and the host's renderer knows nothing
  of her view. So her game picks the enemy as well, and says where it stands, again whenever it is another one and
  every `AIM_EVERY`; the host's game takes the enemy of its own that stands nearest that place (`_near`).
- **The gesture needs nothing.** A special move played through a body's component is copied to every game by the
  game itself, in every direction (measured: the host's on its own body, the host's on a joined player's, a joined
  player's on its own; the same for stopping it).
- **The scroll** is a particle system, and those are each game's own. So every game with other players in it looks
  ten times a second at which players' bodies play the gesture (`watch`), and hangs the scroll there: on her arms
  where she is that machine's own player, on her body's socket `Contract` for everyone else, as TPS does (its graph
  spawns the same system there, unturned, hidden from her). In a game of one, and for the host's own Aurelia,
  `bring_up` hangs it at once as before.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import unrealsdk
from unrealsdk.unreal import UObject, WeakPointer

from . import actionskill, dialog
from ..cryo import rules

MOVES = "Crocus_Baroness_Servant.Anims.Anim_Contract_{}"
SCROLL = "Crocus_Baroness_FX.Particles.PS_Crocus_IndenturedServitude"
SCROLL_SOCKET = "Contract1st"
SCROLL_TURN = (0, -16384, -16384)       # pitch, yaw, roll: TPS's own, from her player-events graph
BODY_SOCKET = "Contract"                # on her body, for the other players: TPS's own, and unturned there
STINGER = "Ake_Crocus_FX_Player_Baroness.Aristocracy.Ak_Play_Dlc_Crocus_FX_Baroness_Contract_Stinger"
# Her line as she offers it. (Her bank's "accept" and "refuse" are what she says to another Baroness's Contract.)
OFFER = "GD_Crocus_Dialog_Player.VOBD_Player_Huntress.VOBD_PL_Start_IndentOffer"
PLAYERS = "GD_AI_Allegiance.Allegiance_Player"
ACTION = "Melee"
PRESENT_TIME = 8.0          # TPS: ContractualObligations_PresentContract's duration
REST = 1.0                  # TPS: ContractualObligations_Cooldown's
HOLD_TIME = 0.35            # the game's own (WillowPlayerInput.ButtonHoldEventTime), where it can't be read
RANGE = 3000.0              # how far away an enemy can be shown the scroll
READ_TIME = 0.6             # how long it has to be shown it
DISMISS_TIME = 2.0          # the scroll held up at no one: the Servant is dismissed
NEAR = 400.0                # how far from where her game saw an enemy the host's own copy of it may stand
AIM_EVERY = 0.3             # her game says again where the enemy under her crosshair stands, while it shows the scroll
WATCH_EVERY = 0.1           # a game with other players looks this often at which of them hold the Contract up,
BODIES_EVERY = 2.0          # ... and this often at which bodies are players'
_DOWN = (0, 1)              # EButtonState: pressed, held (released is 2, cleared 3)
_KEY_EVERY = 1.0            # seconds between two looks at which key Melee is on
_MAY_EVERY = 0.25           # ... and at whether she may hold the Contract up, while the key is down (0.25 ms a look)
_NM_STANDALONE, _NM_CLIENT = 0, 3


@dataclass
class Offer:
    """One player's hold of the Melee key, and the scroll."""
    down_since: float | None = None      # when the key went down
    up_since: float | None = None        # when the scroll came up (None: it is down)
    scroll: WeakPointer | None = None
    rest_until: float = 0.0
    shown: WeakPointer | None = None     # the enemy it is being shown to
    shown_since: float = 0.0
    idle_since: float = 0.0              # since when it has been shown to no one
    spent: bool = False                  # this hold has done its work: nothing more until the key comes up
    allowed: bool = False                # may she hold it up? As last asked,
    asked: float = 0.0                   # then
    keys: tuple[str, ...] = ()
    keys_read: float = 0.0
    slots: tuple[int, ...] = ()
    told: bool = False                   # in a joined game: the host has been told that the key is held


@dataclass
class Signed:
    """An enemy that serves her, and the side it was on when it signed."""
    pawn: WeakPointer
    side: WeakPointer | None


@dataclass
class Joined:
    """A joined Aurelia's key and crosshair, as her own game has told the host's."""
    ref: WeakPointer                     # her controller, as the host has it
    down: bool = False                   # her key is held
    shown: WeakPointer | None = None     # the enemy under her crosshair (the host's own copy of it)


@dataclass
class Hung:
    """A scroll this game has hung on a player's body because it plays the gesture (`watch`)."""
    pawn: WeakPointer
    scroll: WeakPointer | None
    missed: int = 0                      # looks in a row at which it played neither move


_offers: dict[str, Offer] = {}
_servants: dict[str, Signed] = {}            # her controller's path -> her enemy Servant
_signers: dict[str, WeakPointer] = {}        # her controller's path -> the player who signed her Contract (Signing)
_let_go: dict[str, str] = {}                 # her controller's path -> the controller of the Servant she let go
_joined: dict[str, Joined] = {}              # on the host: a joined Aurelia's controller -> what her game has said
_hung: dict[str, Hung] = {}                  # a player's body -> the scroll this game hung on it
_bodies: list[WeakPointer] = []              # the players' bodies in this game, as last listed
_looked = {"bodies": 0.0, "moves": 0.0}
_said: set[str] = set()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] contract: {msg}")


def _once(key: str, msg: str) -> None:
    if key not in _said:
        _said.add(key)
        _log(msg)


def _find(cls: str, path: str) -> Any:
    """Looked up each time (when the scroll comes up or goes down, at a signing): nothing of the game's is kept."""
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _path(obj: Any) -> str:
    return obj._path_name() if obj is not None else ""


# --- the enemy Servant -------------------------------------------------------------------------------------------
def servant(her: Any) -> UObject | None:
    """Her enemy Servant's pawn, while it lives."""
    signed = _servants.get(_path(her))
    pawn = signed.pawn() if signed is not None else None
    if pawn is None or pawn.bDeleteMe or pawn.Controller is None or pawn.GetHealth() <= 0:
        if signed is not None:
            del _servants[_path(her)]
        return None
    return pawn


def mind(her: Any) -> UObject | None:
    """Her enemy Servant's controller: who the engine names for its hits and its kills."""
    pawn = servant(her)
    return pawn.Controller if pawn is not None else None


def can_sign(her: Any, pawn: Any) -> bool:
    """An enemy of hers, in play, that is no boss and nobody's Servant yet. "Boss" is the mod's full boss list
    (`cryo.rules.is_boss`), not BL2's native `IsBoss` alone - that flag is set on only ~12 classes, so BNK3R and
    most story/DLC/raid bosses are not flagged and would otherwise be signable."""
    mine = her.Pawn if her is not None else None
    if pawn is None or mine is None or pawn.bDeleteMe or pawn.Controller is None or pawn.GetHealth() <= 0:
        return False
    if any(signed.pawn() == pawn for signed in _servants.values()) or rules.is_boss(pawn):
        return False
    return str(getattr(pawn.GetOpinion(mine), "name", "")) == "OPINION_Enemy"


def sign(her: Any, pawn: Any) -> bool:
    """`pawn` signs her Contract. A Servant she has already is let go for it."""
    side = _find("PawnAllegiance", PLAYERS)
    if side is None or not can_sign(her, pawn):
        return False
    dismiss(her)
    was = pawn.GetObjectAllegiance()
    pawn.SetAllegiance(side)
    pawn.ThoughtlockMaster = her
    _servants[_path(her)] = Signed(WeakPointer(pawn), WeakPointer(was) if was is not None else None)
    stinger = _find("AkEvent", STINGER)
    if stinger is not None:
        pawn.PlayAkEvent(stinger)
    return True


def dismiss(her: Any) -> bool:
    """She lets her enemy Servant go: it lives, on the side it was on when it signed (an enemy again). contract.py
    hears of it through `let_go`. True if there was one."""
    key = _path(her)
    signed = _servants.get(key)
    pawn = servant(her)
    _servants.pop(key, None)
    if pawn is None or signed is None:
        return False
    try:
        pawn.ThoughtlockMaster = None
        side = signed.side() if signed.side is not None else None
        side = side if side is not None else pawn.GetDefaultAllegiance()
        if side is not None:
            pawn.SetAllegiance(side)
    except Exception as ex:  # noqa: BLE001 - whatever side it is left on, it is no longer counted as hers
        _once(f"dismiss:{type(ex).__name__}", f"a Servant couldn't be let go: {type(ex).__name__}: {ex}")
    _let_go[key] = _path(pawn.Controller)
    return True


def let_go(her: Any) -> str:
    """The controller of the Servant she has let go since this was last asked ("" if none)."""
    return _let_go.pop(_path(her), "")


# --- the player who signed (Contract Mode "Signing") ----------------------------------------------------------------
def signer(her: Any) -> UObject | None:
    """The player who signed her Contract (a controller), while it is in the game."""
    ref = _signers.get(_path(her))
    who = ref() if ref is not None else None
    if who is None or who.bDeleteMe:
        if ref is not None:
            del _signers[_path(her)]
        return None
    return who


def sign_player(her: Any, who: Any) -> bool:
    """`who`, a player, signs her Contract: the scroll goes down, and one who had signed before is let go for it."""
    if her is None or who is None or who == her:
        return False
    key = _path(her)
    before = signer(her)
    if before is not None and before != who:
        _let_go[key] = _path(before)
    _signers[key] = WeakPointer(who)
    offer = _offers.get(key)
    if offer is not None and offer.up_since is not None:
        offer.spent = True
        put_down(her)
    stinger = _find("AkEvent", STINGER)
    if stinger is not None and her.Pawn is not None:
        her.Pawn.PlayAkEvent(stinger)
    return True


def unsign(her: Any, path: str | None = None) -> bool:
    """Her Contract with the player who signed it is over (with `path`: only if that is the one). True if it was."""
    key = _path(her)
    ref = _signers.get(key)
    if ref is None:
        return False
    who = ref()
    if path is not None and (who is None or _path(who) != path):
        return False
    del _signers[key]
    return True


# --- the key --------------------------------------------------------------------------------------------------------
def _is_joined(pc: Any) -> bool:
    """A player at another machine, as the host's game has it: a controller without an input of its own."""
    return pc.PlayerInput is None


def heard(pc: Any, down: bool, point: Any = None) -> None:
    """On the host: a joined Aurelia's own game says that her Melee key is held (or let go), and where the enemy
    under her crosshair stands (None: nobody is there)."""
    key = _path(pc)
    joined = _joined.get(key)
    if joined is None:
        if not down:
            return
        joined = _joined[key] = Joined(WeakPointer(pc))
    joined.down = bool(down)
    enemy = _near(pc, point) if down and point is not None else None
    joined.shown = WeakPointer(enemy) if enemy is not None else None


def _near(her: Any, point: Any) -> UObject | None:
    """The host's own copy of the enemy her game saw at `point`: the nearest one that can sign, within NEAR (the two
    games' copies of a running enemy stand a step apart)."""
    try:
        x, y, z = (float(value) for value in point)
    except (TypeError, ValueError):
        return None
    best, best_gap = None, NEAR * NEAR
    for pawn in actionskill._pawns(her):                        # noqa: SLF001 - the crosshair's own list of bodies
        where = pawn.Location
        gap = (where.X - x) ** 2 + (where.Y - y) ** 2 + (where.Z - z) ** 2
        if gap < best_gap and actionskill._enemy(pawn) is not None and can_sign(her, pawn):     # noqa: SLF001
            best, best_gap = pawn, gap
    return best


def _held(pc: Any, offer: Offer, now: float) -> bool:
    """Is her Melee key down? Looked up once a second (she may bind another), read from its place every frame. A
    joined player's, on the host: what her own game has said."""
    inp = pc.PlayerInput
    if inp is None:
        joined = _joined.get(_path(pc))
        return joined is not None and joined.down
    buttons = inp.Buttons
    if now - offer.keys_read >= _KEY_EVERY or any(i >= len(buttons) for i in offer.slots):
        offer.keys_read = now
        keys = {str(inp.GetKeyForAction(ACTION, only_keys, False)) for only_keys in (True, False)} - {"None"}
        offer.keys = tuple(sorted(keys))
        offer.slots = tuple(i for i, button in enumerate(buttons) if str(button.ButtonName) in keys)
    return any(int(buttons[i].State) in _DOWN for i in offer.slots)


def _hold_time(pc: Any) -> float:
    inp = pc.PlayerInput
    if inp is None:
        return 0.0                              # a joined player's own game has waited it out before it said so
    held = float(inp.ButtonHoldEventTime)
    return held if held > 0.0 else HOLD_TIME


# --- the scroll -----------------------------------------------------------------------------------------------------
def _move(name: str) -> Any:
    return _find("SpecialMoveDefinition", MOVES.format(name))


def presenting(pc: Any) -> bool:
    offer = _offers.get(_path(pc))
    return offer is not None and offer.up_since is not None


def _hang(pawn: Any, first_person: bool) -> UObject | None:
    """The scroll on her: from her arms for the player who is her, from her body for everyone else."""
    system = _find("ParticleSystem", SCROLL)
    mesh = getattr(pawn, "Arms" if first_person else "Mesh", None)
    world = pawn.WorldInfo if pawn is not None else None
    pool = world.MyEmitterPool if world is not None else None
    if system is None or mesh is None or pool is None:
        return None
    pitch, yaw, roll = SCROLL_TURN if first_person else (0, 0, 0)
    turn = unrealsdk.make_struct("Rotator", Pitch=pitch, Yaw=yaw, Roll=roll)
    scroll = pool.SpawnEmitterMeshAttachment(system, mesh, SCROLL_SOCKET if first_person else BODY_SOCKET, True,
                                             unrealsdk.make_struct("Vector"), turn)
    if scroll is not None and first_person:
        scroll.SetRotation(turn)
        scroll.SetInWorldForeground(True)
    return scroll


def _take_away(scroll: Any) -> None:
    if scroll is not None:
        scroll.DeactivateSystem()
        scroll.KillParticlesForced()


def bring_up(pc: Any, now: float | None = None) -> bool:
    """Her hand comes up with the Contract. False where her files have none of it (an older build). A joined
    Aurelia's (on the host): her hand only; `watch` hangs the scroll in each game, hers among them."""
    now = time.monotonic() if now is None else now
    offer = _offers.setdefault(_path(pc), Offer())
    pawn = pc.Pawn
    moves = getattr(pawn, "SMComponent", None)
    start, loop = _move("Start"), _move("Loop")
    if moves is None or start is None or loop is None:
        _once("moves", "the Contract's gesture isn't in her files: nothing to hold up")
        return False
    moves.Play(start, 1.0, 0.0, "None", None, None)
    moves.Queue(loop, 1.0, 0.0, "None", None, None)
    if not _is_joined(pc):
        scroll = _hang(pawn, True)
        if scroll is not None:
            offer.scroll = WeakPointer(scroll)
    offer.up_since = offer.idle_since = now
    offer.shown = None
    dialog.say(pawn, OFFER)
    return True


def put_down(pc: Any, now: float | None = None) -> None:
    now = time.monotonic() if now is None else now
    offer = _offers.get(_path(pc))
    if offer is None or offer.up_since is None:
        return
    offer.up_since, offer.shown = None, None
    offer.rest_until = now + REST
    scroll = offer.scroll() if offer.scroll is not None else None
    offer.scroll = None
    _take_away(scroll)
    pawn = pc.Pawn
    moves = getattr(pawn, "SMComponent", None) if pawn is not None else None
    if moves is None:
        return
    start, loop, stop = _move("Start"), _move("Loop"), _move("Stop")
    for move in (start, loop):
        if move is not None and moves.IsPlaying(move):
            moves.Stop(move, True, True)
    if stop is not None:
        moves.Play(stop, 1.0, 0.0, "None", None, None)


def _within(mine: Any, pawn: Any) -> bool:
    a, b = mine.Location, pawn.Location
    return (a.X - b.X) ** 2 + (a.Y - b.Y) ** 2 + (a.Z - b.Z) ** 2 <= RANGE * RANGE


def _shown(pc: Any) -> UObject | None:
    """The enemy she is showing the scroll to: the one under her crosshair, if it is near enough and can sign. A
    joined player's, on the host: the one her own game has named."""
    if _is_joined(pc):
        joined = _joined.get(_path(pc))
        pawn = joined.shown() if joined is not None and joined.shown is not None else None
    else:
        pawn = actionskill.crosshair_pawn(pc)
    mine = pc.Pawn
    if pawn is None or mine is None or not can_sign(pc, pawn) or not _within(mine, pawn):
        return None
    return pawn


def tick(pc: Any, on: bool, may: Callable[[Any], bool], now: float | None = None, enemies: bool = True) -> None:
    """Once a frame for each player's controller. `on`: the mode is one in which she holds the Contract up. `may`:
    whether she may hold it up now (hers the skill, alive, on foot), asked only while her key is down. `enemies`:
    it is shown to an enemy, who signs (Control an Enemy); without, it is held up for a player to sign by a melee
    (Signing: contract.py), and nothing here ends that hold but its time."""
    now = time.monotonic() if now is None else now
    key = _path(pc)
    offer = _offers.get(key)
    if offer is None:
        if not on:
            return
        offer = _offers[key] = Offer()
    held = on and _held(pc, offer, now)
    if held and now - offer.asked >= _MAY_EVERY:
        offer.allowed, offer.asked = bool(may(pc)), now
    if not (held and offer.allowed):
        offer.down_since, offer.spent = None, False
        if not held:
            offer.asked = 0.0                    # the next press asks at once
        if offer.up_since is not None:
            put_down(pc, now)
        return
    if offer.down_since is None:
        offer.down_since = now
    if offer.spent:
        return
    if offer.up_since is None:
        # (A joined player's swing is her own game's to wait for: it has, before it said the key is held.)
        if (now - offer.down_since >= _hold_time(pc) and now >= offer.rest_until
                and (_is_joined(pc) or not pc.bPerformingMeleeAttack) and not bring_up(pc, now)):
            offer.spent = True
        return
    if now - offer.up_since > PRESENT_TIME:
        offer.spent = True
        put_down(pc, now)
        return
    if not enemies:
        return
    enemy = _shown(pc)
    if enemy is None:
        offer.shown = None
        if servant(pc) is not None and now - offer.idle_since >= DISMISS_TIME:
            dismiss(pc)
            offer.spent = True
            put_down(pc, now)
        return
    offer.idle_since = now
    if offer.shown is None or offer.shown() != enemy:
        offer.shown, offer.shown_since = WeakPointer(enemy), now
    elif now - offer.shown_since >= READ_TIME:
        sign(pc, enemy)
        offer.spent = True
        put_down(pc, now)


# --- with other players ---------------------------------------------------------------------------------------------
def any_joined() -> bool:
    """On the host: has a joined Aurelia's game said anything that `tick_joined` has yet to act on?"""
    return bool(_joined)


def tick_joined(on: bool, may: Callable[[Any], bool], now: float, enemies: bool = True) -> None:
    """On the host, once a frame: `tick` for every joined Aurelia whose own game has said that her key is held. (One
    that has let go is ticked once more, which puts her scroll down, and is then forgotten until her game speaks
    again.)"""
    for key, joined in list(_joined.items()):
        her = joined.ref()
        if her is None or her.bDeleteMe:
            del _joined[key]
            _offers.pop(key, None)
            continue
        tick(her, on, may, now, enemies)
        if not joined.down:
            del _joined[key]


def _place(pawn: Any) -> list[int] | None:
    if pawn is None:
        return None
    where = pawn.Location
    return [round(where.X), round(where.Y), round(where.Z)]


def _aimed(pc: Any) -> UObject | None:
    """In her own game: the enemy under her crosshair, within the scroll's range. (Whether it can sign is the
    host's to say: an enemy's side and its controller are the host's game's.)"""
    pawn, mine = actionskill.crosshair_pawn(pc), pc.Pawn
    return pawn if pawn is not None and mine is not None and _within(mine, pawn) else None


def report(pc: Any, on: bool, may: Callable[[Any], bool], send: Callable[[bool, Any], None],
           now: float | None = None) -> None:
    """In a joined game, once a frame, for this machine's own player: her key and her crosshair, told to the host
    (`send(down, place)`), whose game runs her Contract. "Held" is said once the key has been down for the game's
    hold time and her swing is over, "let go" when it comes up; a tap says nothing. While her hand is up (the host's
    game raises it, and the game copies the gesture here), the place of the enemy under her crosshair is said again
    whenever it is another one, and every AIM_EVERY. `on`, `may`: as for `tick`."""
    now = time.monotonic() if now is None else now
    key = _path(pc)
    offer = _offers.get(key)
    if offer is None:
        if not on:
            return
        offer = _offers[key] = Offer()
    held = on and _held(pc, offer, now)
    if held and now - offer.asked >= _MAY_EVERY:
        offer.allowed, offer.asked = bool(may(pc)), now
    if not (held and offer.allowed):
        offer.down_since = None
        if not held:
            offer.asked = 0.0
        if offer.told:
            offer.told, offer.shown = False, None
            send(False, None)
        return
    if offer.down_since is None:
        offer.down_since = now
    first = not offer.told
    if first:
        if now - offer.down_since < _hold_time(pc) or pc.bPerformingMeleeAttack:
            return
        offer.told = True
    elif _path(pc.Pawn) not in _hung:
        return                                  # her hand isn't up (yet, or any more): nothing is being shown
    enemy = _aimed(pc)
    before = offer.shown() if offer.shown is not None else None
    if not first and enemy == before and (enemy is None or now - offer.shown_since < AIM_EVERY):
        return
    offer.shown, offer.shown_since = (WeakPointer(enemy) if enemy is not None else None), now
    send(True, _place(enemy))


def _player_bodies(pc: Any) -> list[WeakPointer]:
    """The players' bodies in this game. The host has every player's controller, and asks those; a joined game has
    only its own, and goes through the level's bodies (a crowd's among them: hence only every BODIES_EVERY)."""
    world = pc.WorldInfo
    gri = world.GRI if world is not None else None
    if gri is not None and int(world.NetMode) != _NM_CLIENT:
        bodies = [getattr(pri.Owner, "Pawn", None) for pri in gri.PRIArray if pri is not None and pri.Owner is not None]
    else:
        bodies = actionskill._pawns(pc)                         # noqa: SLF001 - the crosshair's own list of bodies
    return [WeakPointer(pawn) for pawn in bodies if pawn is not None and pawn.Class.Name == "WillowPlayerPawn"]


def watch(pc: Any, now: float | None = None) -> None:
    """In a game with other players, once a frame (it looks every WATCH_EVERY): a player's body that plays the
    Contract's gesture has the scroll here, from her arms if she is this machine's own player, from her body
    otherwise. The host's own Aurelia is left out: `bring_up` and `put_down` have hers. The gesture runs from Start
    into Loop, so a body is taken to have stopped only at the second look that finds neither."""
    now = time.monotonic() if now is None else now
    if now - _looked["moves"] < WATCH_EVERY:
        return
    _looked["moves"] = now
    world = pc.WorldInfo
    mode = int(world.NetMode) if world is not None else _NM_STANDALONE
    start, loop = _move("Start"), _move("Loop")
    if mode == _NM_STANDALONE or start is None or loop is None:
        if _hung:
            unhang()
        return
    if now - _looked["bodies"] >= BODIES_EVERY:
        _looked["bodies"] = now
        _bodies[:] = _player_bodies(pc)
    mine = pc.Pawn
    seen = set()
    for ref in _bodies:
        pawn = ref()
        if pawn is None or pawn.bDeleteMe or (pawn == mine and mode != _NM_CLIENT):
            continue
        key = _path(pawn)
        seen.add(key)
        moves = pawn.SMComponent
        hung = _hung.get(key)
        if moves is not None and (moves.IsPlaying(loop) or moves.IsPlaying(start)):
            if hung is None:
                scroll = _hang(pawn, pawn == mine)
                _hung[key] = Hung(WeakPointer(pawn), WeakPointer(scroll) if scroll is not None else None)
            else:
                hung.missed = 0
        elif hung is not None:
            hung.missed += 1
            if hung.missed >= 2:
                unhang(key)
    for key in [k for k in _hung if k not in seen]:
        unhang(key)                             # the body is gone, or is no longer among the players'


def unhang(key: str | None = None) -> None:
    """A scroll `watch` hung is taken away (all of them: no key)."""
    for one in ([key] if key is not None else list(_hung)):
        hung = _hung.pop(one, None)
        if hung is not None and hung.scroll is not None:
            try:
                _take_away(hung.scroll())
            except Exception as ex:  # noqa: BLE001 - a scroll that went with its body is gone already
                _once(f"unhang:{type(ex).__name__}", f"a scroll couldn't be taken away: {type(ex).__name__}: {ex}")


def new_map() -> None:
    """A map's enemies and her pawn's components are gone with it. (A player who signed stays: `signer` asks
    whether its controller is still there.) What a joined player's game has said goes too: it says it again if her
    key is still down, having forgotten in the same moment what it told."""
    _offers.clear()
    _servants.clear()
    _let_go.clear()
    _joined.clear()
    _hung.clear()
    _bodies.clear()
    _looked["bodies"] = 0.0


def stop() -> None:
    """The mod is switched off: every scroll down, every enemy Servant an enemy again."""
    unhang()
    _joined.clear()
    _bodies.clear()
    for key in list(_offers):
        try:
            put_down(unrealsdk.find_object("WillowPlayerController", key))
        except Exception:  # noqa: BLE001, S110 - a controller that is gone holds no scroll
            pass
    _offers.clear()
    for key in list(_servants):
        try:
            dismiss(unrealsdk.find_object("WillowPlayerController", key))
        except Exception:  # noqa: BLE001, S110
            pass
    _servants.clear()
    _signers.clear()
    _let_go.clear()
