import unrealsdk
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from mods_base import get_pc, hook, build_mod

import os
import sys
from typing import Any
from pathlib import Path

from . import custom_warden, dynamic

MODFILE_NAME = "Arcania.blcm"
MODFILE_PATH = os.path.relpath(Path(__file__).parent / MODFILE_NAME, Path(sys.executable).parent.parent)

with open(Path(__file__).parent / 'dynamic_spawns') as dynamic_spawns_file:
    dynamic_spawns_array = dynamic.file_to_array(dynamic_spawns_file)

with open(Path(__file__).parent / 'dynamic_drops') as dynamic_drops_file:
    dynamic_drops_array = dynamic.file_to_array(dynamic_drops_file)

with open(Path(__file__).parent / 'dynamic_parent_encounters') as dynamic_parent_encounters_file:
    dynamic_parent_encounters_array = dynamic.file_to_array(dynamic_parent_encounters_file)

past_title: bool = False
needs_to_exec: bool = False
has_been_ran: bool = False

def on_enable() -> None:
    global needs_to_exec
    if past_title:
        exec_mod()
    else:
        needs_to_exec = True

def exec_mod() -> False:
    global has_been_ran, needs_to_exec
    needs_to_exec = False
    if has_been_ran:
        get_pc().ConsoleCommand("clone_dbg_suppress_exists Enable")
    get_pc().ConsoleCommand(f"exec {MODFILE_PATH}")
    has_been_ran = True

@hook("WillowGame.FrontendGFxMovie:Start", Type.PRE, immediately_enable=True)
def autoexec_modfile(
    _1: UObject, _2: WrappedStruct, _3: Any, _4: BoundFunction
) -> None:
    global past_title
    if has_been_ran:
        return
    past_title = True
    if needs_to_exec:
        exec_mod()

@hook("Engine.GameInfo:PostCommitMapChange")
def dynamic_loot_and_spawns(
    _1: UObject, _2: WrappedStruct, _3: Any, _4: BoundFunction
) -> None:

    dynamic.exec_array(dynamic_drops_array, dynamic.enable_drop_if_mission_complete)
    dynamic.exec_array(dynamic_spawns_array, dynamic.enable_den_if_mission_complete)
    dynamic.exec_array(dynamic_parent_encounters_array, dynamic.remove_parent_encounters_if_mission_complete)
    
    custom_warden.customize_warden()

build_mod()