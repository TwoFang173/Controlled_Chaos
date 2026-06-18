import unrealsdk
from mods_base import get_pc

MS_Complete = 4

def enable_drop_if_mission_complete (mission: str, attribute: str) -> None:
    
     try:
          mission_object = unrealsdk.find_object("MissionDefinition", mission)
          attribute_object = unrealsdk.find_object("ConstantAttributeValueResolver", attribute)
     except ValueError:
          return
     
     player_controller = get_pc()
     mission_status = player_controller.GetPlayersMissionStatus(mission_object)

     if mission_status == MS_Complete:
          attribute_object.ConstantValue = 1
     else:
          attribute_object.ConstantValue = 0

def enable_den_if_mission_complete (mission: str, population_den: str) -> None:
     
     try:
          mission_object = unrealsdk.find_object("MissionDefinition", mission)
          den_object = unrealsdk.find_object("PopulationOpportunityDen", population_den)
     except ValueError:
          return
     
     player_controller = get_pc()
     mission_status = player_controller.GetPlayersMissionStatus(mission_object)

     if mission_status == MS_Complete:
          den_object.IsEnabled = True

def remove_parent_encounters_if_mission_complete (mission: str, population_den: str) -> None:

     try:
          mission_object = unrealsdk.find_object("MissionDefinition", mission)    
          den_object = unrealsdk.find_object("PopulationOpportunityDen", population_den)
     except ValueError:
          return

     player_controller = get_pc()
     mission_status = player_controller.GetPlayersMissionStatus(mission_object)

     if mission_status == MS_Complete:
          den_object.ParentEncounter = None

def file_to_array (file):
     pair_array = []

     if file == None:
          print(f"Error: {file} does not exist")
          return
     while line := file.readline():
          pair_array.append((line.split()[0], line.split()[1]))
     return pair_array

def exec_array(pair_array, function):
     for tpl in pair_array:
          function(tpl[0], tpl[1])
