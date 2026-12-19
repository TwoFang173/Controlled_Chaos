import unrealsdk
from unrealsdk import *

from . import bl2tools
from . import logging
from . import hookmanager


@logging.log_all_calls(logging.call_logger)
class Backpack:
    def __init__(self):
        self.back_base: int = 30
        self.bank_base: int = 75
        self.back_multiplier: int = 30
        self.bank_multiplier: int = 75

    def Enable(self) -> None:
        hookmanager.instance.register_end_load(self.on_end_load, 3)

        # Apply new backpack size after buying an upgrade
        def upgrade(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            self.calc_new_size()
            return True

        def unreadied_inv(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            caller.Outer.WPCOwner.Pawn.InvManager.UpdateBackpackInventoryCount()
            return True

        def update_space(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            caller.UpdateBackpackInventoryCount()
            return True

        unrealsdk.RegisterHook("WillowGame.WillowPlayerController.SetPendingTransactionStatus", "upgrade", upgrade)
        unrealsdk.RegisterHook("WillowGame.TwoPanelInterfaceGFxObject.SetStorageInfoCardData", "unreadied",
                               unreadied_inv)
        unrealsdk.RegisterHook("WillowGame.WillowInventoryManager.HasRoomInInventoryFor", "ExodusBackpackHasSpace",
                               update_space)

    def on_end_load(self, curr_map: str) -> None:
        # after each load we need to recalculate the size or else it resets sometimes
        try:
            self.calc_new_size()
        except Exception as e:
            logging.logger.debug(e)
            logging.logger.debug(f"This should only be displayed when the player creates a new character!")
            logging.logger.debug(f"backpack - on_end_load()")

    def calc_new_size(self) -> None:
        pc = bl2tools.get_player_controller()
        inv_manager = pc.Pawn.InvManager

        back = pc.GetBlackMarketUpgrade(7)  # backpack

        inv_manager.InventorySlotMax_Misc = self.back_base + back * self.back_multiplier

        if inv_manager.TheBank:
            bank = pc.GetBlackMarketUpgrade(8)  # bank
            inv_manager.TheBank.ChestSlots = self.bank_base + bank * self.bank_multiplier
