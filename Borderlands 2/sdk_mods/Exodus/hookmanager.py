from typing import Callable, List, Tuple

import unrealsdk
from unrealsdk import *

from . import logging

import random

__all__ = ["instance"]


class HookManager:

    def __init__(self):
        self.call_order_end_load: List[Tuple[int, Callable[[str], None]]] = []
        self.call_order_start_load: List[Tuple[int, Callable[[str], None]]] = []
        self.b_add_default_motd: bool = True
        self.motds = [
            ("2MUCH_PRON_WXYZ.SYS", "Remember to stop your stream before watching your lewd Truxican videos.", 7),
            ("Bonerfarts", "Bonerfarts", 7),
            ("69", "420", 7),
            ("LPT", "Remember, if you are deafened by the sounds of gunfire, you can still hear with your teeth.", 7),
            ("Zer0 bad", "They told me to play Zer0 because he's a tanky character "
                         "with high survivability. What a deception.", 7),
            ("Maya bad", "Playing maya has never really phased me.", 7),
            ("Problems?", "I punch her problems.", 7),
            ("94% Sham?", "Don't lie, you used gibbed Save Editor. So did we all ;)", 7),
            ("The Bee", "Perfect for Raid Bosses or when you are too bad for a good build.", 7),
            ("SLPT", "If you die, Jack will be forced to clone you so that he will inevitably die.", 7),
            ("Chapter One:", "Today I punched a Stalker so hard I turned it inside out. End of chapter one.", 7),
            ("MR TORGUE - ", '"THERES NOTHING MORE BADASS THAN TREATING WOMEN WITH RESPECT"', 7),
            ("Upcoming Movie", "Watch the moving story of an ordinary man rising up"
                               " from being a meat bicycle to the conductor of the poop train.", 7),
            ("Norfleet", "Bro, dupe it plzzz!", 7),
            ("BL2 > BL3", "We still have 96.5% more WUB WUB!", 7),
            ("Shotgun Midgets", "When recoil is enough to knock you off your feet, use more gun.", 7),
            ("Roid Rage", "You can laugh at my stature all you want, but never look at my fist.", 7),
            ("I don't always hit myself...", "but when I do, I don't stop until I Light the Fuse.", 7),
            ("Tediore", "Prematurely reloading will cause ammunition loss.", 7),
            ("Bandit", "You don't need to be accurate, you just need to shoot more bullets.", 7),
            ("Pro Gamer Tip:", "Use a spoon to eat chips to keep your hands clean.", 7),
            ("H20", "Stay Hydrated!", 7),
            ("Tip of the Day:", "Use the fish for cover.", 7),
            ("Yo streamer,", "Focus on the game, stop reading chat :)", 7),

        ]

    def Enable(self) -> None:
        self.call_order_end_load.sort()
        self.call_order_start_load.sort()

        def EndLoad(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            curr_map = unrealsdk.GetEngine().GetCurrentWorldInfo().GetStreamingPersistentMapName().lower()
            logging.logger.debug(f"Loaded map: {curr_map}")
            for _, func in self.call_order_end_load:
                try:
                    func(curr_map)
                except Exception as e:
                    logging.logger.error(repr(e))
                    logging.logger.error(f"Something went wrong on ClientDisableLoadingMovie in {func}!")
            return True

        def StartLoading(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            if params.MovieName is None:
                return True
            logging.logger.debug(f"Loading map: {params.MovieName}")
            for _, func in self.call_order_start_load:
                try:
                    func(params.MovieName)
                except Exception as e:
                    logging.logger.error(repr(e))
                    logging.logger.error(f"Something went wrong on ClientShowLoadingMovie in {func}!")
            return True

        def show_motd(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            if self.b_add_default_motd:
                for motd in caller.MessagesOfTheDay:
                    self.motds.append((motd.Header, motd.Body, 4))
                random.shuffle(self.motds)
                self.b_add_default_motd = False
            caller.MessagesOfTheDay = self.motds
            return True

        def close_motd(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            caller.MessagesOfTheDay = []
            return True

        def get_motd(caller: unrealsdk.UObject, function: unrealsdk.UFunction, params: unrealsdk.FStruct) -> bool:
            return True

        unrealsdk.RegisterHook("WillowGame.FrontendGFxMovie.ShowMOTD", "MotD", show_motd)
        unrealsdk.RegisterHook("WillowGame.FrontendGFxMovie.OnClose", "OnClose", close_motd)
        unrealsdk.RegisterHook("WillowGame.FrontendGFxMovie.GetMessageOfTheDay", "get_motd", get_motd)
        unrealsdk.RegisterHook("WillowGame.WillowPlayerController.WillowClientDisableLoadingMovie",
                               "hkManagerEndLoading",
                               EndLoad)
        unrealsdk.RegisterHook("WillowGame.WillowPlayerController.WillowClientShowLoadingMovie",
                               "hkManagerStartLoading",
                               StartLoading)

    def Disable(self) -> None:
        pass

    def register_end_load(self, fnc: Callable[[str], None], priority: int) -> None:
        """

        :param fnc: function to be called at each end of map load, function needs to take 1 str param, current map name
        :param priority: lower means called earlier
        :return:
        """
        self.call_order_end_load.append((priority, fnc))

    def register_start_load(self, fnc: Callable[[str], None], priority: int) -> None:
        """

        :param fnc: function to be called at each start of map load, function needs to take 1 str param, current map
        name
        :param priority: lower means called earlier
        :return:
        """
        self.call_order_start_load.append((priority, fnc))


instance = HookManager()
