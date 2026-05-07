import re

from unrealsdk import *
import unrealsdk

from . import bl2tools, logging, spawner

import base64
import os
import random
import winreg
import json

BL2_EXODUS_PATH = r"steamapps\common\Borderlands 2\Binaries\Win32\Mods\Exodus"
BL2_APP_ID = "49520"
EPIC_MANIFESTS = r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests"


@logging.log_all_calls(logging.call_logger)
class Redeemable:

    def __init__(self, path):
        self.path = path
        self.manufacturers = ["Jakobs", "Scav", "Dahl", "Maliwan", "Hyperion", "Vladof", "Torgue"]
        self.classes = ["Athena", "Wilhelm", "Nisha", "Claptrap", "Jack", "Aurelia"]

    def Enable(self) -> None:
        def command(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            line = params.Command.split()
            if line[0].lower() == "redeem":
                if len(line) < 3 or len(line) > 3:
                    unrealsdk.Log("This code is invalid!")
                    return False
                self.redeem(line[1:])
                return False
            elif line[0].lower() == "dev_gencode":
                if len(line) < 3 or len(line) > 3:
                    unrealsdk.Log("dev_gencode <int> <object>")
                    return False
                unrealsdk.Log(f"Successfully generated a new code: '{line[1]} {self.cipher(*line[1:]).decode()}'")
                return False

            elif line[0].lower() == "runallegiance":
                unrealsdk.Log(f"{random.choice(self.manufacturers)} {random.choice(self.classes)}")
                return False

            return True

        def loyality(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            if caller.GetProfileSettingInt(172) > 0:
                self.grant_loyality(
                    [
                        "GD_Cork_Weap_SMG.A_Weapons_Unique.SMG_Dahl_3_Exodite"
                    ],
                    caller
                )
            return True

        unrealsdk.RegisterHook("WillowGame.WillowPlayerController.AwardItemRewardEarned", "TPSLoyality",
                               loyality)
        unrealsdk.RegisterHook("Engine.PlayerController.ConsoleCommand", "ConsoleCommandRedeemable", command)

    def cipher(self, key: str, val: str) -> bytes:
        key = int(key)
        cipher_code = ""
        for c in val:
            cipher_code += chr((ord(c) + key) % 255)

        return base64.b64encode(cipher_code.encode("utf-8"))

    def decipher(self, key: str, val: str) -> str:
        key = int(key)
        val = base64.b64decode(val).decode("utf-8")
        deciphered = ""
        for c in val:
            deciphered += chr((ord(c) - key) % 255)

        return deciphered

    def redeem(self, code: str) -> None:
        if bl2tools.get_world_info().GetStreamingPersistentMapName().lower() in ("menumap", "none"):
            unrealsdk.Log(f"You cannot redeem codes in the main menu.")
            return

        if self.was_redeemed(" ".join(code)):
            return

        pc = bl2tools.get_player_controller()
        possible_loot = self.decipher(code[0], code[1])

        obj = unrealsdk.FindObject("Object", possible_loot)
        if obj is None:
            unrealsdk.Log(f"The key is invalid!")
            return
        op_lvl = pc.PlayerReplicationInfo.NumOverpowerLevelsUnlocked
        op_lvl = op_lvl if op_lvl is not None else 0
        player_level = pc.PlayerReplicationInfo.ExpLevel + op_lvl
        inv_manager = pc.GetPawnInventoryManager()

        unrealsdk.Log(f"You redeemed: {possible_loot}")
        if bl2tools.obj_is_in_class(obj, "WeaponBalanceDefinition"):
            def_data = spawner.Spawner.get_item_def_data("WeaponBalanceDefinition", possible_loot,
                                                         (player_level, player_level))
            unrealsdk.Log(def_data)
            inv_manager.AddBackpackWeaponFromDefinitionData(def_data)
        elif bl2tools.obj_is_in_class(obj, "InventoryBalanceDefinition"):
            def_data = spawner.Spawner.get_item_def_data("InventoryBalanceDefinition", possible_loot,
                                                         (player_level, player_level))
            inv_manager.AddBackpackItemFromDefinitionData(def_data)
        pc.PlayUIAkEvent(unrealsdk.FindObject("AkEvent", "Ake_UI.UI_Mission.Ak_Play_UI_Mission_Reward"))

    def was_redeemed(self, code: str) -> bool:
        try:
            with open(os.path.join(self.path, "src", "Redeemables")) as f:
                for l in f:
                    if code == l.rstrip():
                        unrealsdk.Log(f"It seems like you have already redeemed this code.")
                        return True

            with open(os.path.join(self.path, "src", "Redeemables"), "a") as f:
                f.write(f"{code}\n")
            return False
        except FileNotFoundError as e:
            logging.logger.debug(e)
            logging.logger.debug(f"File needs to be created, will try again")
            with open(os.path.join(self.path, "src", "Redeemables"), "w") as f:
                pass
            unrealsdk.Log(f"Could not verify the code, please try again!")
            unrealsdk.Log(f"If this error continues even after the second try,"
                          f" please let us know and we will try to find a fix.")
            return True

    def grant_loyality(self, legacy_rewards: list, pc: unrealsdk.UObject) -> None:

        def grant_reward(reward: str) -> None:
            pc = bl2tools.get_player_controller()

            obj = unrealsdk.FindObject("Object", reward)
            if obj is None:
                unrealsdk.Log(f"Could not find loyality reward: {reward}")
                return
            player_level = 1  # Loyality rewards are only available to level 1 players
            inv_manager = pc.GetPawnInventoryManager()

            if bl2tools.obj_is_in_class(obj, "WeaponBalanceDefinition"):
                def_data = spawner.Spawner.get_item_def_data("WeaponBalanceDefinition", reward,
                                                             (player_level, player_level))
                inv_manager.AddBackpackWeaponFromDefinitionData(def_data)
            elif bl2tools.obj_is_in_class(obj, "InventoryBalanceDefinition"):
                def_data = spawner.Spawner.get_item_def_data("InventoryBalanceDefinition", reward,
                                                             (player_level, player_level))
                inv_manager.AddBackpackItemFromDefinitionData(def_data)

        def search_winreg() -> bool:
            hkey = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")
            steam_path = winreg.QueryValueEx(hkey, "InstallPath")[0]
            hkey.Close()
            outer_path = None
            with open(os.path.join(steam_path, "steamapps", "libraryfolders.vdf")) as f:
                for l in f:
                    m_outer = re.search(r"^\s*\"path\"\s*\"(?P<outer>.*?)\"", l, re.IGNORECASE)
                    # Update the outer path
                    if m_outer:
                        outer_path = m_outer.group("outer")
                    # Check if the outer path contains the BL2 AppID
                    if re.search(f"\"{BL2_APP_ID}\"", l):
                        break
                # No break, so we didn't find the BL2 AppID
                else:
                    logging.logger.info(f"Could not find the BL2 directory in the libraryfolders.vdf file.")
                    return False

            if not os.path.isdir(os.path.join(outer_path, BL2_EXODUS_PATH)):
                return False
            with open(os.path.join(self.path, "src", "LOYALITYPATH"), "w") as f:
                f.write(os.path.join(outer_path, BL2_EXODUS_PATH))
            return True

        def search_epic_manifest() -> bool:
            loyality_path = None
            for item in os.listdir(EPIC_MANIFESTS):
                if item.endswith(".item"):
                    with open(os.path.join(EPIC_MANIFESTS, item)) as f:
                        manifest = json.load(f)
                    if "Borderlands 2" == manifest["DisplayName"]:
                        loyality_path = manifest["InstallLocation"]
                        break
            else:
                logging.logger.info("Could not find BL2's manifest in the Epic Games Launcher's manifests.")
                return False
            epic_exodus = os.path.join(loyality_path, "Binaries", "Win32", "Mods", "Exodus")
            if not os.path.isdir(epic_exodus):
                return False

            with open(os.path.join(self.path, "src", "LOYALITYPATH"), "w") as f:
                f.write(epic_exodus)
            return True

        # Look for the LOYALITYPATH file
        loyality_path = None
        try:
            with open(os.path.join(self.path, "src", "LOYALITYPATH")) as f:
                loyality_path = f.read().rstrip()
        except FileNotFoundError as e:
            pass
        # If the file doesn't exist, try to find BL2Exodus and create the file

        # No LOYALITYPATH file, so we will try to find it from the registry
        if not loyality_path and not search_winreg() and not search_epic_manifest():
            logging.logger.info("Could not find the BL2 directory in the libraryfolders.vdf file.")
            return

        # The user has the Exodus mod for BL2 installed, so we can grant them the loyality rewards
        for reward in legacy_rewards:
            grant_reward(reward)


        text = """\
Thank you for having played Borderlands 2 Exodus!
We hope you will enjoy TPS: Exodus as much as we enjoyed making it.
As a little gift for your support, we have granted you an exclusive item.        
        """
        title = "BL2 Exodus Loyality Reward Earned"
        dialog = pc.GFxUIManager.ShowTrainingDialog(text, title, 0.5)

