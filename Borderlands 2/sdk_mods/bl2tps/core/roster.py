"""Generic DLC-character roster for BL2TPS (from-scratch vault hunters).

Registers a vault hunter as its OWN DLC character by cloning BL2 Gaige's (the Mechromancer DLC) proven DLC-
character shape and setting the hunter's own data, then listing it in WillowGlobals (class + name identifiers)
and the DLC manager, and spoofing its DLC ownership/installed state so the game lets you select and play it.

Generalised from Aurelia's `baroness/roster.py` (which stays as-is, validated); config-driven via `RosterConfig`
so every from-scratch hunter (Wilhelm, Jack, Nisha, Athena, Claptrap) reuses it. A hunter's module calls
`add_character(config)`; the trigger hooks register it whenever the game reads the character list, and the
license hooks cover every registered hunter.

v1 scope: registration (the hunter appears on the select screen and loads). Co-op net objects, UI art, cosmetics
and the level-30 boost entry are per-hunter add-ons layered on later. The one-time content setup
(`core/setup.py`) is driven by the installer's own trigger, not here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import get_pc, hook
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

_RF_ROOTSET = 0x4000
LGR_SUCCESS = 1
LGR_UNLOADED_DLC = 4

# Shared: BL2 Gaige's DLC-character template objects (the proven DLC-char shape every hunter is cloned from).
GAIGE_TEMPLATES: dict[str, tuple[str, str]] = {
    "package_def": ("DownloadablePackageDefinition", "GD_TulipPackageDef.PackageDef_Tulip"),
    "character_def": ("DownloadableCharacterDefinition", "GD_TulipPackageDef.CharacterDef_Tulip"),
    "class_id": ("PlayerClassIdentifierDefinition", "GD_TulipPackageDef.PlayerClassId.Mechromancer"),
    "name_id": ("PlayerNameIdentifierDefinition", "GD_TulipPackageDef.PlayerNameId.Mechromancer"),
    "class_def": ("PlayerClassDefinition", "GD_Tulip_Mechromancer.Character.CharClass_Mechromancer"),
    "profile": ("PlayerSaveGame", "GD_TulipPackageDef.Profiles.Profile_Mechromancer"),
}
ROLES = tuple(GAIGE_TEMPLATES)
# Co-op (core/netobjects.py; the Baroness's roster, RESEARCH 6.73): two games name an object to each other as a package
# and a place in it, and one constructed at run time has none: a joined hunter's class would reach the host as None (no
# body) and his name id the others as None. So these come out of files of blank objects, in this order, which is their
# place: only ever add to the end. His default save isn't among them: no game is told of it. Two files of the one
# package: his package definition before the startup DLC install, the others once Gaige's (their values) are loaded (a
# name id loaded blank is read by the game: it took the dev copy down, 2026-10-06).
NAMED = ("package_def", "character_def", "class_id", "name_id", "class_def")
LATE = ("character_def", "class_id", "name_id", "class_def")
# a field empty on a blank object and not on a filled one: what is still blank gets Gaige's values, once
BLANK_SIGN = {"character_def": "ContentDisplayName", "class_id": "ClassName", "name_id": "CharacterName",
              "class_def": "PawnArchetypePath"}


@dataclass(frozen=True)
class RosterConfig:
    key: str                              # "wilhelm"
    package_name: str                     # runtime package for his roster objects, e.g. "GD_WilhelmPackageDef"
    dlc_name: str                         # "Wilhelm" (DownloadablePackageDefinition.DLCName; also its audio bundle)
    class_name: str                       # "Enforcer" (PlayerClassIdentifierDefinition.ClassName)
    class_title: str                      # his class as menus name it ("Enforcer": "Create New ENFORCER", as BL2's own)
    display_name: str                     # "Wilhelm" (shown on the select screen)
    description: str                      # character description
    action_skill_name: str               # "Wolf & Saint"
    package_id: int                       # a unique DLC PackageId (not 0; distinct per hunter)
    content_id: int                       # a unique ContentId
    pawn_path: str                        # his converted pawn archetype path
    skill_tree_path: str                  # his converted skill tree path
    essential_files: tuple[str, ...]      # built files (relative to the BL2 root) that must exist at startup
    ui_sort_order: int = 10
    first_skill_point_stat: str = ""      # a per-hunter stat name (keeps Gaige's untouched); default derived
    # His action skill's cooldown in seconds, TPS's own (its class's ActiveSkillCooldownPool_<class>, whose max is a
    # constant designer attribute in TPS's Startup.upk). 0 keeps the Gaige template's Deathtrap pool (60 s).
    cooldown: float = 0.0
    # His heads' and skins' slot: one of BL2's spare customization usages, his alone (the Gaige template's is hers,
    # ExtraPlayerA, which every hunter shared and his own customizations, TPS's usage-less, fit none). Aurelia has O.
    usage: str = ""
    customization_outers: tuple[str, ...] = ()   # where his customizations live (GD_DefaultCustoms_MainGame.<Class>)
    # His portrait, character icons and action-skill art: TPS's movies (carried by converter/character.ui_targets) on
    # his name id's fields, which the Gaige template leaves at Gaige's (the Baroness's apply_ui): name id field -> movie.
    ui_movies: tuple[tuple[str, str], ...] = ()
    ui_strings: tuple[tuple[str, str], ...] = ()  # name id string fields with them (an action-skill meter's bar path)

    def obj_name(self, role: str) -> str:
        suffix = self.key.capitalize()
        return {"package_def": f"PackageDef_{suffix}", "character_def": f"CharacterDef_{suffix}",
                "class_id": f"PlayerClassId_{suffix}", "name_id": f"PlayerNameId_{suffix}",
                "class_def": f"CharClass_{self.class_name}", "profile": f"Profile_{suffix}"}[role]


LICENSE_MASK = 3
# BL2's own action-skill meter on the HUD (GD_PlayerNameId.Soldier's: its start frame and bar in BL2's HUD movie).
BL2_METER = (("GFxActionSkillStartString", "soldier_action"), ("GFxActionSkillBarPath", "activeAbility.bar"))


# ---------------------------------------------------------------- registry
_configs: dict[str, RosterConfig] = {}
_objects: dict[str, dict[str, UObject]] = {}     # key -> {role: object}
_registered: set[str] = set()                      # keys registered this session (their class is in the game)
_names_by_key: dict[str, frozenset[str]] = {}
_seen: set[str] = set()
# Whether a hunter's module is ticked (the installer's toggles; set by the bootstrap). A hunter whose files are
# still on disk after his toggle was turned off isn't listed: his files stay until "Remove unused files".
_enabled: list[Callable[[str], bool]] = [lambda _key: True]


def add_character(config: RosterConfig) -> None:
    _configs[config.key] = config
    _names_by_key[config.key] = frozenset(config.obj_name(r) for r in ROLES)


def set_enabled_check(check: Callable[[str], bool]) -> None:
    _enabled[0] = check


def enabled_configs() -> list[RosterConfig]:
    """The hunters whose modules are ticked."""
    return [c for c in _configs.values() if _enabled[0](c.key)]


def config_for(key: str) -> RosterConfig | None:
    return _configs.get(key)


def reset() -> None:
    _configs.clear()
    _objects.clear()
    _names_by_key.clear()
    _seen.clear()


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[BL2TPS] roster: {msg}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> None:
    flags = int(obj.ObjectFlags)
    if not flags & _RF_ROOTSET:
        obj.ObjectFlags = flags | _RF_ROOTSET


def _owning_config(obj: UObject | None) -> RosterConfig | None:
    """The config whose roster this object belongs to (its name is one of that config's, in that config's
    package), or None."""
    if obj is None:
        return None
    outer = obj.Outer
    for key, names in _names_by_key.items():
        if obj.Name in names and outer is not None and outer.Name == _configs[key].package_name:
            return _configs[key]
    return None


def is_ours(obj: UObject | None) -> bool:
    return _owning_config(obj) is not None


def name_id(key: str) -> UObject | None:
    """A hunter's name id (where his UI movies sit: apply_ui), once his class is in the game."""
    return _objects.get(key, {}).get("name_id")


def is_our_save(save: UObject | None) -> bool:
    return save is not None and is_ours(save.PlayerClassDefinition)


def has_tps_tree(config: RosterConfig) -> bool:
    """His class uses his converted pawn + tree (his files are installed and built)."""
    class_def = _objects.get(config.key, {}).get("class_def")
    return class_def is not None and str(class_def.PawnArchetypePath) == config.pawn_path


# ---------------------------------------------------------------- build
def installed(config: RosterConfig, root: Path) -> bool:
    """His files are BL2TPS's own build's (not another mod's under the same names: core/health.py) and no other mod
    for him is switched on."""
    from . import converter, health  # noqa: PLC0415
    if health.leaves_out(config.key):
        return False
    manifest = converter.load_manifest(root)
    return all(converter.owned(root, rel, manifest) for rel in config.essential_files)


def files(config: RosterConfig) -> tuple[tuple[str, tuple[str, ...]], tuple[str, tuple[str, ...]]]:
    """His roster's two files of blank objects: (file stem, the objects in it) each."""
    stem = f"BL2TPS_{config.key.capitalize()}_Roster"
    return (stem, (config.obj_name("package_def"),)), (f"{stem}_Class", tuple(config.obj_name(r) for r in LATE))


def specs(config: RosterConfig) -> list[tuple[str, str, str]]:
    """The blank objects' specs (the class's package, the class, the name), in their places' order."""
    return [("WillowGame", GAIGE_TEMPLATES[r][0], config.obj_name(r)) for r in NAMED]


def _from_file(config: RosterConfig, which: int) -> UObject | None:
    from . import netobjects  # noqa: PLC0415

    stem, names = files(config)[which]
    return netobjects.load(stem, config.package_name, specs(config), names)


def _package(config: RosterConfig) -> UObject:
    """His roster's package: out of his roster's first file (his package definition, blank); constructed when that
    file can't be had (then nothing of his roster has a place: he plays alone)."""
    pkg = _find("Package", config.package_name)
    if pkg is None:
        pkg = _from_file(config, 0)
    if pkg is None:
        pkg = unrealsdk.construct_object("Package", None, config.package_name)
    _root(pkg)
    return pkg


def named(config: RosterConfig) -> bool:
    """His class objects have places other players' games can name: he can be joined as, and is seen."""
    from . import netobjects  # noqa: PLC0415

    return all(netobjects.placed(_find(GAIGE_TEMPLATES[r][0], f"{config.package_name}.{config.obj_name(r)}"))
               for r in NAMED)


def ensure_package_def(config: RosterConfig) -> UObject:
    """His DLC package definition, made (with no template: Gaige's isn't loaded yet) before the game's startup DLC
    install. When that install finishes, the game lists every package definition in memory and opens each one's
    audio packs, `Audio_Banks_<DLCName>.pck`, that once (the Baroness's finding; core/audio.py). `_build` finds this
    object and uses it."""
    pkg = _package(config)
    path = f"{config.package_name}.{config.obj_name('package_def')}"
    package_def = _find(GAIGE_TEMPLATES["package_def"][0], path)
    if package_def is None:
        package_def = unrealsdk.construct_object(GAIGE_TEMPLATES["package_def"][0], pkg, config.obj_name("package_def"))
    _root(package_def)
    package_def.PackageId = config.package_id
    package_def.PackageMask = LICENSE_MASK
    package_def.PackageDisplayName = config.display_name
    package_def.DLCName = config.dlc_name
    package_def.SeasonPassId = 0
    return package_def


def _build(config: RosterConfig) -> dict[str, UObject] | None:
    """His roster objects, cloned from Gaige's on first use. None while a Gaige template isn't resident yet
    (they load at the character-select screen; register() is retried until then)."""
    cached = _objects.get(config.key)
    if cached and all(_find(GAIGE_TEMPLATES[r][0], f"{config.package_name}.{config.obj_name(r)}") is not None
                      for r in ROLES):
        return cached

    templates = {r: _find(*GAIGE_TEMPLATES[r]) for r in ROLES}
    missing = [GAIGE_TEMPLATES[r][1] for r, t in templates.items() if t is None]
    if missing:
        if "templates" not in _seen:
            _seen.add("templates")
            _log(f"{config.key}: Gaige templates not resident yet ({missing}); will retry")
        return None

    pkg = _package(config)
    _from_file(config, 1)       # the others, blank, and filled right below: nothing of the game's runs in between
    objs: dict[str, UObject] = {}
    for role in ROLES:
        name = config.obj_name(role)
        obj = _find(GAIGE_TEMPLATES[role][0], f"{config.package_name}.{name}")
        if obj is None:
            obj = unrealsdk.construct_object(GAIGE_TEMPLATES[role][0], pkg, name, 0, templates[role])
        elif role in BLANK_SIGN and not str(getattr(obj, BLANK_SIGN[role])):
            from . import netobjects  # noqa: PLC0415

            left = netobjects.fill(obj, templates[role])        # out of his roster file, blank: Gaige's values
            if left:
                _log(f"{config.key}: {name} not copied from Gaige's: {left}")
        _root(obj)
        objs[role] = obj

    package_def, character_def = objs["package_def"], objs["character_def"]
    class_id, name_id, class_def, profile = (objs["class_id"], objs["name_id"], objs["class_def"], objs["profile"])

    package_def.PackageId = config.package_id
    # His own license, as a DLC package carries one (Aurelia's TPS package does: LicenseMask 2 of PackageMask 3). The
    # Gaige template's copy came with none: asking BL2 to put any head on him then crashed the game (a null read,
    # 2026-10-18, Athena; BL2's own heads too), and with a license of mask 1 it went back to the main menu. Mask 3
    # on both, and the request works.
    package_def.PackageMask = LICENSE_MASK
    license_obj = package_def.AppliedLicense
    if license_obj is None or license_obj.Outer != package_def:
        license_obj = unrealsdk.construct_object("DownloadablePackageLicense", package_def, "DownloadablePackageLicense_0")
    license_obj.LicenseMask = LICENSE_MASK
    license_obj.ObjectFlags = int(license_obj.ObjectFlags) | _RF_ROOTSET
    package_def.AppliedLicense = license_obj
    package_def.PackageDisplayName = config.display_name
    package_def.DLCName = config.dlc_name
    package_def.SeasonPassId = 0

    character_def.PackageDef = package_def
    character_def.ContentId = config.content_id
    character_def.LicenseMask = 1
    character_def.ContentDisplayName = config.display_name

    stat = config.first_skill_point_stat or f"STAT_PLAYER_FIRST_SKILL_POINT_CLASS_{config.key.upper()}"
    class_id.ClassName = config.class_name
    class_id.LocalizedClassName = config.class_title.upper()       # Load Character: "Create New ENFORCER"
    class_id.LocalizedClassNameNonCaps = config.class_title
    class_id.StatPlayerFirstSkillPoint = stat
    class_id.DlcCharacterDef = character_def
    # Gaige's class-mod and customization drop pools came with the template: BL2 builds its class-mod drop lists from
    # every class identifier at each load, so each hunter added Mechromancer class mods (and her skins) to the drops
    # (read 2026-10-22). None here: his own TPS class mods fill them (core/classmods.attach), and core/aster.py
    # names empty pools of his until then, which the game needs to list a class on Dragon Keep's list at all.
    for pool in ("CommonClassMods", "UncommonClassMods", "RareClassMods", "VeryRareClassMods", "LegendaryClassMods",
                 "SlayerOfTerramorphousClassMods"):
        setattr(class_id, pool, None)
    class_id.CharacterCustomizations = []

    name_id.CharacterName = config.display_name
    name_id.LocalizedCharacterName = config.display_name
    name_id.LocalizedCharacterDescription = config.description
    name_id.LocalizedPreferredWeaponDescription = config.description
    name_id.LocalizedActionSkillDescription = config.action_skill_name
    name_id.CharacterClassId = class_id
    name_id.DefaultSaveGame = profile
    name_id.UISortOrder = config.ui_sort_order
    name_id.IsDefaultNewCharacter = False
    name_id.bShouldOwnDLCToBeVisible = False
    name_id.DlcCharDef = None

    class_def.CharacterNameId = name_id
    class_def.GotFirstSkillPointStatID = stat
    class_def.PlayerClassAchievementData = []
    if installed(config, Path.cwd().parents[1]):
        class_def.PawnArchetypePath = config.pawn_path
        class_def.SkillTreePath = config.skill_tree_path
    profile.PlayerClassDefinition = class_def
    if config.usage:
        class_def.EligibleUsage = [unrealsdk.find_class(config.usage)]
    if config.cooldown:
        _own_cooldown_pool(config, pkg, class_def)

    _objects[config.key] = objs
    _log(f"{config.key}: built {len(objs)} roster objects in {config.package_name} (PackageId {config.package_id})")
    return objs


def _own_cooldown_pool(config: RosterConfig, pkg: UObject, class_def: UObject) -> None:
    """A cooldown pool of his own at TPS's number, in place of the Mechromancer's Deathtrap pool the Gaige template
    leaves on his class (60 s; the Baroness's fix, generalised). Templated from that pool, so it keeps BL2's
    ActiveSkillCooldown resource and every cooldown-rate reduction applies to it as to any class; only the max is his."""
    name = f"ActiveSkillCooldownPool_{config.key.capitalize()}"
    pool = _find("ResourcePoolDefinition", f"{config.package_name}.{name}")
    if pool is None:
        template = class_def.SkillCooldownPoolDefinition
        if template is None:
            _log(f"{config.key}: class has no cooldown pool to base his on; left as is")
            return
        pool = unrealsdk.construct_object("ResourcePoolDefinition", pkg, name, 0, template)
    maximum = pool.BaseMaxValue
    maximum.BaseValueConstant = config.cooldown
    maximum.BaseValueAttribute = None
    maximum.BaseValueScaleConstant = 1.0
    pool.BaseMaxValue = maximum
    _root(pool)
    class_def.SkillCooldownPoolDefinition = pool
    _log(f"{config.key}: cooldown pool at {config.cooldown:g} s")


def _willow_globals() -> UObject | None:
    try:
        return unrealsdk.find_class("WillowGlobals").ClassDefaultObject.GetWillowGlobals()
    except Exception:  # noqa: BLE001
        return None


def _dlc_manager() -> UObject | None:
    return next((o for o in unrealsdk.find_all("WillowDownloadableContentManager")
                 if not o.Name.startswith("Default__")), None)


def _append_once(array: Any, obj: UObject) -> bool:
    path = obj._path_name()
    if any(x is not None and x._path_name() == path for x in array):
        return False
    array.append(obj)
    return True


def apply_ui(config: RosterConfig) -> bool:
    """His UI art on his name id, once his UI package has brought the movies (rooted: nothing else holds them before the
    name id does). Idempotent; False while a movie isn't resident (Gaige's art stays)."""
    name_id = _objects.get(config.key, {}).get("name_id")
    if name_id is None or not config.ui_movies:
        return False
    movies = {field: _find("SwfMovie", path) for field, path in config.ui_movies}
    missing = [path for (field, path) in config.ui_movies if movies[field] is None]
    if missing:
        if f"ui:{config.key}" not in _seen:
            _seen.add(f"ui:{config.key}")
            _log(f"{config.key}: his UI movies aren't resident: {missing}")
        return False
    changed = False
    for field, movie in movies.items():
        _root(movie)
        if getattr(name_id, field) != movie:
            setattr(name_id, field, movie)
            changed = True
    meter = "GFxActionSkillStartExternalClip"
    strings = config.ui_strings
    own = None
    if meter not in movies:
        from . import meters  # noqa: PLC0415

        own = meters.movie(config.key)
    if own is not None:
        # his own meter, cut out of TPS's HUD movie (core/meters.py), as BL2 shows a DLC hunter's
        _root(own)
        if getattr(name_id, meter) != own:
            setattr(name_id, meter, own)
            changed = True
        strings = (("GFxActionSkillStartString", meters.START), ("GFxActionSkillBarPath", meters.BAR), *strings)
    elif meter not in movies:
        # No meter of his own (TPS's four keep theirs inside TPS's HUD movie, by a frame name BL2's lacks): BL2's
        # plain duration bar, as its own hunters have, not the Gaige template's Deathtrap meter (a play-tester's
        # report, 2026-11-20).
        if getattr(name_id, meter) is not None:
            setattr(name_id, meter, None)
            changed = True
        strings = (*BL2_METER, *strings)
    for field, text in strings:
        if str(getattr(name_id, field)) != text:
            setattr(name_id, field, text)
            changed = True
    if changed:
        _log(f"{config.key}: his portrait, icons and action-skill art are on his name id")
        from . import boost  # noqa: PLC0415
        boost.mirror(config.key, name_id)
    return True


def class_id_of(config: RosterConfig) -> UObject | None:
    """His class identifier, once built (None before)."""
    return _objects.get(config.key, {}).get("class_id")


def register(config: RosterConfig, willow_globals: UObject | None = None) -> bool:
    """Idempotent: build his roster objects (when Gaige's templates are resident) and list them in the DLC
    manager + WillowGlobals. Returns True once registered."""
    if not _enabled[0](config.key) or not installed(config, Path.cwd().parents[1]):
        return False
    objs = _build(config)
    if objs is None:
        return False
    apply_ui(config)
    manager = _dlc_manager()
    if manager is not None:
        for array, obj in ((manager.ContentPackages, objs["package_def"]), (manager.AllContent, objs["character_def"]),
                           (manager.Characters, objs["character_def"])):
            _append_once(array, obj)
    willow_globals = willow_globals or _willow_globals()
    if willow_globals is None:
        return False
    added = _append_once(willow_globals.PlayerClassIdentifiers, objs["class_id"])
    added |= _append_once(willow_globals.PlayerNameIdentifiers, objs["name_id"])
    if added:
        _log(f"{config.key}: registered in {willow_globals._path_name()}")
    _registered.add(config.key)
    try:
        from . import aster  # noqa: PLC0415 - his Dragon Keep class mods join his class (core/aster.py)
        aster.attach(config.key, objs)
    except Exception as ex:  # noqa: BLE001 - an extra: never stop his registration
        if f"aster:{config.key}" not in _seen:
            _seen.add(f"aster:{config.key}")
            _log(f"{config.key}: his Dragon Keep class mods not joined ({type(ex).__name__}: {ex})")
    try:
        from . import classmods  # noqa: PLC0415 - his own class mods join his class (core/classmods.py)
        classmods.attach(config.key, objs["class_id"])
    except Exception as ex:  # noqa: BLE001 - an extra: never stop his registration
        if f"classmods:{config.key}" not in _seen:
            _seen.add(f"classmods:{config.key}")
            _log(f"{config.key}: his class mods not joined ({type(ex).__name__}: {ex})")
    if config.customization_outers:             # his cosmetic drops (core/looks.py; again at its step if built later)
        from . import looks  # noqa: PLC0415
        looks.give_drops(objs["class_id"], config.customization_outers[0].split(".")[-1])
    try:
        from . import boost  # noqa: PLC0415 - his level-30 entry, beside his base one
        boost.register(config, willow_globals, objs)
    except Exception as ex:  # noqa: BLE001 - the boosted entry is an extra: never stop his registration
        if f"boost:{config.key}" not in _seen:
            _seen.add(f"boost:{config.key}")
            _log(f"{config.key}: no level-30 entry ({type(ex).__name__}: {ex})")
    return True


def registered() -> dict[str, dict[str, UObject]]:
    """The hunters registered this session, with their roster objects."""
    return {key: _objects[key] for key in _registered if key in _objects}


def register_all() -> int:
    wg = _willow_globals()
    done = sum(1 for c in _configs.values() if register(c, wg))
    if wg is not None:
        arrange_menu(wg)
    return done


# Load Character lists entries by their sort number. Each hunter's own number put them among BL2's level-30 entries
# ("so random", the user, 2026-10-22): every "Create New" first - BL2's classes, then the Pre-Sequel's in this order -
# then every "Create New Level 30" in the same order. Another mod's characters keep their place among BL2's.
MENU_ORDER = ("Aurelia", "Wilhelm", "Nisha", "Athena", "Fragtrap", "Jack")


def arrange_menu(willow_globals: UObject) -> None:
    entries = [n for n in willow_globals.PlayerNameIdentifiers if n is not None]
    ours = {f"PlayerNameId_{name}": i for i, name in enumerate(MENU_ORDER)}

    def key(n: UObject) -> tuple[int, int]:
        return int(n.UISortOrder), entries.index(n)

    def boosted(n: UObject) -> bool:
        return n.Name.endswith("30")

    base = [n for n in entries if not boosted(n)]
    high = [n for n in entries if boosted(n)]
    order = (sorted([n for n in base if n.Name not in ours], key=key)
             + sorted([n for n in base if n.Name in ours], key=lambda n: ours[n.Name])
             + sorted([n for n in high if n.Name[:-2] not in ours], key=key)
             + sorted([n for n in high if n.Name[:-2] in ours], key=lambda n: ours[n.Name[:-2]]))
    for number, entry in enumerate(order):
        if int(entry.UISortOrder) != number:
            entry.UISortOrder = number


# ---------------------------------------------------------------- hooks: register triggers + DLC licensing
@hook("WillowGame.WillowGlobals:GetUISortedValidPlayerNameIdentifiers")
@hook("WillowGame.WillowGlobals:GetPlayerNameIdentifierDefinition")
@hook("WillowGame.WillowGlobals:GetPlayerClassIdentifierDefinition")
@hook("WillowGame.FrontendGFxMovie:Start")
@hook("WillowGame.WillowSaveGameManager:BeginLoadGame")
@hook("Engine.WorldInfo:NotifyMatchStarted")
def _trigger(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _configs:
        register_all()


@hook("WillowGame.DownloadableCharacterDefinition:CanPlayAs")
@hook("WillowGame.DownloadableContentDefinition:IsLicensed")
@hook("WillowGame.DownloadableContentDefinition:IsInstalled")
@hook("WillowGame.DownloadableContentDefinition:CanConsume")
@hook("WillowGame.DownloadablePackageDefinition:IsFullyLicensed")
@hook("WillowGame.DownloadablePackageDefinition:IsFullyInstalled")
def _own_content_ok(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    if is_ours(obj):
        return Block, True
    return None


@hook("WillowGame.WillowPlayerController:PlayerIsLicensedToSaveGame")
def _own_save_ok(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    save = getattr(args, "SaveGame", None)
    if is_our_save(save):
        return Block, True
    return None


LGR_SUCCESS, LGR_UNLOADED_DLC = 1, 4        # ELoadGameResult


def _class_paths() -> set[str]:
    """His class's path, for each hunter registered (his files built and in this game)."""
    return {objs["class_def"]._path_name() for objs in _objects.values() if objs.get("class_def") is not None}


# BL2 reads each save's class from the file and marks a class it finds no DLC for as unloaded DLC. A hunter's save
# (any made by New Game) was "Unloadable Save Data" in Load Character, and a load of one reported unloaded DLC
# (a player's report, 2026-11-18: a new Wilhelm). Aurelia's had both fixed since her first release
# (modules/baroness/roster.py); every hunter's are now.
@hook("WillowGame.WillowGFxMenuHelperSaveGame:LoadSelectedCharacter")
def _clear_unloaded_flag(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _configs:
        register_all()
    paths = _class_paths()
    saves, idx = obj.SaveGames, int(obj.CurrentSelection)
    if paths and 0 <= idx < len(saves):
        entry = saves[idx]
        if entry.bIsUnloadedDlcCharacter and str(entry.PlayerClassDefName) in paths:
            entry.bIsUnloadedDlcCharacter = False
            saves[idx] = entry
            _log(f"{entry.PlayerClassDefName}: Load Character's entry is his, not unloaded DLC")


@hook("WillowGame.WillowPlayerController:FinishSaveGameLoad")
def _fix_load_result(obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    """The native load reports his save as unloaded DLC, and on the menu skips rebuilding the stand-in: re-run the
    call as a success that refreshes it (Aurelia's measured 2026-09-30)."""
    if not is_our_save(args.SaveGame):
        return None
    result, refresh = int(args.LoadResult), bool(args.bShouldRefreshStandIn)
    on_menu = obj.WorldInfo is not None and obj.WorldInfo.IsMenuLevel()
    if result == LGR_UNLOADED_DLC or (on_menu and not refresh):
        _log(f"{args.SaveGame.PlayerClassDefinition.Name}: load result {result} -> "
             f"{LGR_SUCCESS if result == LGR_UNLOADED_DLC else result}, stand-in refreshed")
        args.LoadResult = LGR_SUCCESS if result == LGR_UNLOADED_DLC else result
        args.bShouldRefreshStandIn = refresh or on_menu
        return Block, func(args)
    return None


HOOKS = (_trigger, _own_content_ok, _own_save_ok, _clear_unloaded_flag, _fix_load_result)


def status() -> list[str]:
    lines = []
    g = _willow_globals()
    if g is not None:
        lines.append(f"class ids: {[x.Name for x in g.PlayerClassIdentifiers if x is not None]}")
    for key, objs in _objects.items():
        lines.append(f"{key}: {sorted(objs)}")
    return lines
