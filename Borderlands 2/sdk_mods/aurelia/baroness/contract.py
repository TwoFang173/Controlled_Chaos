"""The Contract: Contractual Aristocracy's Master/Servant bond (M5 item 7; RESEARCH.md §6.11, §6.14, §7).

TPS: Aurelia holds Melee to present a Contract, and an ally who melees her signs it and becomes her Servant. Two helper
skills carry the bond, `ContractualObligations_Master` on her and `..._Servant` on the ally, each pointing at the other
through instance data ("Servant" and "Master"). The rest of her tree hangs off them (read with tools/bpdgraph.py):
- Master-side effects aimed at the "Servant" instance data: Valet's reload speed, All Glory's crit damage, Protect
  Your Assets' shield and health;
- the Servant graph's events: its kills give her Valet stacks and heal her (Keep Your Chin Up); its hits mark the enemy
  for All Glory and set it up for Excellent Shot, Madam;
- the Master graph's events: her kills turn Valet into Glory and heal and refill the Servant (Keep Your Chin Up, You
  First); an enemy meleeing her is marked for Save the Queen, which the Servant's next hit consumes;
- `ContractualObligations_EndTheContract` ends it (the Master goes down or off, the Servant bleeds out): Valet, Glory
  and Duchess stacks are lost.

Here (decided 2026-09-30, §6.11; the settings 2026-10-04, §6.40, and as sliders 2026-10-05, §6.60):
- **Binding is automatic** in Contract Mode "Auto". The host binds contracts every second, partners per "Servants";
  `skillpatches.py` keeps her melee button hers.
- **Or it is signed, just like TPS** ("Signing", 0.4.18; signing.py, RESEARCH.md §6.70): she holds up the Contract,
  and a player who melees her then is her Servant, the one partner of that Contract, until either dies or leaves,
  or another player signs. The melee is seen where the host deals it (her pawn's `TakeDamage`), and BL2's
  slap-to-duel is answered "no" while she holds the scroll up.
- **Or an enemy serves** ("Contract Mode", 0.4.15; signing.py): she holds up the Contract, and the enemy she shows it
  to is her Servant until it dies or she lets it go (0.4.16: it is then an enemy again, and that Contract over as
  with a death). Then the other players are not bound. Here it is one more partner: its controller where a
  partner's would be, which is who the engine names for its hits and kills, and whom her instance data can name for
  the stat effects as well.
- **Who gets how much of which side is four sliders** (the user, 2026-10-05), in percent: the Master's bonuses for
  the Master and for a Servant, the Servant's bonuses for the Master and for a Servant. All at 100, the default,
  everyone in the Contract has both sides in full; TPS's own rule is 100, 0, 0, 100. Without a partner she has her
  own two all the same: the Contract holds for her alone. `shares()` turns them into four numbers: her Master side,
  her Servant side, a partner's Servant side, a partner's Master side. Until 0.4.13 two settings chose among three
  such rules (all buffs, 60% of all, TPS's), one with a partner and one without; `adopt` reads them. In 0.4.14 and
  0.4.15 a setting, Solo, said whether she had a Contract alone: the user had it taken out (2026-10-05: "Don't call
  Aurelia her own servant"), and no text of the mod's says that of her.
- **TPS's Master helper runs on her** as it is: her weapon damage, the IsMaster marker Protect Your Assets checks, and
  its graph (Glory from Valet on her kills, Save the Queen marks on enemies that melee her, Duchess's reset).
- **The Master side's stat effects are copies too**, hers at her share and a partner's at the partner's. TPS's own
  (on the helper and on her tree's skills) are aimed at no one, once, before any save is read (`prepare`): a share
  can't be taken off an effect that runs at full strength, because BL2 divides by a negative scale modifier rather
  than subtracting it (measured 2026-10-04: -40% beside a +15% bonus left +8.5%, not +9%, and more is lost the more
  her gear adds).
- **The Servant's side is Python**, a partner's and her own share of it alike. TPS's can't run in BL2: its graph
  holds one Master and one Servant per player, so it can't give one player both sides (its events then feed each
  other) nor serve several Aurelias; and BL2's behaviour kernel runs some of her graphs into native loops. It hung on
  the first hit with both sides on her and again when EndTheContract ran (2026-10-01; same spin both times). For
  each one who has the Servant's side (a "link" below: a partner, or she herself):
  - its stat effects are copies of her skills' Servant-side effects (and the Servant helper's shield), aimed at it
    through its own instance data slot on her ("Servant2".., or herself), at the link's share;
  - the graph events are Python with TPS's numbers (graph variables decoded with tools/bpdgraph.py): its hits mark for
    All Glory and set up Excellent Shot, Madam (her later hit deals 9 x player skill damage as cryo) and consume Save the
    Queen marks (3 x rank x player skill damage, cryo); its kills give her Valet stacks and heal her; her kills heal and
    refill it (Keep Your Chin Up, You First).
  A player with the Master's side counts as a Master in those events: its hits consume a Set Up, an enemy that melees
  it is marked for Save the Queen, its kills heal and refill those with the Servant's side. The skill ranks, the skill
  damage and the Valet stacks are always hers.
  Her "Servant" instance data stays empty, so the Master graph's own Servant parts do nothing. Our damage and healing
  never feed back into the handlers here: skill damage doesn't count as a hit.
- **EndTheContract's graph is off** (skillpatches): `end()` does its job.

Co-op: all of this runs on the host, for every Aurelia in the game; the host's options apply. Since 0.5.4 a joined
Aurelia's own game does three things for it (RESEARCH.md §6.79), the first two over the SDK's networking library:
- it tells the host's game of her Melee key and her crosshair (`_key`; signing.py's `report` and `tick_joined`), so
  that she can hold the Contract up as the host's own Aurelia can;
- it asks the host's game for the Contract's settings (`_ask`, answered by `_rules`, and told again when the host
  changes one), and writes Contractual Obligations' card from those, not from its own;
- it hangs the scroll on whoever plays the gesture (signing.py's `watch`; every game with other players does).
"""

from __future__ import annotations

import copy
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import unrealsdk
from mods_base import NestedOption, SliderOption, SpinnerOption, get_pc, hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WeakPointer, WrappedStruct

from .. import cryo
from ..core import actors, calls, maps
from . import behaviours, roster, signing, skilldamage

try:
    import networking       # the SDK's own library: messages between the players' games
except ImportError:         # an SDK without it: a joined Aurelia's key stays unseen, and her card is her own game's
    networking = None

SKILLS = "Crocus_Baroness_Servant.Skills."
MISC = "Crocus_Baroness_Servant.Misc."
GRADES = "Crocus_Baroness_Servant.SkillGradeModifiers."
SOUNDS = "Ake_Crocus_FX_Player_Baroness.Aristocracy.Ak_Play_Dlc_Crocus_"
MASTER = SKILLS + "ContractualObligations_Master"
END = SKILLS + "ContractualObligations_EndTheContract"
GLORY_MARK = SKILLS + "AllGloryToTheMaster_DamagedByServant"
QUEEN_MARK = SKILLS + "SaveTheQueen_Marked"
LOST_STACKS = ("Att_Valet_Stacks", "Att_AllGloryToTheMaster_Stacks", "Att_Duchess_Stacks")   # EndTheContract's resets

# The Servant side of her stats, copied for each Servant: source skill -> its effects aimed at the Servant. The Servant
# helper's own effect (shield capacity) is aimed at the Servant it runs on.
SERVANT_EFFECTS = {
    "ContractualObligations_Servant": (0,),
    "AllGloryToTheMaster": (2,),
    "ProtectYourAssets": (1, 3),
    "Valet": (3,),
}
# The Master side of her stats (read in game 2026-10-04): the helper's gun damage, All Glory's critical hit damage,
# Protect Your Assets' shield and health, Valet's reload speed, Duchess's accuracy. TPS's own are aimed at no one
# (NO_ONE, `prepare`); copies give her her share and a partner its own.
MASTER_EFFECTS = {
    "ContractualObligations_Master": (0,),
    "AllGloryToTheMaster": (1,),
    "ProtectYourAssets": (0, 2),
    "Valet": (2,),
    "Duchess": (0,),
}
SIDES = {"Servant": SERVANT_EFFECTS, "Master": MASTER_EFFECTS}
NO_ONE = "AureliaNoOne"       # instance data nobody sets: an effect aimed at it reaches no one
HELPERS = ("ContractualObligations_Servant", "ContractualObligations_Master")     # no rank of their own: 1
COPIES = "GD_AureliaContract.Skills"
SLOTS = ("Servant2", "Servant3", "Servant4")     # her instance data naming partners (4 players at most)

TARGETS = ("All non-Aurelias", "Closest non-Aurelia")       # short, to fit BL2's options menu next to their label
MODES = ("Auto", "Control an Enemy", "Signing")             # the user's names (2026-10-05)
AUTO, CONTROL, SIGNING = MODES
# What a settings file of an older release holds. From 0.4.2 to 0.4.13 two settings, "Contract mode" (with a partner)
# and "Contract solo", each one of three rules; up to 0.4.1 one setting, "Contract mode", for both cases: partner only
# (TPS), her + partner (she has both sides herself, always), her at 60% when solo. And "Servants" could be "All
# players", other Aurelias included (dropped in 0.4.14, the user's word).
ALL, PART, STANDARD = "All Buffs for All", "60% of All Buffs", "Standard"
ALL_SOLO = "All Buffs"
OLD_MODES = {"Partner only": (STANDARD, STANDARD), "Partner only (TPS)": (STANDARD, STANDARD),
             "Her + partner": (ALL, ALL_SOLO), "Her + partner, always": (ALL, ALL_SOLO),
             "Her 60% if solo": (STANDARD, PART), "Her at 60% when solo": (STANDARD, PART)}
# The old rules as the four sliders: Master's for Master, Master's for Servant, Servant's for Master, Servant's for
# Servant.
OLD_SHARES = {ALL: (100, 100, 100, 100), PART: (60, 60, 60, 60), STANDARD: (100, 0, 0, 100)}
OLD_TARGETS = {"All players": TARGETS[0], "All other players": TARGETS[0], "All other non-Aurelia players": TARGETS[0],
               "Closest non-Aurelia player": TARGETS[1]}
OLD_KEYS = ("Contract mode", "Contract solo", "Auto-contract targets")
CLOSER_BY = 0.8           # "closest" switches only to a partner nearer than this share of the current one's distance

# Her graphs' numbers (tools/bpdgraph.py, BPD variable data).
ESM_DAMAGE = 9.0          # Excellent Shot, Madam: 9 x player skill damage, cryo
ESM_TIMEOUT = 30.0        # a Set Up lasts this long (ESM_Timeout)
ESM_REST = 2.5            # after a proc the pair rests, then closes
ESM_SETTLE = 0.5          # a fresh Set Up ignores hits this long (IgnoreDamageEvent)
ESM_REFRESH = 3.0         # another Servant's hit renews the Set Up at most this often (AllowTimeReset)
STQ_DAMAGE = 3.0          # Save the Queen: 3 x rank x player skill damage, cryo
STQ_TIMEOUT = 30.0
STQ_REST = 5.0
# A Servant's hit is a hit by its gun, grenade, melee or shield; never skill damage (ours included) or damage over time.
HIT_SOURCES = ("WillowDmgSource_Bullet", "WillowDmgSource_Rocket", "WillowDmgSource_Grenade", "WillowDmgSource_Melee",
               "WillowDmgSource_Shield")
MELEE_SOURCES = ("WillowDmgSource_Melee",)
SYNC_EVERY = 1.0
ASK_TIMES = 5             # a joined Aurelia's game asks the host for the Contract's settings this often on a map, a
                          # second apart, until it is answered (a host without this release never answers)
_NM_CLIENT = 3
_RF_ROOTSET = 0x4000

class _Spinner(SpinnerOption):
    """A spinner whose saved value may be an older release's: `old` maps those to today's choices."""

    old: dict[str, str]

    def _from_json(self, value: Any) -> None:
        super()._from_json(self.old.get(str(value), value))


def _share(name: str, text: str) -> SliderOption:
    return SliderOption(name, 100, 0, 200, 5, True, description=text)


# The user's names for them (2026-10-05). The descriptions fit the options menu's three lines.
master_master = _share("Master buffs for Master", "How much of the Master's bonuses she gets while her Contract "
                       "holds, in percent. 100 is The Pre-Sequel's; 0 is none.")
master_servant = _share("Master buffs for Servant", "How much of the Master's bonuses her Servants get as well, in "
                        "percent. The Pre-Sequel gives them none (0).")
servant_master = _share("Servant buffs for Master", "How much of the Servant's bonuses she gets herself, in percent. "
                        "The Pre-Sequel gives her none (0).")
servant_servant = _share("Servant buffs for Servant", "How much of the Servant's bonuses her Servants get, in "
                         "percent. 100 is The Pre-Sequel's; 0 is none.")
SLIDERS = (master_master, master_servant, servant_master, servant_servant)
targets_option = _Spinner(
    "Auto-contract targets", TARGETS[0], list(TARGETS),       # the identifier its saved value is kept under
    display_name="Servants",
    description="Who her Contract binds, on its own: every other player who isn't Aurelia, or only the closest one.",
)
targets_option.old = OLD_TARGETS
mode_option = SpinnerOption(
    "Contract Mode", MODES[0], list(MODES), wrap_enabled=True,
    description=("Auto: it binds the other players itself. Control an Enemy: hold Melee, the enemy shown it serves "
                 "her. Signing: hold Melee, a player who melees her signs it."),
)
# A menu of its own under Aurelia (the user, 2026-10-05).
menu = NestedOption(
    "Contractual Obligations", [mode_option, *SLIDERS, targets_option],
    description="Her Contract: how she comes by a Servant, how much of each side's bonuses each of you gets, and "
                "whom it binds by itself.",
)
OPTIONS = (menu,)


def _changed(_option: Any, _value: Any) -> None:
    """One of the Contract's settings is being changed: the Contract is brought up to date at her next tick, not
    within the second (and the joined Aurelias' games are told of it then)."""
    _state["synced"] = 0.0
    _state["changed"] = 1.0


for _option in (mode_option, *SLIDERS, targets_option):
    _option.on_change_while_enabled = _changed


def adopt(old: Any) -> bool:
    """The Contract's settings of 0.4.13 and older, as they were kept beside her other options (`OLD_KEYS`). Two
    rules, one with a partner and one alone, become one set of sliders: a Servant's two are the rule with a partner's,
    and her own two are what she had alone, so that alone, as most play, nothing changes (where the two rules
    differed she now has that with a partner as well). Standard alone was no Contract without a partner: no setting
    says that any more (0.4.16), so her two are the rule with a partner's then, and she has them alone as well. True
    if there was anything to read."""
    if not isinstance(old, dict) or not any(key in old for key in OLD_KEYS):
        return False
    mode, solo = old.get("Contract mode"), old.get("Contract solo")
    if mode is not None or solo is not None:
        pair = OLD_MODES.get(str(mode))
        if pair is not None:                                  # 0.4.1 and older: the one setting decided both
            mode, solo = pair if solo is None else (pair[0], solo)
        mode = str(mode) if str(mode) in OLD_SHARES else ALL
        solo = str(solo) if str(solo) in (ALL_SOLO, PART, STANDARD) else ALL_SOLO
        partner = OLD_SHARES[mode]
        alone = partner if solo == STANDARD else OLD_SHARES[PART if solo == PART else ALL]
        for option, value in zip(SLIDERS, (alone[0], partner[1], alone[2], partner[3]), strict=True):
            option.value = value
    if "Auto-contract targets" in old:
        targets_option._from_json(old["Auto-contract targets"])      # noqa: SLF001 - the option's own reader
    return True


def shares(partners: bool) -> tuple[float, float, float, float]:
    """Her Master side, her Servant side, a partner's Servant side and a partner's Master side, from the sliders.
    Without a partner her own two are the same. All zero: no Contract."""
    mine, their_master, own, theirs = (float(option.value) / 100.0 for option in SLIDERS)
    if partners:
        return mine, own, theirs, their_master
    return mine, own, 0.0, 0.0


# Players are held weakly: the SDK's object wrappers don't keep an object alive, and touching one the engine has freed
# crashes the game (a player who left, once garbage collection runs; the dev arena hit this with dead enemies).
@dataclass
class Link:
    """One player of a Master's Contract who has the Servant's side: a partner, or herself."""
    ref: WeakPointer        # its PlayerController
    path: str
    strength: float         # its share of the Servant's side
    slot: str               # her instance data naming it ("Servant2"..), or "" for herself
    master: float = 0.0     # a partner's share of the Master's side (hers is the Bond's)

    @property
    def servant(self) -> Any:
        return self.ref()

    def key(self) -> tuple[str, float, str]:
        return (self.path, self.strength, self.slot)


def _link(pc: Any, strength: float, slot: str, master: float = 0.0) -> Link:
    return Link(WeakPointer(pc), pc._path_name(), strength, slot, master)


@dataclass
class Bond:
    ref: WeakPointer        # her PlayerController
    share: float = 1.0      # her share of the Master's side while the Contract holds
    links: list[Link] = field(default_factory=list)
    copies: dict[str, int] = field(default_factory=dict)     # active copy path -> grade
    lost: set[str] = field(default_factory=set)              # Servants who died or left: their contract has ended

    @property
    def master(self) -> Any:
        return self.ref()

    def link_of(self, pc: Any) -> Link | None:
        return next((link for link in self.links if link.servant == pc), None)

    def master_side(self, pc: Any) -> float:
        """This player's share of the Master's side: hers, or a partner's in the "for all" modes."""
        if pc == self.master:
            return self.share if self.links else 0.0
        link = self.link_of(pc)
        return link.master if link is not None else 0.0


_bonds: dict[str, Bond] = {}
_involved: set[str] = set()       # controllers of every Master and Servant, for the damage hooks' quick check
_copies: dict[str, UObject] = {}
# What the damage hooks saw, for the next tick to act on (the hooks themselves only take notes). In a crowd that is
# a lot at once: with the Spawn Multiplier at 25x a nova kills fifteen in a frame, and each kill, handled by itself,
# took about a millisecond (a Valet stack written, a heal, a shield refill and its sound): 15 ms in that one frame
# (the regression suite's crowd, 2026-10-04). So:
# - kills are counted by killer, and each killer's are handled as one: the stacks, the heals and the refills add up;
# - a hit waits once for each attacker and enemy (a second one before the first is handled changes nothing: the first
#   sets the enemy up, or spends the Set Up, and the next would find it fresh or resting), and the hits are handled
#   oldest first for EVENT_BUDGET of a frame, the rest in the next;
# - an enemy waits as a weak pointer: it may be gone, and freed, by the time its hit is handled.
EVENT_BUDGET = 0.002          # seconds
MAX_WAITING = 400             # hits; more than this are not noted (it never got near: forty enemies under fire, forty)
_events: deque[tuple] = deque()                     # (kind, who (weak), the enemy (weak), when, its key in _waiting)
_waiting: set[tuple[str, str]] = set()              # (attacker, enemy) of the hits in _events
_kills: dict[str, list[Any]] = {}                   # killer -> [its controller (weak), kills since the last tick]
_setups: dict[tuple[str, str], tuple[float, float]] = {}   # (master, enemy) -> (time, strength)
_esm_rest: dict[tuple[str, str], float] = {}
_stq_marks: dict[tuple[str, str], float] = {}
_stq_rest: dict[tuple[str, str], float] = {}
# What `sync` looks up once a second, for the tick to go by: "joined": this is a joined game (another machine's);
# "hers": ... and this machine's player is an Aurelia; "others": there are other players in this game. And between
# the games: "asked": how often this game has asked the host for its settings on this map; "answered": the host has
# said them on this map; "changed": a setting was changed here since the joined games were last told.
_state = {"synced": 0.0, "joined": 0.0, "hers": 0.0, "others": 0.0, "asked": 0.0, "answered": 0.0, "changed": 0.0}
_host_rules: dict[str, Any] = {}    # in a joined game: the host's Contract settings (mode, values, targets), once said
_askers: set[int] = set()           # on the host: the players (their PlayerID) whose games have asked for them


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] contract: {msg}")


def _find(cls: str, path: str) -> Any:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> UObject:
    flags = int(obj.ObjectFlags)
    if not flags & _RF_ROOTSET:
        obj.ObjectFlags = flags | _RF_ROOTSET
    return obj


def _path(obj: Any) -> str:
    return obj._path_name() if obj is not None else ""


def _skill(path: str) -> Any:
    return _find("SkillDefinition", path)


def _manager(pc: Any) -> Any:
    return pc.GetSkillManager()


def _inherits(obj: Any, cls: str) -> bool:
    return obj is not None and obj.Class._inherits(unrealsdk.find_class(cls))


_source_kinds: dict[tuple[str, tuple[str, ...]], bool] = {}     # (a damage source class, the names asked) -> is one


def _is_source(source: Any, names: tuple[str, ...]) -> bool:
    """Is this damage source class one of `names`, or made from one? Asked at every hit: a class is looked through
    once (its line of parents, a read each), and remembered by its name."""
    key = (source.Name, names)
    known = _source_kinds.get(key)
    if known is None:
        known = False
        cls = source
        while cls is not None:
            if cls.Name in names:
                known = True
                break
            cls = cls.SuperField
        _source_kinds[key] = known
    return known


def is_aurelia(pc: Any) -> bool:
    return pc is not None and roster.is_ours(getattr(pc, "PlayerClass", None))


def _players(pc: Any) -> list[Any]:
    """Every player's controller, in join order."""
    gri = pc.WorldInfo.GRI
    out = []
    for pri in (gri.PRIArray if gri is not None else []):
        owner = pri.Owner if pri is not None else None
        if _inherits(owner, "WillowPlayerController"):
            out.append(owner)
    return out


def _alive(pc: Any) -> bool:
    """In the game and not dead (Fight For Your Life counts as alive: TPS ends the Contract at bleed-out). A
    player's controller, or an enemy Servant's."""
    pawn = pc.Pawn if pc is not None and not pc.bDeleteMe else None
    if pawn is None or pawn.bDeleteMe:
        return False
    return not pc.IsDead() if _inherits(pc, "PlayerController") else pawn.GetHealth() > 0


def _pawn(who: Any) -> Any:
    """The body of one in a Contract, on foot: a player's, or an enemy Servant's."""
    pawn = who.Pawn if who is not None else None
    return pawn if _inherits(pawn, "WillowPawn") and not _inherits(pawn, "Vehicle") else None


def _hurt_badly(pawn: Any) -> bool:
    """In Fight For Your Life (players only: an enemy has no such state)."""
    return _inherits(pawn, "WillowPlayerPawn") and bool(pawn.IsInjured())


def _name(who: Any) -> str:
    """What to call one in a Contract in the status lines: a player's name, an enemy's pawn."""
    if who is None:
        return "?"
    pri = getattr(who, "PlayerReplicationInfo", None)
    if pri is not None and _inherits(who, "PlayerController"):
        return str(pri.PlayerName)
    return f"the enemy {who.Pawn.Name}" if who.Pawn is not None else who.Name


def _in_vehicle(pc: Any) -> bool:
    return _inherits(pc.Pawn if pc is not None else None, "Vehicle")


def _player_pawn(pc: Any) -> Any:
    pawn = pc.Pawn if pc is not None else None
    return pawn if _inherits(pawn, "WillowPlayerPawn") else None


def _grade(pc: Any, skill: str) -> int:
    """Her rank in a skill, class mod bonuses included (the graphs' SkillGradeModifiers), else the tree's."""
    modifier = _find("AttributeDefinition", GRADES + skill)
    if modifier is not None:
        return int(round(modifier.GetValue(pc)[0]))
    definition = _skill(SKILLS + skill)
    return int(pc.GetSkillGradeByDef(definition)) if definition is not None else 0


def _attr(name: str) -> Any:
    return _find("AttributeDefinition", MISC + name)


def _ak(actor: Any, name: str) -> None:
    event = _find("AkEvent", SOUNDS + name)
    if actor is not None and event is not None and not actor.bDeleteMe:
        actor.PlayAkEvent(event)


# --- the copies: her skills' effects of one side, aimed at a player, at a share --------------------------------------
def _scaled(init: Any, strength: float) -> Any:
    out = copy.copy(init)
    out.BaseValueScaleConstant = float(init.BaseValueScaleConstant) * strength
    return out


def _package(path: str) -> UObject:
    pkg = _find("Package", path)
    if pkg is None:
        outer_path, _, name = path.rpartition(".")
        pkg = unrealsdk.construct_object("Package", _package(outer_path) if outer_path else None, name)
    return _root(pkg)


def copy_skill(source: str, slot: str, strength: float, side: str = "Servant") -> UObject | None:
    """`source`'s effects of one side (the Servant's or the Master's) as a skill for the Master, aimed at her
    instance data `slot` (at herself if empty), at `strength`."""
    name = f"{source}_{side}_{slot or 'Self'}_{int(round(strength * 100))}"
    if name in _copies:
        return _copies[name]
    template = _skill(SKILLS + source)
    if template is None:
        return None
    skill = _skill(f"{COPIES}.{name}") or unrealsdk.construct_object(
        "SkillDefinition", _package(COPIES), name, 0, template)
    effects = []
    for index in SIDES[side][source]:
        effect = copy.copy(template.SkillEffectDefinitions[index])
        effect.TargetInstanceDataName = slot or "None"
        effect.BaseModifierValue = _scaled(effect.BaseModifierValue, strength)
        effect.PerGradeUpgrade = _scaled(effect.PerGradeUpgrade, strength)
        effects.append(effect)
    skill.SkillEffectDefinitions = effects
    skill.SkillName = f"{template.SkillName} (the {side}'s side, for {slot or 'her'})"
    skill.BehaviorProviderDefinition = None
    skill.DamageEvents = []
    skill.KillEvents = []
    skill.TrackedActiveSkills = []
    skill.TrackedSkillHUDSlot = 0
    skill.bSubjectToGradeRules = False
    if source == "ContractualObligations_Servant":
        skill.SkillConstraints = []
    _copies[name] = _root(skill)
    return skill


def prepare() -> int:
    """TPS's own Master-side stat effects, aimed at no one: the copies stand in for them (see the module notes).
    Once, before any save is read: an effect already applied stays as it was until its skill starts again.
    Idempotent; returns how many effects it moved."""
    moved = 0
    for source, indexes in MASTER_EFFECTS.items():
        skill = _skill(SKILLS + source)
        if skill is None:
            continue
        effects = [copy.copy(e) for e in skill.SkillEffectDefinitions]
        mine = [i for i in indexes if i < len(effects) and str(effects[i].TargetInstanceDataName) != NO_ONE]
        for index in mine:
            effects[index].TargetInstanceDataName = NO_ONE
        if mine:
            skill.SkillEffectDefinitions = effects
            moved += len(mine)
    if moved:
        _log(f"{moved} Master-side effects of TPS's skills aimed at no one; copies at each Master's share stand in")
    return moved


def _wanted_copies(bond: Bond) -> list[tuple[str, str, float, str]]:
    """The copies a bond needs: (source skill, slot, share, side). Each Servant's side; her own Master side; a
    partner's Master side, in the "for all" modes."""
    out = []
    for link in bond.links:
        out += [(source, link.slot, link.strength, "Servant") for source in SERVANT_EFFECTS]
        if link.slot and link.master > 0.0:
            out += [(source, link.slot, link.master, "Master") for source in MASTER_EFFECTS]
    if bond.links and bond.share > 0.0:
        out += [(source, "", bond.share, "Master") for source in MASTER_EFFECTS]
    return out


def _sync_copies(bond: Bond) -> None:
    her = bond.master
    mgr = _manager(her)
    wanted: dict[str, tuple[UObject, int]] = {}
    for source, slot, share, side in _wanted_copies(bond):
        rank = 1 if source in HELPERS else _grade(her, source)
        skill = copy_skill(source, slot, share, side) if rank > 0 else None
        if skill is not None:
            wanted[_path(skill)] = (skill, rank)
    for skill in _copies.values():
        if _path(skill) not in wanted and mgr.IsSkillActive(her, skill):
            mgr.DeactivateSkill(her, skill)
    bond.copies = {p: r for p, r in bond.copies.items() if p in wanted}
    for path, (skill, rank) in wanted.items():
        if not mgr.IsSkillActive(her, skill):
            mgr.ActivateSkill(her, skill, None, rank)
        elif bond.copies.get(path) != rank:
            mgr.UpdateSkillGrade(her, skill, rank)
        bond.copies[path] = rank


# --- binding --------------------------------------------------------------------------------------------------------
def _pointed(pc: Any, name: str) -> Any:
    ok, data = pc.GetInstanceData(name, [])
    return data[0].Object if ok and data else None


def _point(pc: Any, name: str, obj: Any) -> None:
    """Instance data `name` on `pc` names `obj` (or nothing)."""
    current = _pointed(pc, name)
    if current == obj:
        return
    if current is not None:
        pc.RemoveInstanceData(name)
    if obj is not None:
        pc.SetInstanceData(unrealsdk.make_struct("InstanceDataUnion", Name=name, Type=4, Object=obj,
                                                 DeleteByOwner=False), False)


def _choose(her: Any, players: list[Any], taken: set[str], current: list[Link]) -> list[Any]:
    """Her partners: in Auto the other players, per "Servants"; in Signing the player who signed; and the enemy that
    serves her, while it lives (last, so that the players keep their places among her instance data)."""
    enemy = signing.mind(her)
    enemies = [enemy] if enemy is not None else []
    if mode_option.value == AUTO:
        return _choose_players(her, players, taken, current) + enemies
    if mode_option.value == SIGNING:
        signed = signing.signer(her)
        if signed is not None and signed in players and _alive(signed) and not is_aurelia(signed):
            return [signed, *enemies]
    return enemies


def _choose_players(her: Any, players: list[Any], taken: set[str], current: list[Link]) -> list[Any]:
    others = [p for p in players if p != her and _alive(p) and not is_aurelia(p)]
    if targets_option.value == TARGETS[0]:
        return others
    free = [p for p in others if _path(p) not in taken]
    if not free or _player_pawn(her) is None:
        return []

    def distance(p: Any) -> float:
        a, b = her.Pawn.Location, p.Pawn.Location
        return ((a.X - b.X) ** 2 + (a.Y - b.Y) ** 2 + (a.Z - b.Z) ** 2) ** 0.5

    best = min(free, key=distance)
    held = next((link.servant for link in current if link.servant != her and link.servant in free), None)
    if held is not None and held in free and distance(best) >= CLOSER_BY * distance(held):
        best = held
    taken.add(_path(best))
    return [best]


def _links(her: Any, partners: list[Any]) -> tuple[float, list[Link]]:
    """Her share of the Master's side, and who has the Servant's side: her partners, and she herself where she has
    a share of it (or, alone, a share of the Master's side only: the Contract's skills want someone on the other
    side to run at all, and she stands there at nothing). No links: no Contract."""
    mine, own, theirs, their_master = shares(bool(partners))
    links = [_link(p, theirs, slot, their_master) for p, slot in zip(partners, SLOTS)]
    if own > 0.0 or (not partners and mine > 0.0):
        links.append(_link(her, own, ""))
    return mine, links


def end(bond: Bond) -> None:
    """End her contract as TPS's EndTheContract does: stacks lost, the Master helper off. Its graph is off in BL2 (it
    spun forever the moment it ran, 2026-10-01), so this is its job; she signs again at the next sync if she may."""
    her = bond.master
    if her is None or her.bDeleteMe:
        return
    for name in LOST_STACKS:
        stacks = _attr(name)
        if stacks is not None:
            stacks.SetAttributeBaseValue(her, 0.0)
    mgr = _manager(her)
    for path in (MASTER, END):                  # the Master helper's deactivation starts EndTheContract again: harmless
        skill = _skill(path)
        if skill is not None and mgr.IsSkillActive(her, skill):
            mgr.DeactivateSkill(her, skill)


def _release(bond: Bond) -> None:
    her = bond.master
    bond.links = []
    if her is None or her.bDeleteMe:
        return
    for slot in SLOTS:
        _point(her, slot, None)
    _sync_copies(bond)
    end(bond)


def _sync_bond(bond: Bond, players: list[Any], taken: set[str]) -> None:
    her = bond.master
    mgr = _manager(her)
    master, finish = _skill(MASTER), _skill(END)
    gone = signing.let_go(her)                  # asked every time: whom she let go is not kept for later
    if master is None:
        return
    if finish is not None and mgr.IsSkillActive(her, finish):
        end(bond)                               # her graph asked for the end (she went down, or the helper went off)
        return
    if mode_option.value != SIGNING:
        signing.unsign(her)                     # a signing holds in its own mode only
    if _grade(her, "ContractualObligations") < 1 or not _alive(her):
        signing.unsign(her)                     # her death ends a signed Contract for good: it has to be signed again
        if bond.links or bond.copies or mgr.IsSkillActive(her, master):
            _release(bond)
        return
    if gone and any(link.path == gone for link in bond.links):
        _release(bond)                          # she let her Servant go (an enemy, or a player for the next to sign):
        return                                  # that Contract is over, as with a death
    for link in bond.links:                     # a Servant who died or left ends the contract, as TPS's helper does
        if link.path != _path(her) and link.path not in bond.lost and not _alive(link.servant):
            bond.lost.add(link.path)
            signing.unsign(her, link.path)      # ... and one who had signed it is bound no more
            end(bond)
            return
    # A player who is back signs again; an enemy that died is not coming back, and its name may be given to another.
    bond.lost = {p for p in bond.lost if any(_path(x) == p and not _alive(x) for x in players)}
    bond.share, links = _links(her, _choose(her, players, taken, bond.links))
    for link in links:
        if link.slot:
            _point(her, link.slot, link.servant)
    for slot in SLOTS:
        if not any(link.slot == slot for link in links) and _pointed(her, slot) is not None:
            _point(her, slot, None)
    bond.links = links
    if links and not mgr.IsSkillActive(her, master):
        mgr.ActivateSkill(her, master, None, 1)
    elif not links and mgr.IsSkillActive(her, master):
        end(bond)
    _sync_copies(bond)


# Contractual Obligations' card, told the way the Contract works here (TPS's describes melee signing).
CARD_WHO = {
    TARGETS[0]: "All other players who aren't Aurelia become your [skill]Servants[-skill]",
    TARGETS[1]: "The closest player who isn't Aurelia, and doesn't serve another Aurelia yet, becomes your "
                "[skill]Servant[-skill]",
}
CARD_ENEMY = ("Hold [skill]Melee[-skill] to show your [skill]Contract[-skill] to an enemy: it becomes your "
              "[skill]Servant[-skill]. Bosses don't sign.")
CARD_SIGNING = ("Hold [skill]Melee[-skill] to present your [skill]Contract[-skill]. A player who melees you while you "
                "present it signs it, and becomes your [skill]Servant[-skill].")
CARD_BOTH = ("With a [skill]Servant[-skill], each of you gains the [skill]Master's[-skill] and the "
             "[skill]Servant's[-skill] bonuses both{}.")
CARD_ALONE = "Your own share holds without a [skill]Servant[-skill] as well."


def rules() -> tuple[str, tuple[int, ...], str]:
    """The Contract's settings that hold in this game: the mode, the four sliders, "Servants". This machine's own,
    or, in a joined game, the host's, once its game has said them."""
    if _host_rules:
        return _host_rules["mode"], _host_rules["values"], _host_rules["targets"]
    return mode_option.value, tuple(int(option.value) for option in SLIDERS), targets_option.value


def _card_shares(values: tuple[int, ...]) -> str:
    """The sliders in the card's words. TPS's own rule (100, 0, 0, 100) needs none; the same share of everything for
    everyone is one sentence, as the old settings had it."""
    if values == OLD_SHARES[STANDARD]:
        return ""
    if len(set(values)) == 1 and values[0] > 0:
        return CARD_BOTH.format("" if values[0] == 100 else f", at {values[0]}% strength")
    mine, their_master, own, theirs = values
    return (f"You gain the [skill]Master's[-skill] bonuses at {mine}% strength and the [skill]Servant's[-skill] at "
            f"{own}%; your [skill]Servants[-skill] gain the [skill]Servant's[-skill] at {theirs}% and the "
            f"[skill]Master's[-skill] at {their_master}%.")


def describe() -> None:
    """Contractual Obligations' card from the settings that hold in this game (written only when they change)."""
    skill = _skill(SKILLS + "ContractualObligations")
    if skill is None:
        return
    mode, values, targets = rules()
    modes = " ".join(text for text in (_card_shares(values), CARD_ALONE) if text)
    if mode == AUTO:
        who = (f"{CARD_WHO.get(targets, CARD_WHO[TARGETS[0]])} and you become their "
               "[skill]Master[-skill], with no signing needed.")
        ends = "The [skill]Contract[-skill] ends upon the death of either party, and is signed again once both are back."
    elif mode == SIGNING:
        who = CARD_SIGNING
        ends = "The [skill]Contract[-skill] ends upon the death of either party, or when another player signs it."
    else:
        who = CARD_ENEMY
        ends = ("It ends upon the death of either party, or when you show it to another enemy or to no one: your "
                "old [skill]Servant[-skill] is then your enemy again.")
    text = (f'<font size="15">{who} '
            f"{modes} You deal increased [skill]Gun Damage[-skill] "
            "and your [skill]Servants[-skill] gain increased [skill]Shield Capacity[-skill] while your "
            f"[skill]Contract[-skill] is in effect.<br><br>{ends}</font>")
    if str(skill.SkillDescription) != text:
        skill.SkillDescription = text


def _in_joined_game(pc: Any) -> None:
    """Once a second in a joined game: the host's game runs the Contract, and this one asks it for its settings,
    for her card, if this machine's player is an Aurelia and they haven't been said on this map yet."""
    _state["hers"] = 1.0 if is_aurelia(pc) else 0.0
    if (networking is not None and _state["hers"] and not _state["answered"] and _state["asked"] < ASK_TIMES
            and pc.PlayerReplicationInfo is not None):
        _state["asked"] += 1.0
        _ask()


def _tell_rules(players: list[Any]) -> None:
    """On the host, a setting having been changed: the joined games that asked are told again."""
    present = {int(p.PlayerReplicationInfo.PlayerID): p.PlayerReplicationInfo for p in players
               if p.PlayerReplicationInfo is not None}
    _askers.intersection_update(present)
    for player_id in _askers:
        _rules(present[player_id], *rules())


def sync() -> None:
    """Bind, re-bind and release every Aurelia's contracts (host only)."""
    pc = get_pc()
    world = pc.WorldInfo if pc is not None else None
    joined = world is not None and int(world.NetMode) == _NM_CLIENT
    _state["joined"] = 1.0 if joined else 0.0
    if not joined and _host_rules:
        _host_rules.clear()                     # back in a game of this machine's own: its own settings hold
    try:
        describe()
    except Exception as ex:  # noqa: BLE001 - a card text must never take the game down
        _log(f"card not updated: {type(ex).__name__}: {ex}")
    if pc is None or world is None:
        _state["others"] = 0.0
        return
    if joined:
        _state["others"] = 1.0
        _in_joined_game(pc)
        return
    players = _players(pc)
    others = 1.0 if len(players) > 1 else 0.0
    if _state["others"] and not others:
        signing.unhang()                        # the last of the others has left: no scroll of theirs stays
    _state["others"] = others
    if _state["changed"]:
        _state["changed"] = 0.0
        if _askers and networking is not None:
            _tell_rules(players)
    present = {_path(p) for p in players}
    for key in [k for k in _bonds if k not in present]:
        del _bonds[key]                         # she left; her slots and skills went with her controller
    taken: set[str] = set()
    for her in players:
        if not is_aurelia(her):
            continue
        bond = _bonds.setdefault(_path(her), Bond(WeakPointer(her)))
        if bond.master != her:
            bond.ref = WeakPointer(her)
        try:
            _sync_bond(bond, players, taken)
        except Exception as ex:  # noqa: BLE001 - a skill effect must never take the game down
            _log(f"sync failed for {her.PlayerReplicationInfo.PlayerName}: {type(ex).__name__}: {ex}")
    _involved.clear()
    for key, bond in _bonds.items():
        if bond.links:
            _involved.add(key)
            _involved.update(link.path for link in bond.links)


# --- the Servant side, in Python ------------------------------------------------------------------------------------
def _is_enemy(pawn: Any, of: Any) -> bool:
    if pawn is None or not _inherits(pawn, "WillowAIPawn") or actors.deleted(pawn):
        return False
    mine = actors.pawn_of(of)
    return mine is None or str(getattr(pawn.GetOpinion(mine), "name", "")) != "OPINION_Friendly"


def _cryo_hit(pawn: Any, amount: float, by: Any) -> None:
    definition = cryo.ensure_objects()[cryo.IMPACT]
    pawn, amount = actors.hit_for(pawn, amount)      # a turret riding on a robot: the robot takes its share
    if pawn is None or amount <= 0.0 or pawn.bDeleteMe or pawn.GetHealth() <= 0:
        return
    amount = min(amount, skilldamage.non_lethal_cap(pawn, by))   # a Python-dealt kill on an exploder hangs the game
    if amount <= 0.0:
        return
    pipe = pawn.GetDamagePipeline(InDamageTypeDef=definition, InImpactDef=None, inCanHitFriendly=False, InHitObject=None)
    zero = unrealsdk.make_struct("Vector", X=0.0, Y=0.0, Z=0.0)
    try:
        # calls.script: the SDK's native mark off for this call, so whatever the hit sets off (a death
        # explosion, a body riding on another) calls TakeDamage again safely (RESEARCH 6.111; Nexus 1157613)
        calls.script(pawn.TakeDamage, Damage=float(amount), InstigatedBy=by, HitLocation=pawn.Location, Momentum=zero,
                        DamageType=unrealsdk.find_class("WillowDmgSource_Skill"),
                        HitInfo=unrealsdk.make_struct("TraceHitInfo"), DamageCauser=None, Pipeline=pipe)
    finally:
        if pipe is not None:
            pawn.ReleaseDamagePipeline(pipe)


def _mark_glory(her: Any, enemy: Any) -> None:
    """All Glory's "first damaged by your Servant": TPS's own marker skill on the enemy (30 s), which her Master graph
    reads when she kills it."""
    mark = _skill(GLORY_MARK)
    if mark is not None and enemy.Controller is not None:
        _manager(her).ActivateSkill(enemy.Controller, mark, None, 1)


def _set_up(her: Any, link: Link, enemy: Any, now: float, consumes: bool) -> None:
    key = (_path(her), _path(enemy))
    if _esm_rest.get(key, 0.0) > now:
        return
    old = _setups.get(key)
    if old is not None and now - old[0] < ESM_TIMEOUT and (consumes or now - old[0] < ESM_REFRESH):
        return                                   # set up; the hits of one who consumes it don't renew it
    _setups[key] = (now, link.strength)
    if old is None or now - old[0] >= ESM_TIMEOUT:
        _ak(enemy, "FX_Baroness_SetUp_On")


def _consume_set_up(her: Any, by: Any, share: float, enemy: Any, now: float) -> None:
    """A hit by one with the Master's side (her, or a partner, at `share`) on an enemy that is Set Up. The bonus
    hit is as strong as the weaker of the two sides that made it (the Servant's that set it up, the Master's that
    consumes it): at 60% of all buffs it is 60%, not 60% of 60%."""
    key = (_path(her), _path(enemy))
    setup = _setups.get(key)
    if setup is None or now - setup[0] < ESM_SETTLE:
        return
    del _setups[key]
    if now - setup[0] > ESM_TIMEOUT:
        return
    _esm_rest[key] = now + ESM_REST
    _cryo_hit(enemy, ESM_DAMAGE * skilldamage.player_skill_damage(her) * min(setup[1], share), by)
    _ak(enemy, "FX_Baroness_SetUp_Shot")
    _ak(by.Pawn, "FX_Baroness_SetUp_Off")


def _queen(her: Any, link: Link, enemy: Any, now: float) -> None:
    key = (_path(her), _path(enemy))
    marked = _stq_marks.get(key)
    if marked is None or _stq_rest.get(key, 0.0) > now:
        return
    del _stq_marks[key]
    if now - marked > STQ_TIMEOUT:
        return
    _stq_rest[key] = now + STQ_REST
    rank = _grade(her, "SaveTheQueen")
    _cryo_hit(enemy, STQ_DAMAGE * rank * skilldamage.player_skill_damage(her) * link.strength, link.servant)
    if not enemy.bDeleteMe and enemy.GetHealth() > 0:
        try:
            enemy.PlayHardFlinch(enemy.Location, None, link.servant)
        except Exception:  # noqa: BLE001, S110 - a flinch is a look only
            pass
    _ak(enemy, "FX_Baroness_SaveQueen_Ice")
    # Her Master graph marked the enemy too (TPS's own mark skill, on its controller); the mark is spent.
    mark, mind = _skill(QUEEN_MARK), enemy.Controller
    if mark is not None and mind is not None and _manager(her).IsSkillActive(mind, mark):
        _manager(her).DeactivateSkill(mind, mark)


def _valet(her: Any, kills: int = 1) -> None:
    stacks, cap = _attr("Att_Valet_Stacks"), _attr("Att_Valet_StackCap")
    if stacks is None or cap is None or _grade(her, "Valet") < 1:
        return
    value, limit = float(stacks.GetValue(her)[0]), float(cap.GetValue(her)[0])
    if value < limit:
        stacks.SetAttributeBaseValue(her, min(limit, value + kills))


def _chin_up(her: Any, target: Any, strength: float, kills: int = 1) -> None:
    rank = _grade(her, "KeepYourChinUp")
    per_rank = _attr("Att_KeepYourChinUp_Healing_PerLvl")
    pawn = _pawn(target)
    if rank < 1 or per_rank is None or pawn is None or _in_vehicle(her) or _hurt_badly(pawn):
        return
    behaviours._heal(pawn, float(pawn.GetMaxHealth()) * float(per_rank.GetValue(her)[0]) * rank * strength * kills, her)
    _ak(pawn, "FX_Baroness_ChinUp_Heal")


def _you_first(her: Any, target: Any, strength: float, kills: int = 1) -> None:
    share = _attr("Att_YouFirst_ShieldRestoredPercent")
    pawn = _pawn(target)
    if _grade(her, "YouFirst") < 1 or share is None or pawn is None:
        return
    most = float(pawn.GetMaxShieldStrength())
    refill = most * float(share.GetValue(her)[0]) * strength * kills
    pawn.SetShieldStrength(min(most, float(pawn.GetShieldStrength()) + refill))
    _ak(her.Pawn, "FX_Baroness_YouFirst_A")
    if target != her:
        _ak(pawn, "FX_Baroness_YouFirst_B")


def _on_hit(attacker: Any, enemy: Any, now: float) -> None:
    if _in_vehicle(attacker) or enemy.bDeleteMe:
        return
    for bond in list(_bonds.values()):
        her = bond.master
        if her is None:
            continue
        share = bond.master_side(attacker)
        if share > 0.0:
            _consume_set_up(her, attacker, share, enemy, now)
        link = bond.link_of(attacker)
        if link is None:
            continue
        if _grade(her, "AllGloryToTheMaster") > 0:
            _mark_glory(her, enemy)
        if _grade(her, "ExcellentShotMadam") > 0 and not _in_vehicle(her):
            _set_up(her, link, enemy, now, consumes=share > 0.0)
        if _grade(her, "SaveTheQueen") > 0:
            _queen(her, link, enemy, now)


def _on_kill(killer: Any, kills: int = 1) -> None:
    """`kills` of this player's since the last tick, as one: what each gives adds up."""
    for bond in list(_bonds.values()):
        her = bond.master
        if her is None:
            continue
        mine, masterly = bond.link_of(killer), bond.master_side(killer)
        if mine is None and masterly <= 0.0:
            continue                                           # not of this Contract
        if mine is not None:
            _valet(her, kills)                                 # a Servant's kill: a Valet stack for her
            for other in [her, *(link.servant for link in bond.links if link.servant != her)]:
                share = bond.master_side(other)                # ... and it heals those with the Master's side
                if other is not None and other != killer and share > 0.0:
                    _chin_up(her, other, share, kills)
        if masterly > 0.0:                                     # a Master's kill heals and refills the Servants
            for link in bond.links:
                _chin_up(her, link.servant, link.strength, kills)
                _you_first(her, link.servant, link.strength, kills)


def _on_meleed(victim: Any, enemy: Any, now: float) -> None:
    """An enemy meleed a player with the Master's side: marked for Save the Queen."""
    for bond in list(_bonds.values()):
        her = bond.master
        if her is not None and bond.master_side(victim) > 0.0 and _grade(her, "SaveTheQueen") > 0:
            _stq_marks[(_path(her), _path(enemy))] = now


# Where BL2 runs the victim's damage skill events: called for every hit on an AI pawn, with the controller that dealt
# it (measured 2026-10-01). It isn't called for players, so a melee on her is seen at her TakeDamage instead.
@hook("WillowGame.WillowPawn:ProcessDamageTakenSkillEvents")
def _damage_taken(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if not _involved:
        return                          # no Contract in the game: nothing of any hit is its business
    by = args.InstigatedBy
    if by is None:
        return
    who = _path(by)
    if who not in _involved:
        return
    # A blast's pellets on one enemy: the first is noted, and the others stop here (what is asked below costs ten
    # times this, and came at every pellet up to 0.6.1).
    key = (who, _path(obj))
    if key in _waiting or len(_events) >= MAX_WAITING:
        return
    source = args.DamageType
    if source is None or not _is_source(source, HIT_SOURCES) or not _is_enemy(obj, by):
        return
    _waiting.add(key)
    _events.append(("hit", WeakPointer(by), WeakPointer(obj), time.monotonic(), key))


@hook("WillowGame.WillowPlayerPawn:TakeDamage")
def _player_damaged(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    by, source = args.InstigatedBy, args.DamageType
    if by is None or source is None:
        return
    if mode_option.value == SIGNING and _is_source(source, MELEE_SOURCES) and _offered_to(obj, by):
        _events.append(("signed", WeakPointer(obj.Controller), WeakPointer(by), time.monotonic(), None))
        return
    if not _involved or _path(actors.CONTROLLER_OF(obj)) not in _involved:
        return
    if _is_source(source, MELEE_SOURCES):
        enemy = getattr(by, "Pawn", None)
        if _inherits(enemy, "WillowAIPawn"):
            _events.append(("meleed", WeakPointer(obj.Controller), WeakPointer(enemy), time.monotonic(), None))


def _offered_to(pawn: Any, by: Any) -> bool:
    """Signing: is `pawn` hers, held up her Contract, and `by` a player who may sign it (not her, not an Aurelia)?"""
    her = pawn.Controller
    return (her is not None and by != her and signing.presenting(her) and _inherits(by, "WillowPlayerController")
            and is_aurelia(her) and not is_aurelia(by))


def _on_signed(her: Any, who: Any) -> None:
    """A player meleed her while she held up her Contract: it signs (the next sync binds it)."""
    if mode_option.value == SIGNING and _may_present(her) and _alive(who) and signing.sign_player(her, who):
        _state["synced"] = 0.0
        _log(f"{_name(who)} signed {_name(her)}'s Contract")


# BL2 takes a melee on another player for a challenge to a duel (the host asks this right after dealing the hit).
# While she holds up her Contract a friend's melee signs it instead: TPS blocks dueling for as long
# (`PlayerBehavior_BlockDueling` in her skill's graph).
@hook("WillowGame.WillowPlayerPawn:CanChallengeToDuel")
def _no_duel(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    if mode_option.value != SIGNING:
        return None
    other = args.Competitor
    her = other.Controller if other is not None else None
    if her is not None and signing.presenting(her) and is_aurelia(her):
        return Block, False
    return None


@hook("WillowGame.WillowAIPawn:Died")
def _died(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    killer = args.Killer
    if not _involved or killer is None:
        return
    who = _path(killer)
    if who in _involved:
        counted = _kills.get(who)
        if counted is None:
            _kills[who] = [WeakPointer(killer), 1]
        else:
            counted[1] += 1


def _could_present(pc: Any) -> bool:
    """Is she one who can hold up the Contract now: an Aurelia with the skill, on foot, alive and not down? What a
    joined game can say of its own player; whether she does is the host's game's to say (`_may_present`)."""
    pawn = _player_pawn(pc)
    return (pawn is not None and is_aurelia(pc) and _alive(pc) and not pawn.IsInjured()
            and _grade(pc, "ContractualObligations") >= 1)


def _may_present(pc: Any) -> bool:
    """May she hold up the Contract now? Asked while her Melee key is down."""
    return _could_present(pc) and int(pc.WorldInfo.NetMode) != _NM_CLIENT


# --- between the players' games (the SDK's networking library) --------------------------------------------------------
def _on_key(down: bool, point: Any = None) -> None:
    """On the host: a joined Aurelia's game says that her Melee key is held, or let go, and where the enemy under
    her crosshair stands (signing.py `report` sends it, `heard` keeps it)."""
    pri = _key.sender
    her, pc = (pri.Owner if pri is not None else None), get_pc()
    if (pc is None or pc.WorldInfo is None or int(pc.WorldInfo.NetMode) == _NM_CLIENT or her == pc
            or not _inherits(her, "WillowPlayerController") or not is_aurelia(her)):
        return
    signing.heard(her, bool(down), point)


def _on_ask() -> None:
    """On the host: a joined Aurelia's game asks for the Contract's settings. It is told, and told again when one
    is changed."""
    pri, pc = _ask.sender, get_pc()
    if pri is None or pc is None or pc.WorldInfo is None or int(pc.WorldInfo.NetMode) == _NM_CLIENT:
        return
    _askers.add(int(pri.PlayerID))
    _rules(pri, *rules())


def _on_rules(mode: Any, values: Any, targets: Any) -> None:
    """In a joined game: the host's Contract settings. Her card is written from them at the next tick, and her key
    is read only in a mode that has a gesture."""
    try:
        shares_said = tuple(int(value) for value in values)
    except (TypeError, ValueError):
        return
    pc = get_pc()
    if (mode not in MODES or len(shares_said) != len(SLIDERS) or pc is None or pc.WorldInfo is None
            or int(pc.WorldInfo.NetMode) != _NM_CLIENT):
        return
    _host_rules.update(mode=mode, values=shares_said, targets=targets if targets in TARGETS else TARGETS[0])
    _state["answered"] = 1.0
    _state["synced"] = 0.0


if networking is not None:
    # Short names: a message's name travels with it.
    _key = networking.host.json_message(_on_key, "aurelia:key")
    _ask = networking.host.message(_on_ask, "aurelia:ask")
    _rules = networking.targeted.json_message(_on_rules, "aurelia:rules")
    NETWORK = (_key, _ask, _rules)
else:
    NETWORK = ()


def _tell_key(down: bool, point: Any) -> None:
    _key(bool(down), point)


def _gesture(pc: Any, now: float) -> None:
    """Once a frame, for the player at this machine's keys: the Contract held up, in every game's own part of it."""
    if _state["joined"]:
        if networking is not None and _state["hers"]:
            mode = _host_rules.get("mode")                      # not said yet: her key is read all the same
            signing.report(pc, mode is None or mode in (CONTROL, SIGNING), _could_present, _tell_key, now)
    else:
        on, enemies = mode_option.value in (CONTROL, SIGNING), mode_option.value == CONTROL
        signing.tick(pc, on, _may_present, now, enemies)
        if signing.any_joined():
            signing.tick_joined(on, _may_present, now, enemies)
    if _state["others"]:
        signing.watch(pc, now)


@hook("WillowGame.WillowPlayerController:PlayerTick", Type.POST)
def _tick(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    now = time.monotonic()
    if now - _state["synced"] >= SYNC_EVERY:
        _state["synced"] = now
        sync()
        _forget_expired(now)
        _cap_stacks(obj)
    try:
        _gesture(obj, now)
    except Exception as ex:  # noqa: BLE001 - a gesture must never take the game down
        if "signing" not in _state:
            _state["signing"] = 1.0
            _log(f"the Contract's scroll failed: {type(ex).__name__}: {ex}")
    if _kills:
        counted = list(_kills.values())
        _kills.clear()
        for ref, kills in counted:
            killer = ref()
            if killer is None:
                continue                            # left since
            try:
                _on_kill(killer, kills)
            except Exception as ex:  # noqa: BLE001 - a skill effect must never take the game down
                _log(f"kill failed: {type(ex).__name__}: {ex}")
    if _events:
        begun = time.perf_counter()
        while _events:
            kind, by, enemy, when, key = _events.popleft()
            _waiting.discard(key)
            who, pawn = by(), enemy()
            if who is None or pawn is None:
                continue                            # gone since
            try:
                if kind == "hit":
                    _on_hit(who, pawn, when)
                elif kind == "signed":
                    _on_signed(who, pawn)
                else:
                    _on_meleed(who, pawn, when)
            except Exception as ex:  # noqa: BLE001 - a skill effect must never take the game down
                _log(f"{kind} failed: {type(ex).__name__}: {ex}")
            if time.perf_counter() - begun > EVENT_BUDGET:
                break                               # the rest in the next frame


# Each stack and its cap: a cap comes from her skill's rank, and a class mod's ranks go with it when it comes off.
CAPPED_STACKS = (("Att_Valet_Stacks", "Att_Valet_StackCap"), ("Att_Duchess_Stacks", "Att_Duchess_StackCap"),
                 ("Att_AllGloryToTheMaster_Stacks", "Att_AllGloryToTheMaster_StackCap"))


def _cap_stacks(her: UObject) -> None:
    """Stacks above their cap brought down to it. They are only capped as they are gained, so 400 Valet and Duchess
    stacks gathered under a Legendary Mistress stayed when it came off (Nexus 1156069)."""
    for stacks_name, cap_name in CAPPED_STACKS:
        stacks, cap = _attr(stacks_name), _attr(cap_name)
        if stacks is None or cap is None:
            continue
        try:
            value, limit = float(stacks.GetValue(her)[0]), float(cap.GetValue(her)[0])
        except Exception:  # noqa: BLE001 - a controller being torn down
            return
        if limit > 0.0 and value > limit:
            stacks.SetAttributeBaseValue(her, limit)


def _forget_expired(now: float) -> None:
    """Drop the Set Ups, marks and rests whose time is up. They are kept per (her, enemy), and an enemy killed or
    gone before its mark was used left its entry until the next map: one more for every enemy of a long stay on one
    map (an arena, farming a boss)."""
    for table, timeout in ((_setups, ESM_TIMEOUT), (_stq_marks, STQ_TIMEOUT)):
        for key in [k for k, v in table.items() if now - (v[0] if isinstance(v, tuple) else v) > timeout]:
            del table[key]
    for rest in (_esm_rest, _stq_rest):
        for key in [k for k, until in rest.items() if until <= now]:
            del rest[key]


@hook(maps.ARRIVED, Type.POST)
@hook(maps.NEW_WORLD, Type.POST)
def _new_map(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    for table in (_setups, _esm_rest, _stq_marks, _stq_rest, _kills, _waiting):
        table.clear()
    _events.clear()
    signing.new_map()
    _state["asked"] = _state["answered"] = 0.0      # a joined game asks its host anew on each map: it may be another


HOOKS = (_damage_taken, _player_damaged, _no_duel, _died, _tick, _new_map)
