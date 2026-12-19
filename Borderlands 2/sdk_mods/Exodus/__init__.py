import os
import re
from configparser import ConfigParser
from typing import Any, List

import unrealsdk  # type: ignore

from Mods.ModMenu import EnabledSaveType, Game, LoadModSettings, OptionManager, RegisterMod, SDKMod

from . import (
    assignor,
    backpack,
    bl2tools,
    constructor,
    hookmanager,
    hotfix_manager,
    logging,
    options,
    redeemable,
    spawner,
)
from . import bl2pysave as pysave
from . import custompawns as pawns
from . import dynamicpools as dp
from . import matinstconsts as mat


class Exodus(SDKMod):
    Name = "BL2: Exodus"
    Version = "1.2.0"
    Description = (
        "An extensive reimagining of Borderlands BL2's core mechanics and items.\n" 
        f"With the addition of countless new unique weapons and items.\n\nVersion: {Version}"
    )
    Author = "Juso | Exotek"
    Types = unrealsdk.ModTypes.Content
    SupportedGames = Game.BL2
    SaveEnabledState = EnabledSaveType.LoadOnMainMenu

    Options = options.ALL_OPTIONS

    def __init__(self) -> None:
        self.ini_works: bool = Exodus.check_willow_engine_ini()
        self.FILE_PATH: str = os.path.dirname(os.path.realpath(__file__))
        self.config: ConfigParser = ConfigParser(comment_prefixes="/", allow_no_value=True)
        self.config.read(os.path.join(self.FILE_PATH, "settings.ini"))
        if self.config.getboolean("main", "optimize_on_startup"):
            self.config.set("main", "optimize_on_startup", "false")
            with open(os.path.join(self.FILE_PATH, "settings.ini"), "w") as f:
                self.config.write(f)
            Exodus.optimize()

        logging.logger = logging.Logger(
            self.config.get("main", "log_level").strip(),
            self.config.getboolean("main", "log_all_calls", fallback=False),
        )
        logging.logger.debug(
            f"[EXODUS STARTUP] constructing runtime components (log_level={logging.logger.level})"
        )

        self.Constructor = constructor.Constructor(self.FILE_PATH)
        self.HotfixMan = hotfix_manager.Hotfixer(
            self.FILE_PATH,
            self.config.get("main", "hotfix_set_partition", fallback="all").strip().casefold(),
        )
        self.Pawns = pawns.Pawns(self.FILE_PATH)
        self.Saves = pysave.PySave(self.FILE_PATH)
        self.Assignor = assignor.Assignor(self.FILE_PATH)
        self.Materials = mat.Materials(self.FILE_PATH)
        self.Pools = dp.Pools(self.FILE_PATH)
        self.Backpack = backpack.Backpack()
        self.Spawner = spawner.Spawner(self.FILE_PATH)
        self.Redeemable = redeemable.Redeemable(self.FILE_PATH)
        self.initial_spawn = True
        logging.logger.debug("[EXODUS STARTUP] runtime components constructed")

    def ModOptionChanged(self, option: OptionManager.Options.Base, new_value: Any) -> None:  # noqa: ANN401, N802
        option.Callback(new_value)  # type: ignore

    def Enable(self) -> None:  # noqa: N802
        logging.logger.debug("[EXODUS STARTUP] Enable entered")
        super().Enable()
        logging.logger.debug("[EXODUS STARTUP] SDK base Enable completed")
        if not self.ini_works:
            pc = bl2tools.get_player_controller()
            pc.GFxUIManager.ShowTrainingDialog(
                "Documents>My Games>Borderlands 2>WillowGame>Config>WillowEngine.ini Please Change "
                "bForceNoMovies=TRUE to bForceNoMovies=FALSE.\nIf you do not change it, Exodus won't work. Make sure "
                "to restart the game after making these changes.",
                "Note", 
                10,
            )
            raise Exception("Won't enable Exodus with bForceNoMovies .ini Tweak!")

        if Game.GetCurrent() == Game.AoDK:
            logging.logger.debug("[EXODUS STARTUP] enabling AoDK capstone hooks")
            capstones.enable_hooks()

        bypass_components = {
            name.strip().casefold()
            for name in self.config.get("main", "bypass_components", fallback="").split(",")
            if name.strip()
        }
        if bypass_components:
            logging.logger.debug(
                f"[EXODUS STARTUP] component bypass active: {', '.join(sorted(bypass_components))}"
            )

        for name, component in (
            ("constructor", self.Constructor),
            ("hotfix manager", self.HotfixMan),
            ("custom pawns", self.Pawns),
            ("dynamic pools", self.Pools),
            ("materials", self.Materials),
            ("saves", self.Saves),
            ("assignor", self.Assignor),
            ("backpack", self.Backpack),
            ("spawner", self.Spawner),
            ("hook manager", hookmanager.instance),
            ("redeemable", self.Redeemable),
        ):
            if name.casefold() in bypass_components:
                logging.logger.debug(f"[EXODUS STARTUP] component bypassed by settings.ini: {name}")
                continue
            if name == "saves" and self.config.getboolean("main", "bypass_save_hooks", fallback=False):
                logging.logger.debug(
                    "[EXODUS SAVE TRACE] saves component bypassed by settings.ini "
                    "(bypass_save_hooks=true)"
                )
                continue
            logging.logger.debug(f"[EXODUS STARTUP] enabling {name}")
            component.Enable()
            logging.logger.debug(f"[EXODUS STARTUP] enabled {name}")
        logging.logger.info("Everything setup and ready to play :)")
        if not self.config.getboolean("main", "has_seen_version_notes"):
            self.config.set("main", "has_seen_version_notes", "true")
            with open(os.path.join(self.FILE_PATH, "settings.ini"), "w") as f:
                self.config.write(f)
            self.show_version_notes()

        logging.logger.debug("[EXODUS STARTUP] loading mod settings")
        LoadModSettings(self)

        def update_nested(nested_option: OptionManager.Options.Base) -> None:
            if isinstance(nested_option, OptionManager.Options.Value):
                self.ModOptionChanged(nested_option, nested_option.CurrentValue)
            elif isinstance(nested_option, OptionManager.Options.Nested):
                for child in nested_option.Children:
                    update_nested(child)

        logging.logger.debug("[EXODUS STARTUP] applying mod option callbacks")
        for option in self.Options:
            update_nested(option)
        logging.logger.debug("[EXODUS STARTUP] mod option callbacks applied")

        def init_spawn(_caller: unrealsdk.UObject, _function: unrealsdk.UFunction, _params: unrealsdk.FStruct) -> bool:
            if self.initial_spawn:
                pc = bl2tools.get_player_controller()
                if pc is not None:
                    hud = pc.GetHUDMovie()
                    if hud is not None:
                        self.initial_spawn = False
                        hud.ClearTrainingText()
                        hud.AddTrainingText(
                            "Everything seems to be up and running.\nIf you encounter"
                            " any issues please report it to us on Discord."
                            "\n\nGood luck on the hunt, Vault Hunter!",
                            f"Exodus V.: {self.Version} Is Running",
                            8.000000, (), "", False, 0,
                            pc.PlayerReplicationInfo, True,
                        )
            return True

        logging.logger.debug("[EXODUS STARTUP] registering initial-spawn hook")
        unrealsdk.RegisterHook("WillowGame.WillowHUD.CreateWeaponScopeMovie", "ExodusRunningMsg", init_spawn)
        logging.logger.debug("[EXODUS STARTUP] Enable completed")

    def Disable(self) -> None:  # noqa: N802
        pc = bl2tools.get_player_controller()
        pc.GFxUIManager.ShowTrainingDialog(
            f"If you are trying to disable {self.Name}, this is only possible by closing your game.\n"
            f"This is due to too many changes that cannot be reverted.",
            "Disable", 5,
        )

    @staticmethod
    def optimize() -> None:
        path = os.path.dirname(os.path.realpath(__file__))
        for extension in (".construct", ".loaded", ".mission", ".itempool", ".assign",
                          ".set", ".lootable", ".reward", ".material", ".popdef", ".pawn", ".spawn"):
            with open(os.path.join(path, "src", f"MASTER{extension}"), "w", encoding="cp1252") as master_file:
                for root, dirs, files in os.walk(path):
                    for file in files:
                        if file.split(".")[0] == "MASTER":
                            continue
                        if file.lower().endswith(extension):
                            with open(os.path.join(root, file), encoding="cp1252") as f:
                                for line in f:
                                    if not line.rstrip():
                                        continue
                                    if line.lstrip()[0] != "-":
                                        master_file.write(f"{line.rstrip()}\n")
            for root, dirs, files in os.walk(path):
                for file in files:
                    if file == f"MASTER{extension}":
                        continue
                    if file.lower().endswith(extension):
                        os.remove(os.path.join(root, file))
        hfiles = []
        keys = []
        vals = []
        for root, dirs, filenames in os.walk(path):
            for file in filenames:
                # .definition as alternative suffix support for Exodus
                if file.lower().endswith(".definition") or file.lower().endswith(".blcm"):
                    hfiles.append(os.path.join(root, file))
        SparkServiceConfiguration = None
        set_cmd = "set {} {} ({})\n"
        with open(os.path.join(path, "src", "MASTER.definition"), "w", encoding="cp1252") as merge_fp:
            for file in hfiles:
                with open(file, encoding="cp1252") as fp:
                    for line in fp:
                        if line.lstrip().lower().startswith("set"):
                            if "SparkService" not in line:
                                merge_fp.write(line)
                            else:
                                _split = line.split(maxsplit=3)
                                attr = _split[2]  # set0 Object1 attribute2 value3:
                                to_merge = _split[3].rstrip()
                                if attr.lower() == "keys":
                                    keys.append(to_merge[1:-1])
                                elif attr.lower() == "values":
                                    vals.append(to_merge[1:-1])

            for x in unrealsdk.FindAll("SparkServiceConfiguration"):
                if x.ServiceName == "Micropatch":
                    SparkServiceConfiguration = x.PathName(x)  # noqa: N806
                    break
            if not SparkServiceConfiguration:
                SparkServiceConfiguration = "Transient.SparkServiceConfiguration_0"  # noqa: N806
                merge_fp.write("set Transient.SparkServiceConfiguration_0 ServiceName Micropatch\n")
                merge_fp.write("set Transient.SparkServiceConfiguration_0 ConfigurationGroup Default\n")
                gb_acc = unrealsdk.FindAll("GearboxAccountData")[-1]
                merge_fp.write(
                    f"set {gb_acc.PathName(gb_acc)} Services (Transient.SparkServiceConfiguration_0)\n",
                )

            # remove double gearbox hotfixes
            all_keys = ",".join(keys)
            all_vals = ",".join(vals)

            pat = re.compile(r"\"([^\"\\]*(?:\\.[^\"\\]*)*)\"")

            gbx_keys: set = set()
            gbx_vals: set = set()
            own_keys: List[str] = []
            own_vals: List[str] = []
            for k, v in zip(re.findall(pat, all_keys), re.findall(pat, all_vals)):
                if k not in gbx_keys:
                    own_keys.append(f'"{k}"')
                    own_vals.append(f'"{v}"')
                if "gbx_fixes" in k.lower():  # filter out all duplicate gbx hotfixes
                    gbx_keys.add(k)
                    gbx_vals.add(v)

            merge_fp.write(set_cmd.format(SparkServiceConfiguration, "Keys", ",".join(own_keys)))
            merge_fp.write(set_cmd.format(SparkServiceConfiguration, "Values", ",".join(own_vals)))

        for f in hfiles:
            os.remove(f)

    def show_version_notes(self) -> None:
        pc = bl2tools.get_player_controller()
        version_notes = (
                        "Known bugs:\n" 
                        " - Multiplayer does not work;\n" 
                        '<font color="#A83232">Note</font>:' 
                        " Do not activate the <font color=\"#D9CA27\">'Fewer Cutscenes'</font>" 
                        " .ini edit in BLCMM> Tools> Setup Game Files for Mods! This will disable many 'hotfix'" 
                        " like features from Exodus, including the loading of your items.\n\n" 
                        "Same goes for the <font color=\"#D9CA27\">'-nomovies'</font>" 
                        " flag that you can set to BL2 Launch Options in Steam," 
                        " do not use this."
                        )

        title = f"{self.Name} V.:{self.Version} Notes"
        pc.GFxUIManager.ShowTrainingDialog(version_notes, title, 4)

    @staticmethod
    def check_willow_engine_ini() -> bool:
        return True
        ini_path = os.path.join(
            os.path.expanduser("~"), "Documents", "my games", "Borderlands 2", "WillowGame",
            "Config"
        )
        try:
            with open(os.path.join(ini_path, "WillowEngine.ini"), "r") as f:
                for line in f:
                    if "bforcenomovies=true" in line.lower():
                        return False
            return True
        except Exception as e:
            unrealsdk.Log(e)
            return True


if __name__.startswith("Mods"):
    ExodusInstance = Exodus()
    RegisterMod(ExodusInstance)
