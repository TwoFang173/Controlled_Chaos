import os
import traceback
from typing import List

import unrealsdk
from unrealsdk import *

from . import bl2tools
from . import hookmanager
from . import logging
from . import set_iterpreter


@logging.log_all_calls(logging.call_logger)
class Pools:

    def __init__(self, path: str):
        self.PATH: str = path
        self.lines: List[str] = []
        self.load_files()

    def Enable(self) -> None:
        hookmanager.instance.register_end_load(self.on_end_load, 2)

    def Disable(self) -> None:
        pass

    def on_end_load(self, curr_map: str) -> None:
        if logging.logger.level in logging.logger.levels[:2]:
            self.load_files()
        self.check_mission_data(curr_map)

    def load_files(self) -> None:
        self.lines.clear()
        for root, dirs, filenames in os.walk(self.PATH):
            for file in filenames:
                if file.lower().endswith(".mission"):
                    with open(os.path.join(root, file), "r", encoding="cp1252") as f:
                        self.lines.extend([x.rstrip() for x in f if x.rstrip()])

    def check_mission_data(self, loaded_map: str) -> None:
        b_skip_to_next: bool = False
        for line in self.lines:  # type: str
            if line[0] == "/":
                b_skip_to_next = False

            if not line.split() or line[0] == "-" or b_skip_to_next:
                continue
            elif line[0] == "/":
                if line[1:].strip().lower() == loaded_map.lower() or line[1:].strip().lower() == "none":
                    continue
                else:
                    b_skip_to_next = True
            elif line[0] == "#":
                required_mission = line[1:].strip()
            elif line[0] == "+":
                itempool = line[1:].strip()
            elif line.split()[0].lower() == "set":
                if set_iterpreter.is_mission_done(required_mission):
                    set_iterpreter.set_cmd(line)
            else:
                item = line.split()[0]
                chance = float(line.split()[1])
                if set_iterpreter.is_mission_done(required_mission):
                    try:
                        for entry in unrealsdk.FindObject("Object", itempool).BalancedItems:
                            if bl2tools.get_obj_path_name(entry.InvBalanceDefinition) == item:
                                if entry.Probability.InitializationDefinition is None:
                                    entry.Probability.BaseValueConstant = chance
                                else:
                                    entry.Probability.BaseValueScaleConstant = chance
                    except Exception:
                        logging.logger.error(f"{item} either doesen't exist or is not loaded!")
                        logging.logger.debug(traceback.format_exc())
