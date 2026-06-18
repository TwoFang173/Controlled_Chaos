import unrealsdk
from mods_base import get_pc

def customize_warden() -> None:
    try:
        damfinerescue_mission_object = unrealsdk.find_object("MissionDefinition", "GD_Episode06.M_Ep6_RescueRoland")
        warden_body_class = unrealsdk.find_object("BodyClassDefinition", "GD_ConstructorRoland.Character.BodyClass_ConstructorRoland")
    except ValueError:
        return
    
    mission_status = get_pc().GetPlayersMissionStatus(damfinerescue_mission_object)

    if mission_status == 4:
        warden_body_class.BodyComposition.Attachments[37].Data.Object = None
        warden_body_class.BodyComposition.Attachments[36].Data.ComponentData.Component = None
        warden_body_class.BodyComposition.Attachments[35].Data.ComponentData.Component = None
        warden_body_class.BodyComposition.Attachments[34].Data.ComponentData.Component = None
        warden_body_class.BodyComposition.Attachments[33].Data.ComponentData.Component = None
        warden_body_class.BodyComposition.Attachments[32].Data.ComponentData.Component = None