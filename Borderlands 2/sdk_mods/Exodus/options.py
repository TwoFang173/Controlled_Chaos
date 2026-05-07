from typing import Any

import unrealsdk

from ..ModMenu import OptionManager

from . import bl2tools


class Visuals:
    presets = OptionManager.Options.Spinner(
        Caption="Presets",
        Description="Choose a preset for the visual settings",
        StartingValue="Default",
        Choices=["Default", "BL3", "Cartoon", "Custom"],
    )

    outlines_enabled = OptionManager.Options.Boolean(
        Caption="Disable Black Outlines",
        Description="Changes how the game looks by disabling the black outlines.",
        StartingValue=False
    )

    outlines_thickness = OptionManager.Options.Slider(
        Caption="Outlines Thickness",
        Description="Changes the thickness of the black outlines. Values are in percent.",
        StartingValue=200,
        MinValue=0,
        MaxValue=1000,
        Increment=1
    )
    h_axis_coeff = OptionManager.Options.Slider(
        Caption="Horizontal Axis Coefficient",
        Description="Changes the horizontal coefficient of the black outlines. Values are in percent.",
        StartingValue=200,
        MinValue=0,
        MaxValue=1000,
        Increment=1
    )
    v_axis_coeff = OptionManager.Options.Slider(
        Caption="Vertical Axis Coefficient",
        Description="Changes the vertical coefficient of the black outlines. Values are in percent.",
        StartingValue=120,
        MinValue=0,
        MaxValue=1000,
        Increment=1
    )

    h_diag_coeff = OptionManager.Options.Slider(
        Caption="Horizontal Diagonal Coefficient",
        Description="Changes the horizontal diagonal coefficient of the black outlines. Values are in percent.",
        StartingValue=500,
        MinValue=0,
        MaxValue=1000,
        Increment=1
    )

    v_diag_coeff = OptionManager.Options.Slider(
        Caption="Vertical Diagonal Coefficient",
        Description="Changes the vertical diagonal coefficient of the black outlines. Values are in percent.",
        StartingValue=120,
        MinValue=0,
        MaxValue=1000,
        Increment=1
    )

    reset_visuals = OptionManager.Options.Boolean(
        Caption="Reset Visuals",
        Description="Resets the visual settings to their default values.",
        StartingValue=False
    )

    @staticmethod
    def preset_callback(new_value: Any) -> None:
        val, reset = {
            "Default": (Visuals.outlines_thickness.StartingValue, True),
            "BL3": (30, True),
            "Cartoon": (400, True),
        }.get(new_value, (Visuals.outlines_thickness.CurrentValue, False))

        if reset:
            Visuals.reset_visuals.CurrentValue = True
            Visuals.reset_visuals_callback(True)
        Visuals.outlines_thickness.CurrentValue = val
        Visuals.outlines_thickness_callback(val)

    @staticmethod
    def outlines_enabled_callback(new_value: Any) -> None:
        bl2tools.console_command(f"set Engine.EdgeDetectionPostProcessEffect bShowInGame  {not new_value}")

    @staticmethod
    def outlines_thickness_callback(new_value: Any) -> None:
        bl2tools.console_command(f"set Engine.EdgeDetectionPostProcessEffect TexelOffset {new_value / 100}")

    @staticmethod
    def h_axis_coeff_callback(new_value: Any) -> None:
        bl2tools.console_command(f"set Engine.EdgeDetectionPostProcessEffect HFilterAxisCoeff  {new_value / 100}")

    @staticmethod
    def v_axis_coeff_callback(new_value: Any) -> None:
        bl2tools.console_command(f"set Engine.EdgeDetectionPostProcessEffect VFilterAxisCoeff {new_value / 100}")

    @staticmethod
    def h_diag_coeff_callback(new_value: Any) -> None:
        bl2tools.console_command(f"set Engine.EdgeDetectionPostProcessEffect HFilterDiagCoeff {new_value / 100}")

    @staticmethod
    def v_diag_coeff_callback(new_value: Any) -> None:
        bl2tools.console_command(f"set Engine.EdgeDetectionPostProcessEffect VFilterDiagCoeff {new_value / 100}")

    @staticmethod
    def reset_visuals_callback(new_value: Any) -> None:
        if not new_value:
            return
        Visuals.outlines_enabled_callback(Visuals.outlines_enabled.StartingValue)
        Visuals.outlines_thickness_callback(Visuals.outlines_thickness.StartingValue)
        Visuals.h_axis_coeff_callback(Visuals.h_axis_coeff.StartingValue)
        Visuals.v_axis_coeff_callback(Visuals.v_axis_coeff.StartingValue)
        Visuals.h_diag_coeff_callback(Visuals.h_diag_coeff.StartingValue)
        Visuals.v_diag_coeff_callback(Visuals.v_diag_coeff.StartingValue)

        Visuals.outlines_enabled.CurrentValue = Visuals.outlines_enabled.StartingValue
        Visuals.outlines_thickness.CurrentValue = Visuals.outlines_thickness.StartingValue
        Visuals.h_axis_coeff.CurrentValue = Visuals.h_axis_coeff.StartingValue
        Visuals.v_axis_coeff.CurrentValue = Visuals.v_axis_coeff.StartingValue
        Visuals.h_diag_coeff.CurrentValue = Visuals.h_diag_coeff.StartingValue
        Visuals.v_diag_coeff.CurrentValue = Visuals.v_diag_coeff.StartingValue

        # Turn it off again, so it can't be saved and wrongly loaded
        Visuals.reset_visuals.CurrentValue = Visuals.reset_visuals.StartingValue

    children = [
        presets,
        outlines_enabled,
        outlines_thickness,
        h_axis_coeff,
        v_axis_coeff,
        h_diag_coeff,
        v_diag_coeff,
        reset_visuals,
    ]

    options = OptionManager.Options.Nested(
        Caption="Visuals",
        Description="Change various visual settings.",
        Children=children
    )


class ScreenParticles:
    sepia_filter: str = "FX_CO_Lawbringer.Particles.PS_ActionSkill_Screen_Lawbringer:" \
                        "ParticleSpriteEmitter_63.ParticleLODLevel_178"
    lawbringer_skill_particles = OptionManager.Options.Boolean(
        Caption="Lawbringer Actionskill Sepia Filter",
        Description="Enable/Disable the Lawbringer Actionskill Sepia Filter.",
        StartingValue=False
    )

    @staticmethod
    def lawbringer_skill_particles_callback(new_value: Any) -> None:
        if new_value:
            bl2tools.console_command(f"set {ScreenParticles.sepia_filter} bEnabled False")

            def sepia_disable_hk(caller, function, params) -> bool:
                bl2tools.console_command(f"set {ScreenParticles.sepia_filter} bEnabled False")
                return True

            unrealsdk.RegisterHook(
                "WillowGame.WillowHUD.CreateWeaponScopeMovie",
                "ScreenParticles.lawbringer_skill_particles_callback",
                sepia_disable_hk
            )
        else:
            bl2tools.console_command(f"set {ScreenParticles.sepia_filter} bEnabled True")
            unrealsdk.RemoveHook(
                "WillowGame.WillowHUD.CreateWeaponScopeMovie",
                "ScreenParticles.lawbringer_skill_particles_callback"
            )

    children = [
        lawbringer_skill_particles
    ]

    options = OptionManager.Options.Nested(
        Caption="ScreenParticles",
        Description="Change various Screen Particle settings.",
        Children=children
    )


def _attach_callbacks() -> None:
    Visuals.presets.Callback = Visuals.preset_callback
    Visuals.outlines_enabled.Callback = Visuals.outlines_enabled_callback
    Visuals.outlines_thickness.Callback = Visuals.outlines_thickness_callback
    Visuals.h_axis_coeff.Callback = Visuals.h_axis_coeff_callback
    Visuals.v_axis_coeff.Callback = Visuals.v_axis_coeff_callback
    Visuals.h_diag_coeff.Callback = Visuals.h_diag_coeff_callback
    Visuals.v_diag_coeff.Callback = Visuals.v_diag_coeff_callback
    Visuals.reset_visuals.Callback = Visuals.reset_visuals_callback

    ScreenParticles.lawbringer_skill_particles.Callback = ScreenParticles.lawbringer_skill_particles_callback


ALL_OPTIONS = [
    Visuals.options,
    # ScreenParticles.options,  # TPS Only
]

_attach_callbacks()
