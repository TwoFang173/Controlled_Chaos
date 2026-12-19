"""S1 placeholder roster: registers "Aurelia" as her own DLC character (PackageId 31).

This is the stop-gap for the registration spike (RESEARCH.md §8, S1). The roster objects are built
at runtime from Gaige's, the proven DLC-character shape, so for now she plays as Gaige. The
converted TPS roster (M1/M2) replaces all of this.

Facts this relies on (measured in-game, 2026-09-30):
- `WillowGlobals` is an actor of the current map (`menumap.TheWorld:WillowGlobals_1`), so every map
  load brings a fresh instance with rebuilt `PlayerClassIdentifiers` / `PlayerNameIdentifiers`. The
  registration is idempotent and is re-applied before each roster read and at each level start.
- The DLC manager (`WillowDownloadableContentManager`) lives across maps; its lists are appended once.
- Gaige's class id carries the DLC link (`DlcCharacterDef`); her name id has `DlcCharDef = None`.

A save records the class path and the PackageId, so the package name marks S1 test saves as such.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import unrealsdk
from mods_base import get_pc, hook
from unrealsdk.hooks import Block
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from ..core import netobjects, saveedit, setup, texts
from ..diagnostics import log_debug
from . import actionskill, audio, boost

PACKAGE_NAME = "GD_AureliaDev"
PACKAGE_ID = 31
CHARACTER_NAME = "Aurelia"
# Her entry's texts in the game's other languages: TPS's own roster entry for her, which her build leaves out, has
# them in the Baroness Pack's text file for it (the build copies that file; core/texts.py asks the engine).
TEXT_FILE = "GD_CrocusPackageDef"
CLASS_TEXTS = "PlayerClassId.Baroness PlayerClassIdentifierDefinition"
NAME_TEXTS = "PlayerNameId.Baroness PlayerNameIdentifierDefinition"
UI_SORT_ORDER = 7
OWN_USAGE = "WillowGame.CustomizationUsage_ExtraPlayerO"
FIRST_SKILL_POINT_STAT = "STAT_PLAYER_FIRST_SKILL_POINT_CLASS_AURELIA"   # not a real stat: keeps Gaige's untouched

PACKAGE_DEF = "PackageDef_Aurelia"
CHARACTER_DEF = "CharacterDef_Aurelia"
CLASS_ID = "PlayerClassId_Aurelia"
NAME_ID = "PlayerNameId_Aurelia"
CLASS_DEF = "CharClass_Aurelia"
PROFILE = "Profile_Aurelia"
CLASS_PATH = f"{PACKAGE_NAME}.{CLASS_DEF}"

TEMPLATES = {
    PACKAGE_DEF: ("DownloadablePackageDefinition", "GD_TulipPackageDef.PackageDef_Tulip"),
    CHARACTER_DEF: ("DownloadableCharacterDefinition", "GD_TulipPackageDef.CharacterDef_Tulip"),
    CLASS_ID: ("PlayerClassIdentifierDefinition", "GD_TulipPackageDef.PlayerClassId.Mechromancer"),
    NAME_ID: ("PlayerNameIdentifierDefinition", "GD_TulipPackageDef.PlayerNameId.Mechromancer"),
    CLASS_DEF: ("PlayerClassDefinition", "GD_Tulip_Mechromancer.Character.CharClass_Mechromancer"),
    PROFILE: ("PlayerSaveGame", "GD_TulipPackageDef.Profiles.Profile_Mechromancer"),
}
OUR_NAMES = frozenset(TEMPLATES)

# Co-op (RESEARCH.md §6.73). Two games name an object to each other as a package and a place in it, and an object
# constructed at run time has no place: her class reached a host as None (a joining Aurelia had no body) and her
# name id reached the others as None (a name tag, a blank icon). So these come out of a file of blank objects
# (core/netobjects.py), in this order, which is their place: only ever add to the end. Her default save is not
# among them: no game is told of it.
NAMED = (PACKAGE_DEF, CHARACTER_DEF, CLASS_ID, NAME_ID, CLASS_DEF)
# In two files of the one package, as the game spreads its own packages over files: her package definition has to be
# there before the game's startup DLC install, and the others may not be in the game before they are filled from
# Gaige's, which load after it (the game lists a name id it finds loaded, and reads through its references: a blank
# one took the dev copy down, 2026-10-06).
EARLY_FILE = ("Aurelia_Roster", (PACKAGE_DEF,))
LATE_FILE = ("Aurelia_Roster_Class", (CHARACTER_DEF, CLASS_ID, NAME_ID, CLASS_DEF))
# A field that is empty on a blank object and not on a filled one: what is still blank gets Gaige's values, once.
# (Her package definition never had Gaige's: it is made before Gaige's is loaded.)
BLANK_SIGN = {CHARACTER_DEF: "ContentDisplayName", CLASS_ID: "ClassName", NAME_ID: "CharacterName",
              CLASS_DEF: "PawnArchetypePath"}

# Her converted TPS pawn, in the package the build installs in the game's cooked folder (the engine only
# finds packages by name that exist at startup). Used once it is installed; until then the class runs
# Gaige's. (Early builds crashed on spawn: her animation tree had holes where TPS-only nodes were; the
# converter now substitutes them.)
TPS_PAWN_PATH = "Crocus_Baroness_Streaming.Pawn_Baroness"
TPS_PAWN_FILE = "Crocus_Baroness_Streaming_SF.upk"
# Dev (M5): her TPS skill tree, from the same package (tools/tps2bl2.py's "character" build: the pawn
# plus the tree, its branches and skill definitions; the skills' behaviours are not converted yet).
TPS_SKILL_TREE_PATH = "Crocus_Baroness_Streaming.SkillTree.SkillTree_Baroness"

# Her converted packages carry TPS's copy of BL2's player master material. Whichever copy loads first
# wins the name, and TPS's has no shaders in BL2: when her pawn loaded before any BL2 character, she
# rendered flat blue and white (2026-09-30). This tiny base-game package holds BL2's own copy.
BL2_MASTER_PACKAGE = "CD_Siren_Skin_Default_SF"
BL2_MASTER_MATERIAL = "Common_Materials.Player.Master_Player"

# Her own UI art, as TPS's name id has it (GD_CrocusPackageDef.PlayerNameId.Baroness): the portrait (class select,
# skills menu), the party-list and co-op icons, and the HUD's action-skill icon and duration meter. The movies come with
# her converted startup package (classmods.load_startup). Gaige's name id, which ours is built from, names her own art
# in the same fields, so until these are set the class select, the party list and the HUD showed Gaige (the user,
# 2026-10-02: "I still see Gaige here"). TPS's meter keeps its bar at the clip's root; Gaige's one level deeper.
UI_MOVIES = {
    "StatusMenuGFxPortrait": "Cro_UI_CharacterPortraits.Aurelia",
    "CharacterIconSwfMovie": "UI_Cro_CharacterIcons.CharacterIcon_Aurelia",
    "CoopCharacterIconSwfMovie": "UI_Cro_HUD_CharacterIcons.Coop-aurelia-icon",
    "GFxActionSkillPortrait": "UI_Cro_HUD_AAIcons.AA-Aurelia",
    "GFxActionSkillStartExternalClip": "UI_Cro_HUD_AureliaAAMeter.UI_HUD_Cro_AureliaAAMeter",
}
UI_STRINGS = {"GFxActionSkillBarPath": "activeAbility.placeholderTexture"}

# Dev (M2/M7): her TPS default head and skin, from the converted CD_Baroness_* packages. Their usage
# class is TPS-only and loads as None, so they are pointed at her slot each session.
TPS_DEFAULT_CUSTOMIZATIONS = ("GD_DefaultCustoms_Crocus.Baroness.Head_Default",
                              "GD_DefaultCustoms_Crocus.Baroness.Skin_Default")

# Her files, built from the player's TPS install (builder.py, install.py). She joins the roster only if they existed
# when the game started: the engine finds packages by name only if they existed then. install.at_load() fixes the
# answer once an uninstall's last step has run and before a build can add files.
ESSENTIAL_FILES = tuple(f"WillowGame/CookedPCConsole/{name}" for name in (
    TPS_PAWN_FILE, "Crocus_Startup_SF.upk", "CD_Baroness_Head_Default_SF.upk", "CD_Baroness_Skin_Default_SF.upk",
    "CharTextures_crocus.tfc", "Textures_crocus.tfc"))
installed_at_start: bool | None = None

LGR_SUCCESS = 1
LGR_UNLOADED_DLC = 4
_RF_ROOTSET = 0x4000

# Whether the class uses its own customization slot (ExtraPlayerO) or keeps the template's.
use_own_usage = False

_objects: dict[str, UObject] = {}
_seen: set[str] = set()      # hooks that have fired for our objects, logged once each


def _log(msg: str) -> None:
    unrealsdk.logging.info(f"[Aurelia] roster: {msg}")


def _first(label: str) -> None:
    if label not in _seen:
        _seen.add(label)
        _log(f"first call for our objects: {label}")


def _find(cls: str, path: str) -> UObject | None:
    try:
        return unrealsdk.find_object(cls, path)
    except ValueError:
        return None


def _root(obj: UObject) -> None:
    flags = int(obj.ObjectFlags)
    if not flags & _RF_ROOTSET:
        obj.ObjectFlags = flags | _RF_ROOTSET


def is_ours(obj: UObject | None) -> bool:
    if obj is None or obj.Name not in OUR_NAMES:
        return False
    outer = obj.Outer
    return outer is not None and outer.Name == PACKAGE_NAME


def is_our_save(save: UObject | None) -> bool:
    return save is not None and is_ours(save.PlayerClassDefinition)


def _from_file(file: tuple[str, tuple[str, ...]]) -> UObject | None:
    stem, names = file
    return netobjects.load(stem, PACKAGE_NAME, [("WillowGame", TEMPLATES[name][0], name) for name in NAMED], names)


def _package() -> UObject:
    """Her roster's package: out of her roster's first file, which brings her package definition, blank;
    constructed, as up to 0.4.20, when that file can't be had."""
    pkg = _find("Package", PACKAGE_NAME)
    if pkg is None:
        pkg = _from_file(EARLY_FILE)
    if pkg is None:
        pkg = unrealsdk.construct_object("Package", None, PACKAGE_NAME)
    _root(pkg)
    return pkg


def named() -> bool:
    """Her class has a place other players' games can name: a player who joins can play her, and hers is seen."""
    return all(netobjects.placed(_find(TEMPLATES[name][0], f"{PACKAGE_NAME}.{name}")) for name in NAMED)


def ensure_package_def() -> UObject:
    """Our DLC package definition, made (with no template: Gaige's isn't loaded yet) before the game's startup DLC
    install. When that install finishes, the game lists every package definition in memory and opens each one's
    audio packs, `Audio_Banks_<DLCName>.pck`, that once (BL2's exe, read 2026-10-03; audio.py). `_build` finds this
    object and uses it."""
    pkg = _package()            # first: her roster file brings the object, and nothing may be made over it
    package_def = _find(TEMPLATES[PACKAGE_DEF][0], f"{PACKAGE_NAME}.{PACKAGE_DEF}")
    if package_def is None:
        package_def = unrealsdk.construct_object(TEMPLATES[PACKAGE_DEF][0], pkg, PACKAGE_DEF)
    _root(package_def)
    package_def.PackageId = PACKAGE_ID
    package_def.PackageMask = 1
    package_def.PackageDisplayName = "Aurelia"
    package_def.DLCName = "Aurelia"
    package_def.SeasonPassId = 0
    return package_def


# Cold as Ice's own cooldown (TPS: 21 s active, 35 s cooldown). Her class is built from Gaige's, so its
# SkillCooldownPoolDefinition points at the Mechromancer's Deathtrap pool (Cooldown_DeathTrap, 60 s): her action
# skill runs a 60 s cooldown where the card says 35 (Nexus; M0m013's "60 s timer"). Give her a pool of her own.
COOLDOWN_POOL_NAME = "ActiveSkillCooldownPool_Baroness"
COLD_AS_ICE_COOLDOWN = 35.0


def _fix_cooldown_pool(pkg: UObject, class_def: UObject) -> None:
    """A cooldown pool of her own at 35 s, in place of the Mechromancer's Deathtrap pool the template leaves on her.
    It is templated from that pool, so it keeps the same ActiveSkillCooldown resource and BL2's cooldown-rate
    reduction (her Short Summer and Cold Advance, and any gear) applies to it as to every class; only the max is 35."""
    template = class_def.SkillCooldownPoolDefinition
    if template is None:
        _log("class has no cooldown pool to base hers on; left as is")
        return
    pool = _find("ResourcePoolDefinition", f"{PACKAGE_NAME}.{COOLDOWN_POOL_NAME}")
    if pool is None:
        pool = unrealsdk.construct_object("ResourcePoolDefinition", pkg, COOLDOWN_POOL_NAME, 0, template)
    maximum = pool.BaseMaxValue
    maximum.BaseValueConstant = COLD_AS_ICE_COOLDOWN
    maximum.BaseValueAttribute = None
    maximum.BaseValueScaleConstant = 1.0
    pool.BaseMaxValue = maximum
    _root(pool)
    class_def.SkillCooldownPoolDefinition = pool
    _log(f"cooldown pool: hers at {COLD_AS_ICE_COOLDOWN:.0f} s (was {template.Name})")


def _build() -> dict[str, UObject] | None:
    """Our roster objects, constructed from Gaige's on first use. None while a template is missing."""
    if _objects and all(_find(TEMPLATES[n][0], f"{PACKAGE_NAME}.{n}") is not None for n in OUR_NAMES):
        return _objects

    templates = {name: _find(cls, path) for name, (cls, path) in TEMPLATES.items()}
    missing = [TEMPLATES[n][1] for n, t in templates.items() if t is None]
    if missing:
        _log(f"templates not resident yet: {missing}")
        return None

    pkg = _package()
    _from_file(LATE_FILE)       # the others, blank, and filled right below: nothing of the game's runs in between
    objs: dict[str, UObject] = {}
    for name, (cls, _path) in TEMPLATES.items():
        obj = _find(cls, f"{PACKAGE_NAME}.{name}")
        if obj is None:
            obj = unrealsdk.construct_object(cls, pkg, name, 0, templates[name])
        elif name in BLANK_SIGN and not str(getattr(obj, BLANK_SIGN[name])):
            left = netobjects.fill(obj, templates[name])        # out of her roster file, blank: Gaige's values
            if left:
                _log(f"{name}: not copied from Gaige's: {left}")
        _root(obj)
        objs[name] = obj

    package_def = objs[PACKAGE_DEF]
    package_def.PackageId = PACKAGE_ID
    package_def.PackageMask = 1
    package_def.PackageDisplayName = "Aurelia"
    package_def.DLCName = "Aurelia"
    package_def.SeasonPassId = 0

    character_def = objs[CHARACTER_DEF]
    character_def.PackageDef = package_def
    character_def.ContentId = 1
    character_def.LicenseMask = 1
    character_def.ContentDisplayName = "Aurelia"

    class_id = objs[CLASS_ID]
    class_id.ClassName = "Baroness"
    class_id.LocalizedClassName = texts.localized(CLASS_TEXTS, "LocalizedClassName", TEXT_FILE, "BARONESS")
    class_id.LocalizedClassNameNonCaps = texts.localized(CLASS_TEXTS, "LocalizedClassNameNonCaps", TEXT_FILE, "Baroness")
    class_id.StatPlayerFirstSkillPoint = FIRST_SKILL_POINT_STAT
    class_id.DlcCharacterDef = character_def

    class_def = objs[CLASS_DEF]
    name_id = objs[NAME_ID]
    profile = objs[PROFILE]

    name_id.CharacterName = CHARACTER_NAME
    about = "An aristocrat with a cold heart and colder weapons."
    name_id.LocalizedCharacterName = texts.localized(NAME_TEXTS, "LocalizedCharacterName", TEXT_FILE, CHARACTER_NAME)
    name_id.LocalizedCharacterDescription = texts.localized(NAME_TEXTS, "LocalizedCharacterDescription", TEXT_FILE, about)
    name_id.LocalizedPreferredWeaponDescription = texts.localized(NAME_TEXTS, "LocalizedPreferredWeaponDescription",
                                                                  TEXT_FILE, about)
    name_id.LocalizedActionSkillDescription = texts.localized(NAME_TEXTS, "LocalizedActionSkillDescription", TEXT_FILE,
                                                              "Cold as Ice")
    name_id.CharacterClassId = class_id
    name_id.DefaultSaveGame = profile
    name_id.UISortOrder = UI_SORT_ORDER
    name_id.IsDefaultNewCharacter = False
    name_id.bShouldOwnDLCToBeVisible = False
    name_id.DlcCharDef = None

    class_def.CharacterNameId = name_id
    class_def.GotFirstSkillPointStatID = FIRST_SKILL_POINT_STAT
    class_def.PlayerClassAchievementData = []
    if _tps_pawn_installed():
        global use_own_usage  # noqa: PLW0603 - her own pawn wears her own head/skin (ExtraPlayerO)
        use_own_usage = True
        ensure_bl2_master_material()
        class_def.PawnArchetypePath = TPS_PAWN_PATH
        class_def.SkillTreePath = TPS_SKILL_TREE_PATH
    apply_usage(class_def)

    profile.PlayerClassDefinition = class_def
    _fix_cooldown_pool(pkg, class_def)

    _objects.clear()
    _objects.update(objs)
    _log(f"built {len(objs)} roster objects in {PACKAGE_NAME} (PackageId {PACKAGE_ID}); other players' games "
         + ("can name them" if named() else "can't name them: only the host can play her"))
    return _objects


def apply_usage(class_def: UObject | None = None) -> None:
    """Point the class at ExtraPlayerO, or back at the template's slot."""
    class_def = class_def or _objects.get(CLASS_DEF)
    if class_def is None:
        return
    if use_own_usage:
        class_def.EligibleUsage = [unrealsdk.find_class(OWN_USAGE.split(".")[-1])]
    else:
        template = _find(*TEMPLATES[CLASS_DEF])
        if template is not None:
            class_def.EligibleUsage = list(template.EligibleUsage)


def ensure_bl2_master_material() -> None:
    """Make BL2's Master_Player resident (and keep it) before any of her packages load."""
    master = _find("Material", BL2_MASTER_MATERIAL)
    if master is None:
        unrealsdk.load_package(BL2_MASTER_PACKAGE)
        master = _find("Material", BL2_MASTER_MATERIAL)
        _log(f"loaded {BL2_MASTER_PACKAGE} for BL2's {BL2_MASTER_MATERIAL}: {master is not None}")
    if master is not None:
        _root(master)


# Her skills live in packages that exist only inside her streaming package (forced exports such as
# Crocus_Baroness_Huntress), so a save's skill names can't be loaded on their own: after a cold start
# all 38 of a test save's skills resolved to None, which would have dropped her spent points on the
# next save (2026-09-30). So her streaming package is loaded before any save is read, and her tree is
# rooted, which keeps its branches and skills resident for the session. Her audio bundle is installed
# first when it exists (M6): her banks are made from the pck files mapped when her package loads.
def ensure_her_skills() -> None:
    tree = _find("SkillTreeDefinition", TPS_SKILL_TREE_PATH)
    if tree is None:
        ensure_bl2_master_material()
        audio.ensure_installed("her package")
        actionskill.allow_base_class()      # her Cold as Ice archetype is a plain ActionSkill (abstract in BL2)
        how = "pawn-data manager" if _load_as_pawn_data() else "SDK"
        if how == "SDK" or _find("SkillTreeDefinition", TPS_SKILL_TREE_PATH) is None:
            how = "SDK"
            unrealsdk.load_package(TPS_PAWN_FILE.removesuffix(".upk"))
        tree = _find("SkillTreeDefinition", TPS_SKILL_TREE_PATH)
        _log(f"loaded {TPS_PAWN_FILE} for her skills ({how}): {tree is not None}")
    if tree is not None:
        _root(tree)
    keep_her_body()


def keep_her_body() -> bool:
    """Her body's template kept in memory for the session, as her tree is (co-op; RESEARCH.md §6.73). A game tells
    the others which packages it has, and is sent a player's body only as a template in one of them. The rooted tree
    keeps her package itself alive, so a game never says it has unloaded it; but a map change (joining a game is
    one) dropped everything in it the tree doesn't hold, the template among them. The host then sent its Aurelia's
    body, the joining game couldn't find the template, and dropped that body for good: nobody who joined saw her,
    whatever they played. True when the template is there and kept."""
    template = _find("WillowPlayerPawn", TPS_PAWN_PATH)
    if template is None:
        if "no body template" not in _seen:
            _seen.add("no body template")
            _log(f"{TPS_PAWN_PATH} isn't resident: other players' games won't be able to make her body")
        return False
    _root(template)
    return True


def built(name: str) -> UObject:
    """One of the roster objects, by its name here (CLASS_ID...). They exist before the setup runs: `register` builds
    them first."""
    return _objects[name]


def has_tps_tree() -> bool:
    """The class runs her converted pawn and skill tree: always, once her files are installed."""
    class_def = _objects.get(CLASS_DEF)
    return class_def is not None and class_def.SkillTreePath == TPS_SKILL_TREE_PATH


def _load_as_pawn_data() -> bool:
    """Her package through the game's pawn-data manager, the way it loads a character's data. That load also
    makes her Wwise banks (`<file>_SFX` / `_Voice`) from the audio mapped at that moment; a plain SDK load makes
    none, and the manager never loads a package twice (measured 2026-10-01). False without a manager or a
    player controller yet."""
    pc = get_pc(possibly_loading=True)
    manager = next((o for o in unrealsdk.find_all("WillowPlayerPawnDataManager", exact=False)
                    if not o.Name.startswith("Default__")), None)
    if pc is None or manager is None:
        return False
    return bool(manager.LoadDataPackage(TPS_PAWN_PATH.split(".")[0], pc))


def _tps_pawn_installed() -> bool:
    return (Path.cwd().parents[1] / "WillowGame" / "CookedPCConsole" / TPS_PAWN_FILE).is_file()


def her_files_installed() -> bool:
    root = Path.cwd().parents[1]
    return all((root / rel).is_file() for rel in ESSENTIAL_FILES)


def installed() -> bool:
    """Her files existed when the game started (fixed at the mod's load; see ESSENTIAL_FILES)."""
    global installed_at_start  # noqa: PLW0603
    if installed_at_start is None:
        installed_at_start = her_files_installed()
    return installed_at_start


def apply_ui(name_id: UObject | None = None) -> bool:
    """Her portrait, icons and action-skill art on her name id (and the level-30 entry's copy), once her startup package
    has brought the movies. They are rooted: nothing else references them before the name id does, and a GC between
    the load and this call would free them. Idempotent; False while the movies aren't resident (Gaige's art stays)."""
    name_id = name_id or _objects.get(NAME_ID)
    if name_id is None:
        return False
    movies = {field: _find("SwfMovie", path) for field, path in UI_MOVIES.items()}
    if any(movie is None for movie in movies.values()):
        if "ui missing" not in _seen:
            _seen.add("ui missing")
            _log(f"her UI movies aren't resident: {[UI_MOVIES[f] for f, m in movies.items() if m is None]}")
        return False
    changed = False
    for field, movie in movies.items():
        _root(movie)
        if getattr(name_id, field) != movie:
            setattr(name_id, field, movie)
            changed = True
    for field, text in UI_STRINGS.items():
        if str(getattr(name_id, field)) != text:
            setattr(name_id, field, text)
            changed = True
    if changed:
        boost.mirror(name_id)
        _log("her portrait, icons and action-skill art are on her name id")
    return True


def fix_tps_customizations() -> None:
    """Point her resident TPS default head/skin at her customization slot (idempotent)."""
    usage = unrealsdk.find_class(OWN_USAGE.split(".")[-1])
    for path in TPS_DEFAULT_CUSTOMIZATIONS:
        custom = _find("CustomizationDefinition", path)
        if custom is not None and list(custom.UsageFlags) != [usage]:
            custom.UsageFlags = [usage]


def _willow_globals() -> UObject | None:
    return unrealsdk.find_class("WillowGlobals").ClassDefaultObject.GetWillowGlobals()


_manager: UObject | None = None


def _dlc_manager() -> UObject | None:
    """The DLC manager (it lives across maps; found once, since finding it scans every object)."""
    global _manager  # noqa: PLW0603
    if _manager is None:
        _manager = next((o for o in unrealsdk.find_all("WillowDownloadableContentManager", exact=False)
                         if not o.Name.startswith("Default__")), None)
    return _manager


def _append_once(array: Any, obj: UObject) -> bool:
    path = obj._path_name()
    if any(x is not None and x._path_name() == path for x in array):
        return False
    array.append(obj)
    return True


def register(willow_globals: UObject | None = None, why: str = "") -> bool:
    """Idempotent and cheap after the first time: builds the roster, runs the mod's one-time setup (core/setup.py:
    every feature's objects, packages and items, before any save is read), and makes sure the current WillowGlobals and
    the DLC manager list her."""
    log_debug(f"roster registration started: {why or 'unspecified'}")
    if not installed():
        if "not installed" not in _seen:
            _seen.add("not installed")
            _log("not registered: her files weren't built when the game started (install.py builds them)")
        log_debug("roster registration skipped: files were not installed at game start")
        return False
    objs = _build()
    if objs is None:
        log_debug("roster registration stopped: required roster objects unavailable")
        return False
    log_debug("roster objects built")
    setup_done = setup.run()
    log_debug(f"one-time setup returned complete={setup_done}")
    fix_tps_customizations()
    if setup_done and "ui applied" not in _seen:
        try:
            if apply_ui(objs[NAME_ID]):
                _seen.add("ui applied")
        except Exception as ex:  # noqa: BLE001 - looks only; never let it block registration
            _seen.add("ui applied")
            _log(f"her UI art not applied: {type(ex).__name__}: {ex}")
    manager = _dlc_manager()
    if manager is not None:
        added = [
            _append_once(manager.ContentPackages, objs[PACKAGE_DEF]),
            _append_once(manager.AllContent, objs[CHARACTER_DEF]),
            _append_once(manager.Characters, objs[CHARACTER_DEF]),
        ]
        if any(added):
            _log(f"added to the DLC manager ({why})")
    willow_globals = willow_globals or _willow_globals()
    if willow_globals is None:
        return False
    added = [
        _append_once(willow_globals.PlayerClassIdentifiers, objs[CLASS_ID]),
        _append_once(willow_globals.PlayerNameIdentifiers, objs[NAME_ID]),
    ]
    if any(added):
        _log(f"added to {willow_globals._path_name()} ({why})")
    try:
        boost.register(willow_globals, objs[NAME_ID], objs[CLASS_ID], objs[CLASS_DEF], objs[PROFILE], PACKAGE_ID)
    except Exception as ex:  # noqa: BLE001 - the boosted entry never blocks her own
        if "boost failed" not in _seen:
            _seen.add("boost failed")
            _log(f"level-30 entry not registered: {type(ex).__name__}: {ex}")
    log_debug(f"roster registration completed: {why or 'unspecified'}")
    return True


def status() -> list[str]:
    lines = []
    g = _willow_globals()
    lines.append(f"WillowGlobals: {g._path_name() if g else None}")
    if g is not None:
        lines.append(f"  class ids: {[x.Name for x in g.PlayerClassIdentifiers if x is not None]}")
        lines.append(f"  name ids: {[x.Name for x in g.PlayerNameIdentifiers if x is not None]}")
    m = _dlc_manager()
    if m is not None:
        lines.append(f"DLC manager characters: {[x._path_name() for x in m.Characters if x is not None]}")
    lines.append(f"objects: {sorted(n for n in OUR_NAMES if _find(TEMPLATES[n][0], f'{PACKAGE_NAME}.{n}'))}")
    lines.append(f"other players' games can name them: {named()} ({'; '.join(netobjects.status())})")
    lines.append(f"hooks seen: {sorted(_seen)}")
    return lines


# ---------------------------------------------------------------- licensing, for our objects only
@hook("WillowGame.DownloadableCharacterDefinition:CanPlayAs")
@hook("WillowGame.DownloadableContentDefinition:IsLicensed")
@hook("WillowGame.DownloadableContentDefinition:IsInstalled")
@hook("WillowGame.DownloadableContentDefinition:CanConsume")
@hook("WillowGame.DownloadablePackageDefinition:IsFullyLicensed")
@hook("WillowGame.DownloadablePackageDefinition:IsFullyInstalled")
def _own_content_ok(obj: UObject, _args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    if is_ours(obj):
        _first(func.func.Name)
        return Block, True
    return None


@hook("WillowGame.WillowDownloadableContentManager:IsPackageFullyLicensed")
@hook("WillowGame.WillowDownloadableContentManager:IsPackageFullyInstalled")
def _own_package_ok(_obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    if is_ours(args.DownloadablePackageDef):
        _first(f"manager.{func.func.Name}")
        return Block, True
    return None


@hook("WillowGame.WillowDownloadableContentManager:IsContentLicensed")
@hook("WillowGame.WillowDownloadableContentManager:IsContentInstalled")
def _own_manager_content_ok(_obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    if is_ours(args.DownloadableContentDef):
        _first(f"manager.{func.func.Name}")
        return Block, True
    return None


@hook("WillowGame.CharacterSelectionReduxGFxMovie:GetHasPurchaseInfoForDlc")
def _purchase_info(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    # Observed only: the class is owned (CanPlayAs), so no store information should be needed.
    if is_ours(args.DlcDef):
        _first("GetHasPurchaseInfoForDlc")


# ---------------------------------------------------------------- keeping the roster registered
@hook("WillowGame.WillowGlobals:GetUISortedValidPlayerNameIdentifiers")
@hook("WillowGame.WillowGlobals:GetPlayerNameIdentifierDefinition")
@hook("WillowGame.WillowGlobals:GetPlayerClassIdentifierDefinition")
@hook("WillowGame.WillowGlobals:GetDefaultPlayerSaveGame")
def _before_roster_read(obj: UObject, _args: WrappedStruct, _ret: Any, func: BoundFunction) -> None:
    register(obj, func.func.Name)


@hook("WillowGame.WillowPlayerController:StartupLoadLastSaveGame")
@hook("WillowGame.WillowPlayerController:LoadGame")
@hook("WillowGame.WillowSaveGameManager:BeginLoadGame")
@hook("WillowGame.FrontendGFxMovie:Start")
@hook("Engine.WorldInfo:NotifyMatchStarted")
def _before_load(_obj: UObject, _args: WrappedStruct, _ret: Any, func: BoundFunction) -> None:
    hook_name = func.func.Name
    if hook_name == "BeginLoadGame":
        log_debug(f"save-load hook entered: {hook_name}; filename={_args.Filename}")
    else:
        log_debug(f"save-load hook entered: {hook_name}")
    register(None, hook_name)
    log_debug(f"save-load hook completed: {hook_name}")


# ---------------------------------------------------------------- saves
@hook("WillowGame.WillowPlayerController:PlayerIsLicensedToSaveGame")
def _licensed_to_save(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> Any:
    our_save = is_our_save(args.SaveGame)
    files_installed = installed() if our_save else False
    log_debug(
        f"PlayerIsLicensedToSaveGame: aurelia_save={our_save}; files_installed={files_installed}"
    )
    if our_save and files_installed:
        _first("PlayerIsLicensedToSaveGame")
        return Block, True
    return None


@hook("WillowGame.WillowGFxMenuHelperSaveGame:LoadSelectedCharacter")
def _clear_unloaded_flag(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    log_debug("LoadSelectedCharacter entered")
    if not register(None, "LoadSelectedCharacter"):
        log_debug("LoadSelectedCharacter skipped roster flag check: registration unavailable")
        return                      # without her files her saves stay "DLC not installed", as BL2 shows them
    saves = obj.SaveGames
    idx = obj.CurrentSelection
    if 0 <= idx < len(saves):
        entry = saves[idx]
        is_aurelia_character = entry.PlayerClassDefName == CLASS_PATH
        log_debug(f"LoadSelectedCharacter selected_index={idx}; aurelia_character={is_aurelia_character}")
        if is_aurelia_character:
            was_unloaded = bool(entry.bIsUnloadedDlcCharacter)
            log_debug(f"LoadSelectedCharacter unloaded_dlc_flag={was_unloaded}")
            if was_unloaded:
                _first("LoadSelectedCharacter(bIsUnloadedDlcCharacter)")
                entry.bIsUnloadedDlcCharacter = False
                saves[idx] = entry
                log_debug("LoadSelectedCharacter cleared Aurelia's unloaded-DLC flag")
    else:
        log_debug(f"LoadSelectedCharacter selection out of range: index={idx}; saves={len(saves)}")


@hook("WillowGame.WillowPlayerController:FinishSaveGameLoad")
def _fix_load_result(obj: UObject, args: WrappedStruct, _ret: Any, func: BoundFunction) -> Any:
    """The native load reports our save as unloaded DLC (4) and, on the menu, skips rebuilding the
    stand-in; so a character picked from Load Character kept showing the previous stand-in (measured
    2026-09-30). Re-run the call as a success that refreshes the stand-in."""
    our_save = is_our_save(args.SaveGame)
    files_installed = installed() if our_save else False
    log_debug(
        f"FinishSaveGameLoad entered: aurelia_save={our_save}; files_installed={files_installed}"
    )
    if not our_save or not files_installed:
        log_debug("FinishSaveGameLoad passing through unchanged")
        return None
    result, refresh = int(args.LoadResult), bool(args.bShouldRefreshStandIn)
    log_debug(
        f"FinishSaveGameLoad result={result}; refresh_stand_in={refresh}"
    )
    _log(f"FinishSaveGameLoad for our save: LoadResult={result} bShouldRefreshStandIn={refresh}")
    on_menu = obj.WorldInfo is not None and obj.WorldInfo.IsMenuLevel()
    if result == LGR_UNLOADED_DLC or (on_menu and not refresh):
        args.LoadResult = LGR_SUCCESS if result == LGR_UNLOADED_DLC else result
        args.bShouldRefreshStandIn = args.bShouldRefreshStandIn or on_menu
        log_debug(
            f"FinishSaveGameLoad overriding result={args.LoadResult}; "
            f"refresh_stand_in={args.bShouldRefreshStandIn}; on_menu={on_menu}"
        )
        override_result = func(args)
        log_debug("FinishSaveGameLoad override call completed")
        return Block, override_result
    log_debug(f"FinishSaveGameLoad left unchanged; on_menu={on_menu}")
    return None


# Her TPS head/skin definitions arrive with her pawn package, after the startup save load has
# resolved the saved customizations; fixing their usage in register() came too late for the menu
# stand-in, which then stayed hidden (2026-09-30). Fix them right before customizations are resolved.
@hook("WillowGame.PlayerStandIn:GetDesiredCustomizationOfType")
@hook("WillowGame.WillowPlayerPawn:GetDesiredCustomizationOfType")
@hook("WillowGame.PlayerStandIn:PostInitBodyComposition")
@hook("WillowGame.WillowPlayerController:ApplyPlayerCustomizationData")
def _before_customizations(_obj: UObject, _args: WrappedStruct, _ret: Any, func: BoundFunction) -> None:
    _seen.add(func.func.Name)
    fix_tps_customizations()


def _dump(dumps: saveedit.Dumps) -> None:
    """For the save editor's data: her class, its DLC entries and her customizations."""
    class_def, character_def = _objects.get(CLASS_DEF), _objects.get(CHARACTER_DEF)
    package_def = _objects.get(PACKAGE_DEF)
    if class_def is None or character_def is None or package_def is None:
        return
    dumps.put("Downloadable Packages", package_def._path_name(),
              {"id": int(package_def.PackageId), "dlc_name": str(package_def.DLCName),
               "display_name": str(package_def.PackageDisplayName)})
    dumps.put("Downloadable Contents", character_def._path_name(),
              {"id": int(character_def.ContentId), "name": str(character_def.ContentDisplayName),
               "package": package_def._path_name(), "type": "Character"})
    dumps.put("Player Classes", class_def._path_name(),
              {"name": CHARACTER_NAME, "class": "Baroness", "sort_order": UI_SORT_ORDER,
               "dlc": character_def._path_name(), "usage": OWN_USAGE.rpartition("_")[2]})
    for outer in ("GD_AllCustoms_crocus.Baroness", "GD_DefaultCustoms_Crocus.Baroness"):
        for custom in unrealsdk.find_all("CustomizationDefinition", exact=False):
            if not custom._path_name().startswith(outer + "."):
                continue
            kind = str(custom.CustomizationType.Name if custom.CustomizationType else "").removeprefix(
                "CustomizationType_")
            if kind not in ("Head", "Skin"):
                continue
            dumps.put("Customizations", custom._path_name(),
                      {"name": str(custom.CustomizationName), "type": kind,
                       "usage": [u.Name.removeprefix("CustomizationUsage_") for u in custom.UsageFlags
                                 if u is not None]})


saveedit.CONTRIBUTORS["character"] = _dump

HOOKS = (
    _before_customizations,
    _own_content_ok,
    _own_package_ok,
    _own_manager_content_ok,
    _purchase_info,
    _before_roster_read,
    _before_load,
    _licensed_to_save,
    _clear_unloaded_flag,
    _fix_load_result,
)
