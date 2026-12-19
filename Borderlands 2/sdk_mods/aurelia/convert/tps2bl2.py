"""Convert a TPS package into one BL2 can load (converter core, RESEARCH.md §8 M1).

Every pass is layout-neutral: exports BL2 can't or shouldn't create are disabled by pointing their
class at a TPS-only class import (BL2 skips exports whose class it lacks; its NotFor* flags do NOT
filter anything), fields are patched in place, versions are restamped, and the package is written
uncompressed in its original layout, so no offset inside export data moves.

From a shell: python tools/cli.py tps2bl2 <tps package> <output .upk> [--profile ...] (no release has a command line).
"""

from __future__ import annotations

import struct
from collections import Counter
from pathlib import Path
from typing import Any

import staticmesh
from upk import Package

# Class imports of Aurelia's TPS package that BL2 lacks (measured in-game with find_class, 2026-09-30).
TPS_ONLY_CLASSES = frozenset({
    "WillowGame.Behavior_SetScreenParticleParameters",
    "WillowGame.OzWillowAnimNode_OptimizeCondition",
    "Engine.OzBehavior_ChangeOwnerVisibility",
    "WillowGame.OzBehavior_ArrayAt",
    "Engine.OzParticleModuleLocationLine",
    "WillowGame.BaronessActionSkill",
    "WillowGame.Behavior_EnableHandIK",
    "WillowGame.Behavior_Knockback",
    "WillowGame.OzBehavior_AddAmmoToClip",
    "WillowGame.OzBehavior_TriggerShield",
    "WillowGame.OzInstanceDataExpressionEvaluator",
    "WillowGame.OzWillowTether",
    "WillowGame.OzWillowTetherBeamDefinition",
    "WillowGame.PlayerBehavior_BlockDueling",
    "WillowGame.OzCustomizationUsage_Baroness",
    "WillowGame.OzWillowDmgSource_Laser",
    "WillowGame.OzWillowDmgSource_Slam",
})
# Classes whose TPS exports are hard load failures in BL2 (Athena's notes, RESEARCH.md §4.1).
UNLOADABLE_CLASSES = frozenset({"Engine.ShaderCache", "Engine.StaticMesh"})

# TPS-only classes replaced by a BL2 class already imported by the package (in place: the export's
# class index changes; TPS-only tags are skipped by BL2's loader).
# - OzWillowAnimNode_OptimizeCondition (extends AnimNodeBlend) picks child "TRUE" or "FALSE" by its
#   Condition (TPS's AnimNodeOptimizeConditionType: 0 IsUsingVehicle, 1 UseDefaultGravity,
#   2 CanDoWeaponActionInSpecialMove, 3 IsFiringMainWeaponAndSprinting, 4 IsSlamming). Left out, her
#   animation tree has holes and spawning her crashed (2026-09-30). AnimNodeBlendPerBone with no
#   branch bones passes child 0 straight through; child 0 is "FALSE", except where
#   prefer_default_gravity() puts the normal-gravity child first.
CLASS_SUBSTITUTES = {
    "WillowGame.OzWillowAnimNode_OptimizeCondition": "Engine.AnimNodeBlendPerBone",
}
OPTIMIZE_CONDITION = "WillowGame.OzWillowAnimNode_OptimizeCondition"
# On the moon "UseDefaultGravity" is false and TPS plays child "FALSE": the low-gravity sprints, about twice as long per
# stride (her 1P Sprint_LowGravity 1.23 s against BL2's Sprint 0.63 s; 3P ActionSkill_Sprint_F_LowGravity 1.1 s against
# 0.6 s). BL2 has no low gravity, so those nodes must pass their "TRUE" child.
DEFAULT_GRAVITY_CONDITION = "ANOCT_UseDefaultGravity"


# "skills" profile (M4/M5): TPS-only behaviours become a BL2 behaviour that does nothing and passes straight on,
# so their graphs stay whole; Python does their job (RESEARCH.md §6.14): AddAmmoToClip (Silver Lining),
# TriggerShield (Servant), SetScreenParticleParameters (Custom Loads), ArrayAt (Magic Bullet's ally loop; Cold as
# Ice's teammate voice reactions), BlockDueling (melee signing), Knockback/ChangeOwnerVisibility (not hers).
BEHAVIOR_SUBSTITUTES = dict.fromkeys((
    "WillowGame.OzBehavior_ArrayAt", "WillowGame.OzBehavior_AddAmmoToClip", "WillowGame.OzBehavior_TriggerShield",
    "WillowGame.Behavior_SetScreenParticleParameters", "WillowGame.PlayerBehavior_BlockDueling",
    "WillowGame.Behavior_Knockback", "Engine.OzBehavior_ChangeOwnerVisibility"), "WillowGame.Behavior_DebugMessage")
# TPS-only classes whose exports keep all their data as a BL2 class, by renaming the class import (layout-neutral;
# the new name must already be in the package's name table). BaronessActionSkill only adds natives to
# ActionSkill; its one piece of logic, the redirect target, is src/aurelia/actionskill.py.
CLASS_IMPORT_RENAMES = {"WillowGame.BaronessActionSkill": "ActionSkill"}


def rename_class_imports(pkg: Package, renames: dict[str, str]) -> Counter[str]:
    done: Counter[str] = Counter()
    for tps_cls, bl2_name in renames.items():
        imp = pkg.find_import(tps_cls)
        if imp is not None:
            pkg.rename_import(imp, bl2_name)
            done[f"class import renamed: {tps_cls} -> {tps_cls.split('.')[0]}.{bl2_name}"] += 1
    return done


def prefer_default_gravity(pkg: Package) -> Counter[str]:
    """Put the normal-gravity child first in TPS's gravity condition nodes (before substitute_classes).

    Layout-neutral: the two entries of the node's Children array swap places, their Weight values follow
    (child 0 at 1, child 1 at 0), and Child2Weight/Child2WeightTarget, if the node has them, become 0.
    """
    done: Counter[str] = Counter()
    for e in pkg.exports:
        if pkg.class_of(e) != OPTIMIZE_CONDITION:
            continue
        tags, _end = pkg.tagged_properties(e)
        by_name = {tag.name: tag for tag in tags}
        condition = by_name.get("Condition")
        children = by_name.get("Children")
        if condition is None or condition.size != 8 or children is None:
            continue
        if pkg._fname_at(condition.value_pos) != DEFAULT_GRAVITY_CONDITION:
            continue
        array_end = children.value_pos + children.size
        if struct.unpack_from("<i", pkg.buf, children.value_pos)[0] != 2:
            raise ValueError(f"{pkg.path_of(e.index)}: expected 2 children")
        first = children.value_pos + 4
        _tags, second = pkg.tags_at(first, array_end)
        _tags, last = pkg.tags_at(second, array_end)
        if last != array_end:
            raise ValueError(f"{pkg.path_of(e.index)}: Children array has trailing data")
        pkg.buf[first:last] = pkg.buf[second:last] + pkg.buf[first:second]

        position = first
        for weight in (1.0, 0.0):
            element, position = pkg.tags_at(position, array_end)
            for tag in element:
                if tag.name == "Weight" and tag.type == "FloatProperty":
                    struct.pack_into("<f", pkg.buf, tag.value_pos, weight)
        for name in ("Child2Weight", "Child2WeightTarget"):
            tag = by_name.get(name)
            if tag is not None and tag.type == "FloatProperty":
                struct.pack_into("<f", pkg.buf, tag.value_pos, 0.0)
        done["gravity condition: normal-gravity child first"] += 1
    return done


def substitute_classes(pkg: Package, substitutes: dict[str, str] = CLASS_SUBSTITUTES) -> Counter[str]:
    done: Counter[str] = Counter()
    for tps_cls, bl2_cls in substitutes.items():
        target = pkg.find_import(bl2_cls)
        if target is None:
            continue
        for e in pkg.exports:
            if pkg.class_of(e) == tps_cls:
                pkg.set_class_index(e, target.index)
                done[f"substituted: {tps_cls} -> {bl2_cls}"] += 1
    return done

# "body" profile: only what her mesh, hands and animations need (M2's first step).
BODY_CLASSES = frozenset({
    "Core.Package",
    "Engine.SkeletalMesh", "Engine.SkeletalMeshSocket",
    "Engine.PhysicsAsset", "Engine.PhysicsAssetInstance", "Engine.RB_BodySetup", "Engine.RB_BodyInstance",
    "Engine.RB_ConstraintSetup", "Engine.RB_ConstraintInstance",
    "Engine.AnimSet", "Engine.AnimSequence", "Engine.AnimTree",
    "Engine.MorphTargetSet", "Engine.MorphTarget",
    "Engine.Material", "Engine.MaterialInstanceConstant", "Engine.Texture2D",
})
BODY_CLASS_PREFIXES = ("Engine.AnimNode", "Engine.AnimNotify", "Engine.SkelControl", "WillowGame.WillowAnimNode",
                       "WillowGame.AnimNotify", "GearboxFramework.GearboxAnimNode", "WillowGame.WillowSkelControl")

# BL2's stamps (GD_Siren_Streaming_SF.upk), used when no reference package is given.
BL2_ENGINE_VERSION = 1712559
BL2_COOKER_VERSION = 134


# Materials in the "body" profile: her own instances, and the BL2 master they use (only Master_Player's
# native layout is verified identical in both games).
BODY_MATERIAL_PATHS = ("Char_Baroness.", "Common_Materials.Player.Master_Player")
# The "custom" profile also keeps every head's and skin's own instances. All 211 parent to Master_Player (twelve
# manufacturer B/C skins through their A skin's body instance, which their package carries) and name her textures, BL2's
# stub texture and gun patterns. Cut, they loaded as None: in the class select a skin drew her flat white and blue, and
# a head crashed the game (the user's live test, 2026-10-02; only the defaults' `Char_Baroness` instances were kept).
CUSTOM_MATERIAL_PATHS = ("CD_Heads_Baroness_Crocus.", "CD_Skins_Baroness_crocus.",
                         # her Claptastic Voyage heads and skins (builder: from the Claptastic Voyage's own folder)
                         "CD_Heads_Baroness_Marigold.", "CD_Skins_Baroness_Marigold.")

# "pawn" profile: everything her pawn archetype reaches (components, body class, stances, weapon
# holds, special moves, animation trees, and her copies of BL2-shared objects, which resolve to BL2's
# when those are resident), cut where systems start that aren't converted yet: behaviours, dialog,
# skills, particle systems, audio. References across a cut load as None. (A class whitelist cut her
# BL2-shared references and the body composition's components, and spawning her crashed.)
PAWN_ROOTS = ("Crocus_Baroness_Streaming.Pawn_Baroness",)
PAWN_CUT_CLASSES = frozenset({
    "Engine.ParticleSystem", "Engine.AkEvent", "Engine.AkBank", "Engine.AkSwitch",
    "GearboxFramework.BehaviorProviderDefinition", "Engine.BehaviorCollectionDefinition",
    "WillowGame.PlayerEventProviderDefinition", "WillowGame.SkillDefinition", "WillowGame.SkillTreeDefinition",
    "WillowGame.SkillTreeBranchDefinition",
})
PAWN_CUT_PREFIXES = ("GearboxFramework.Behavior_", "WillowGame.Behavior_", "WillowGame.PlayerBehavior_", "Engine.Behavior_",
                     "GearboxFramework.GearboxDialog", "WillowGame.WillowDialog", "WillowGame.ActionSkill",
                     "Engine.ParticleModule", "Engine.ParticleLODLevel", "Engine.ParticleSpriteEmitter",
                     "Engine.ParticleEmitter", "Engine.ParticleMeshEmitter")


def pawn_cut(pkg: Package, export, cls: str) -> bool:
    if cls in ("Engine.Material", "Engine.MaterialInstanceConstant"):
        return not pkg.path_of(export.index).startswith(BODY_MATERIAL_PATHS)
    return (cls in PAWN_CUT_CLASSES or cls.startswith(PAWN_CUT_PREFIXES) or cls in TPS_ONLY_CLASSES
            or cls in UNLOADABLE_CLASSES)


# "skills" roots and cuts: the skill tree, its branches, layouts and skill definitions (names,
# descriptions, tiers, icons, attribute effects) come along; the skills' behaviour graphs, the
# action skill's actor and projectiles, effects and audio stay out until converted on purpose.
SKILL_ROOTS = ("Crocus_Baroness_Streaming.SkillTree.SkillTree_Baroness",)
SKILL_CUT_CLASSES = PAWN_CUT_CLASSES - {"WillowGame.SkillDefinition", "WillowGame.SkillTreeDefinition",
                                        "WillowGame.SkillTreeBranchDefinition"}


def skill_cut(pkg: Package, export, cls: str) -> bool:
    if cls in ("Engine.Material", "Engine.MaterialInstanceConstant"):
        return not pkg.path_of(export.index).startswith(BODY_MATERIAL_PATHS)
    return (cls in SKILL_CUT_CLASSES or cls.startswith(PAWN_CUT_PREFIXES) or cls in TPS_ONLY_CLASSES
            or cls in UNLOADABLE_CLASSES or cls.startswith(("WillowGame.WillowProjectile", "WillowGame.ProjectileDefinition")))


def closure(pkg: Package, roots: tuple[str, ...], cut) -> set[int]:
    """Exports reachable from the roots without crossing a cut."""
    start = [e.index for e in pkg.exports if pkg.path_of(e.index) in roots]
    seen, queue = set(start), list(start)
    while queue:
        for ref in pkg.references(pkg.exports[queue.pop() - 1]):
            if ref > 0 and ref not in seen:
                e = pkg.exports[ref - 1]
                if not cut(pkg, e, pkg.class_of(e)):
                    seen.add(ref)
                    queue.append(ref)
    return seen


def pawn_closure(pkg: Package) -> set[int]:
    return closure(pkg, PAWN_ROOTS, pawn_cut)


def character_closure(pkg: Package) -> set[int]:
    """The "character" profile: her pawn and her skill tree, for the one streaming package the
    engine loads by name for both (PawnArchetypePath and SkillTreePath point into it)."""
    return pawn_closure(pkg) | closure(pkg, SKILL_ROOTS, skill_cut)


# "skills" profile (M4/M5, RESEARCH.md §6.14-6.15): "character" plus what her skills run: behaviour graphs,
# projectiles, special moves, her attributes and the action skill, and her sound events (M6, §6.17): the
# AkEvents her animations, skills, projectiles and body reach. An AkEvent is only a Wwise id (no bank; the
# engine binds her banks when it loads the package as pawn data, src/aurelia/audio.py), identical in both
# games' classes, and silent when her audio isn't installed; and her battle-voice dialog graph (below). Still cut:
# effects (converted separately, M3/M9), her PlayerEvents, TPS StaticMeshes (unloadable in BL2) and TPS-only classes
# left over.
ACTION_SKILL_ROOTS = ("Crocus_Baroness_ActionSkill.ActionSkill.ActionSkill_ColdAsIce",)
SOUND_CLASSES = frozenset({"Engine.AkEvent"})
# Her battle voice (M6, RESEARCH.md §6.25): her dialog graph comes along, in classes both games share with no native data:
# the pawn's dialog component, her body class's group and name tag, the group's acts, and her own event tags. Cut, her
# pawn had no dialog component and she never spoke (the user, 2026-10-02: silent on melee and Cold as Ice). Her
# PlayerEvents stay cut: BL2 raises those player events itself (GD_Globals.Dialog.DialogGlobals), and TPS's event numbers
# differ from BL2's from 23 on. The event tags she imports that BL2 keeps only in other classes' packages, or doesn't have,
# are built at runtime before her package loads (src/aurelia/dialog.py).
DIALOG_PREFIXES = ("GearboxFramework.GearboxDialog", "WillowGame.WillowDialog")
SKILLS_CUT_CLASSES = frozenset({"Engine.ParticleSystem", "Engine.AkBank", "Engine.AkSwitch",
                                "WillowGame.PlayerEventProviderDefinition"})
SKILLS_CUT_PREFIXES = ("Engine.ParticleModule", "Engine.ParticleLODLevel", "Engine.ParticleSpriteEmitter",
                       "Engine.ParticleEmitter", "Engine.ParticleMeshEmitter")


# Her effect meshes (Cold as Ice's shard, the Diadem, and the like) are converted to BL2's StaticMesh layout
# (tools/staticmesh.py) rather than cut; a mesh whose layout isn't the decoded one stays cut. Their TPS materials can't
# load in BL2 (compiled for TPS's engine, graphs stripped), so the sections come up without one and the mod gives
# the mesh components BL2 materials at runtime.
FX_MESH_PREFIXES = ("Crocus_Baroness_FX.Mesh.",)


def _native(pkg: Package, export) -> bytes:
    _tags, props_end = pkg.tagged_properties(export)
    return bytes(pkg.buf[props_end:export.serial_offset + export.serial_size])


def convertible_mesh(pkg: Package, export, cls: str) -> bool:
    return (cls == "Engine.StaticMesh" and pkg.path_of(export.index).startswith(FX_MESH_PREFIXES)
            and staticmesh.read_tps(_native(pkg, export)) is not None)


# Her particle systems (RESEARCH.md §7, "Her particles"): systems, emitters, LOD levels, modules and distributions are
# tagged properties only (0 native bytes in every particle export of her package) in Engine classes BL2 has, so they
# load as they are. Their materials stay cut (TPS's can't draw in BL2): src/aurelia/particles.py gives every emitter a
# runtime material. PS_CustomLoads_Screen stays cut: src/aurelia/customloads.py draws that wheel itself.
FX_PARTICLE_PREFIX = "Crocus_Baroness_FX.Particles."
FX_PARTICLE_SKIP = ("Crocus_Baroness_FX.Particles.PS_CustomLoads_Screen",)
PARTICLE_CLASS_PREFIXES = ("Engine.ParticleSystem", "Engine.ParticleModule", "Engine.ParticleLODLevel",
                           "Engine.ParticleSpriteEmitter", "Engine.ParticleEmitter", "Engine.ParticleMeshEmitter",
                           "Engine.Distribution")


def her_particles(pkg: Package, export, cls: str) -> bool:
    path = pkg.path_of(export.index)
    return (cls.startswith(PARTICLE_CLASS_PREFIXES) and cls != "Engine.ParticleSystemComponent"
            and path.startswith(FX_PARTICLE_PREFIX) and not path.startswith(FX_PARTICLE_SKIP))


def particle_roots(pkg: Package) -> tuple[str, ...]:
    return tuple(pkg.path_of(e.index) for e in pkg.exports
                 if pkg.class_of(e) == "Engine.ParticleSystem" and her_particles(pkg, e, "Engine.ParticleSystem"))


def skills_cut(pkg: Package, export, cls: str) -> bool:
    if cls in ("Engine.Material", "Engine.MaterialInstanceConstant"):
        return not pkg.path_of(export.index).startswith(BODY_MATERIAL_PATHS)
    if convertible_mesh(pkg, export, cls) or her_particles(pkg, export, cls):
        return False
    return (cls in SKILLS_CUT_CLASSES or cls.startswith(SKILLS_CUT_PREFIXES) or cls in TPS_ONLY_CLASSES
            or cls in UNLOADABLE_CLASSES)


def convert_static_meshes(pkg: Package, keep: set[int]) -> Counter[str]:
    """Rewrite the kept TPS StaticMeshes in BL2's layout, each appended at the end of the package."""
    done: Counter[str] = Counter()
    for index in sorted(keep):
        export = pkg.exports[index - 1]
        _tags, props_end = pkg.tagged_properties(export)
        head = bytes(pkg.buf[export.serial_offset:props_end])
        data = staticmesh.to_bl2(_native(pkg, export), len(pkg.buf) + len(head))
        if data is None:
            raise ValueError(f"kept mesh no longer converts: {pkg.path_of(index)}")
        pkg.relocate_export(export, head + data)
        done[f"static mesh converted: {pkg.path_of(index)}"] += 1
    return done


def pawn_cut_keeping_sounds(pkg: Package, export, cls: str) -> bool:
    """The "skills" profile's pawn cut: as the pawn profile's, but her sounds and her dialog graph stay."""
    return cls not in SOUND_CLASSES and not cls.startswith(DIALOG_PREFIXES) and pawn_cut(pkg, export, cls)


# Textures the mod draws itself: Custom Loads' scope wheel (src/aurelia/customloads.py) uses TPS's own icon strip
# (shock, fire, corrosive, explosive, cryo, heart) and its diamond frame. Their screen particle is cut, so nothing
# else keeps them; their big mips come from CharTextures_crocus.tfc, which the builder copies.
# Likewise the textures her converted effect meshes are drawn with (src/aurelia/fx.py builds their BL2 materials): the
# Diadem, Cold as Ice's shard.
SKILLS_EXTRA_ROOTS = ("Crocus_Baroness_FX.Textures.T_FX_CustomLoads_Icons_M",
                      "Crocus_Baroness_FX.Textures.T_FX_CustomLoads_E",
                      "Crocus_Baroness_FX.Textures.T_FX_Diadem_D",
                      "Crocus_Baroness_FX.Textures.T_FX_Diadem_Mask")

# Textures her particles' runtime materials draw with (src/aurelia/core/particles.py). Her own stream from
# CharTextures_crocus.tfc like the ones above. The shared effects' copies stream from TPS's base caches
# (CharTextures.tfc, 0.9 GB; Textures.tfc, 1.5 GB), which her build doesn't carry, so their mips are read from the
# player's install and stored inline (inline_textures, as for every kept texture of any package).
FX_TEXTURES = (
    "FX_CO_Gladiator.Textures.T_FX_GladShield_Ice",       # Whiteout's dome
    "FX_ENV_Weather.Textures.Snow_Flakes_Dif",            # snow clumps (Whiteout, on screen and around her)
    "FX_ENV_Weather.Textures.Snow_FlakesScreen_Dif",      # Whiteout's frost splats on the screen
    "FX_ENV_Weather.Textures.Snow_Dissipate_Mask",        # and their dissolve
    "FX_ENV_Weather.Textures.Snow_Dust_Dif",              # soft snow puffs: mist, haze, dust
    "FX_Shared_Dirt.Textures.Tex_Dustmotes2",             # ice sparkles
    "FX_ENV_VOG.Textures.CloudsA_Dif2",                   # Whiteout's snow cloud around her
    "FX_ENV_VOG.Textures.CloudsA_Alpha",
    "FX_CREA_Skag.Textures.Tex_Distortionrings",          # Magic Bullet's nova rings
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_D",  # the Contract's scroll, per language
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_D_DEU",
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_D_ESN",
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_D_FRA",
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_D_ITA",
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_D_JPN",
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_D_RUS",
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_M",
    "Crocus_Baroness_FX.Textures.T_FX_Crocus_Contract_Screen_M",  # the Contract's screen words
    "Crocus_Baroness_FX.Textures.T_FX_Master_E",
    "Crocus_Baroness_FX.Textures.T_FX_Servant_E",
    "Crocus_Baroness_FX.Textures.T_FX_HeyMadamNiceShot",   # Excellent Shot, Madam's marker
    "Crocus_Baroness_FX.Textures.T_FX_SaveTheQueen_C",     # Save the Queen's mark
)
# The texture file caches the builder copies next to her packages (her pack's own two). The game finds a cache by its
# name alone, so a kept texture may name one of these and nothing else: BL2 has caches called CharTextures and Textures
# too, with other contents (inline_textures).
CARRIED_CACHES = ("CharTextures_crocus", "Textures_crocus")

# Textures her ported effects read (src/aurelia/tpsports.py, fx.py) that BL2 has only in some maps, or not at all.
# They come from TPS's own always-loaded packages on the player's install, each into her package as
# Crocus_Baroness_FX.Textures.<its name>, in place of a texture this build cuts: her package's tables can't grow, and
# a cut texture is referenced by nothing kept. Stored inline, from CARRY_TOP down (all resident): these shade small
# sprites (snowflakes, ice chunks), which TPS's streamer, going by how big an effect is on screen, never loads sharper,
# and the hardware picks the mip per pixel as in TPS. Two are a cube map's face: BL2's runtime materials can't sample a
# cube, and BL2 gives a cube's faces no texture of their own (they read as white), but each of these cubes has six
# identical faces, so one face as a plain texture does (tpsports.CUBE_UV).
CARRY_TEXTURES = {   # TPS path -> its package under TPS's WillowGame/CookedPCConsole
    "Prop_Crystal.Textures.PatternReflection_Dif": "Startup.upk",              # the Diadem's reflection pattern
    "FX_CO_Wep_Ice.Textures.Ice_Muzzle_01": "Startup.upk",                    # her snowflakes' shape (TPS only)
    "FX_ENV_Weather.Textures.Snow_Panner_Dif": "WillowGame.upk",               # snow puffs, Winter's Fury's beams
    "Prop_Glacier.Textures.FrozenLake": "WillowGame.upk",                     # her snowflakes
    "Prop_Skybox.MoveMe.Ice_Nrm": "WillowGame.upk",
    "Prop_Skybox.MoveMe.R2Tex_SnowTempCubeStaticNegY": "WillowGame.upk",
    "FX_CO_Damage_Ice.Textures.4X4Rocks": "Startup.upk",                     # Backhand's ice chunks (TPS only)
    "Prop_Rocks_03.Textures.AridRock_Nrm": "WillowGame.upk",
    "FX_Shared_CubeMaps.CubeMaps.SphericalSpots_Cube.CubemapFace0": "WillowGame.upk",   # Backhand's goop
    "FX_Shared_CubeMaps.CubeMaps.Generic2_Cube_Tooned.CubemapFace0": "Startup.upk",     # Excellent Shot's marker
}
# Names her package's name table lacks: these take a numbered name made from one it has (the material using them).
CARRY_NAMES = {"FX_CO_Damage_Ice.Textures.4X4Rocks": "Mat_IceChunk2_0",
               "Prop_Rocks_03.Textures.AridRock_Nrm": "Mat_IceChunk2_1",
               "FX_Shared_CubeMaps.CubeMaps.SphericalSpots_Cube.CubemapFace0": "Mat_AcidSprayGoop_0",
               "FX_Shared_CubeMaps.CubeMaps.Generic2_Cube_Tooned.CubemapFace0": "M_FX_Crocus_HeyMadamNiceShot_0"}
CARRY_OUTER = "Crocus_Baroness_FX.Textures"
CARRY_TOP = 256      # the largest mip a carried texture keeps (the cube faces are 256: all of theirs)


# Custom Loads' wheel art as cut-outs. TPS draws its glyph strip through a masked material with a colour sheet BL2 lacks;
# drawn on BL2's canvas the white-on-black DXT1 art is either additive (it washes out on snow) or a black box. So the
# strip and the diamond are re-encoded as DXT1 with 1-bit alpha (src/aurelia/customloads.py tints the shapes), every mip
# rebuilt from the top one and stored inline: the three big ones sit LZO-compressed in TPS's CharTextures_crocus.tfc
# (read from the player's install), and the rebuilt export is appended at the end of the package. Same format and
# sizes; FirstResourceMemMip 0 keeps every mip resident (customloads.py checks it to tell a cut-out build from an old
# one). The strip's sixth cell, a heart Custom Loads never shows, becomes a slag splat drawn here (TPS has no slag).
CUTOUT_TEXTURES = {   # path -> (threshold, cell to paint the slag splat into or None)
    "Crocus_Baroness_FX.Textures.T_FX_CustomLoads_Icons_M": (128, 5),
    "Crocus_Baroness_FX.Textures.T_FX_CustomLoads_E": (60, None),
}


def _paint_splat(image: list[list[int]], cell: int, cells: int = 6) -> None:
    """A slag splat (a wobbly blob with droplets and two drips) into one cell of a glyph strip, white on black."""
    import math  # noqa: PLC0415
    h, w = len(image), len(image[0])
    cw = w / cells
    x0 = cell * cw
    cx, cy = x0 + cw / 2.0, h * 0.44
    unit = min(cw, h) / 85.0
    blobs = []                                                 # (dx, dy, radius) around the main body
    for angle, dist, rad in ((20, 36, 7), (85, 38, 5), (150, 35, 8), (215, 37, 6), (300, 36, 7)):
        a = math.radians(angle)
        blobs.append((math.cos(a) * dist * unit, -math.sin(a) * dist * unit, rad * unit))
    drips = [(-9 * unit, 20 * unit, 30 * unit, 5 * unit), (10 * unit, 18 * unit, 22 * unit, 4 * unit)]  # dx, top, length, r
    for y in range(h):
        for x in range(int(x0), int(x0 + cw)):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            theta = math.atan2(dy, dx)
            lit = math.hypot(dx, dy) <= (24 + 3.5 * math.sin(5 * theta) + 2 * math.sin(3 * theta + 1)) * unit
            for bx, by, br in blobs:
                lit = lit or math.hypot(dx - bx, dy - by) <= br
            for ddx, top, length, dr in drips:
                if top <= dy <= top + length:
                    lit = lit or abs(dx - ddx) <= dr * (1.0 - 0.4 * (dy - top) / length)
                lit = lit or math.hypot(dx - ddx, dy - (top + length)) <= dr * 0.75
            image[y][x] = 255 if lit else 0


def _store_mips_inline(pkg: Package, export, mips: list[tuple[int, int, bytes]]) -> None:
    """Rewrite a Texture2D export with these mips (its own, or only its smallest ones), every one stored inline and
    uncompressed, no texture file cache, all of them resident; appended at the end of the package."""
    import texdump  # noqa: PLC0415 - research helpers, only needed here
    tags, props_end = pkg.tagged_properties(export)
    head = bytearray(pkg.buf[export.serial_offset:props_end])
    # with only the smallest mips kept, the sizes, the mip count and the load-time bias follow
    reduced = len(mips) < _mip_count(pkg, export)
    ints = {"FirstResourceMemMip": 0, "LODBias": 0, "SizeX": mips[0][0], "SizeY": mips[0][1],
            "OriginalSizeX": mips[0][0], "OriginalSizeY": mips[0][1], "MipTailBaseIdx": len(mips) - 1}
    for tag in tags:
        if tag.type == "IntProperty" and (tag.name == "FirstResourceMemMip" or (reduced and tag.name in ints)):
            struct.pack_into("<i", head, tag.value_pos - export.serial_offset, ints[tag.name])
    # no texture file cache any more: with the name left set, streaming re-read the mips from TPS's .tfc at
    # these (package) offsets and drew noise (measured 2026-10-01)
    cache = next((t for t in tags if t.name == "TextureFileCacheName"), None)
    none = next(i for i, n in enumerate(pkg.names) if n.text == "None")
    if cache is not None:
        struct.pack_into("<ii", head, cache.value_pos - export.serial_offset, none, 0)
    # after the tags: 16 bytes, the mip array, then a trailer (GUIDs, an empty array): kept as they are
    prefix = bytes(pkg.buf[props_end:props_end + 16])
    pos = props_end + 16
    count = struct.unpack_from("<i", pkg.buf, pos)[0]
    if len(mips) > count:
        raise ValueError(f"{pkg.path_of(export.index)}: {count} mips, {len(mips)} given")
    pos += 4
    for _ in range(count):
        flags, _n, size, _off = struct.unpack_from("<Iiii", pkg.buf, pos)
        pos += 16 + (size if not flags & (texdump.SEPARATE_FILE | texdump.UNUSED) else 0) + 8
    trailer = bytes(pkg.buf[pos:export.serial_offset + export.serial_size])
    base = len(pkg.buf)
    body = bytearray(head + prefix + struct.pack("<i", len(mips)))
    for sx, sy, payload in mips:
        body += struct.pack("<Iiii", 0, len(payload), len(payload), base + len(body) + 16)
        body += payload + struct.pack("<ii", sx, sy)
    body += trailer
    pkg.relocate_export(export, bytes(body))


def _texture_cache_dirs(src: Path) -> list[Path]:
    """Where a TPS package's texture file caches can be: its DLC's Textures folder, its own folder, and the game's
    CookedPCConsole (CharTextures.tfc, Textures.tfc). A pack's licensed content (`DLC/<pack>/Lic/Content`) streams
    from the pack's Compat/Textures: the Claptastic Voyage's and the Holodome's looks kept only their smallest mips
    without it (2026-10-31)."""
    dirs = [src.parent.parent / "Textures", src.parent]
    if src.parent.parent.name.lower() == "lic":
        dirs.insert(1, src.parent.parent.parent / "Compat" / "Textures")
    for parent in src.parents:
        cooked = parent / "WillowGame" / "CookedPCConsole"
        if cooked.is_dir():
            dirs.append(cooked)
            break
    return dirs


def cut_out_textures(pkg: Package, src: Path) -> Counter[str]:
    import texdump  # noqa: PLC0415 - research helpers, only needed here
    done: Counter[str] = Counter()
    tfc_dirs = _texture_cache_dirs(src)
    for path, (threshold, splat_cell) in CUTOUT_TEXTURES.items():
        export = next((e for e in pkg.exports if pkg.path_of(e.index) == path), None)
        if export is None:
            continue
        values, levels = texdump.mips(pkg, export, tfc_dirs)
        if values.get("Format") != "PF_DXT1" or levels[0][2] is None:
            done[f"cut-out skipped (format or missing top mip): {path}"] += 1
            continue
        top = texdump.luminance("PF_DXT1", levels[0][0], levels[0][1], levels[0][2])
        if splat_cell is not None:
            _paint_splat(top, splat_cell)
        mips = []
        for sx, sy, _data in levels:
            image = top if (sx, sy) == (len(top[0]), len(top)) else texdump.downsample(top, sx, sy)
            mips.append((sx, sy, texdump.encode_cutout(image, threshold)))
        _store_mips_inline(pkg, export, mips)
        done[f"cut-out (1-bit alpha, all mips inline): {path}"] += 1
    return done


def inline_textures(pkg: Package, src: Path, kept: set[int], group: str | None = None,
                    own: tuple[str, ...] = ()) -> Counter[str]:
    """Every kept texture whose big mips stream from a texture file cache the build doesn't carry (TPS's base caches):
    read from the player's TPS install and stored inline (same format and data), every mip resident.

    The game finds a cache by its name alone, and BL2 has a CharTextures.tfc and a Textures.tfc of its own. Left as
    it was, such a texture reads BL2's file at TPS's offset, where no texture is, and the game stops with "I/O failure
    operating on ...Textures.tfc" the moment it streams the mip in: thirteen of her skins did, through the decals TPS
    keeps in its base cache (0.3.4, RESEARCH.md §6.37). tools/texaudit.py reads every texture of a build this way.

    These are small (her skins' decals are 512x512 at most). TPS streams a particle texture's mips by how big the
    effect is on screen: UE3's minimum of 7 (64x64) for small ones, every mip for big ones near the camera (her snow
    cloud's 1024x512 sheets, measured 2026-10-02). All resident here, the hardware picks per pixel as TPS's does; her
    ice sparkles, whose look is the 64x64 mip, clamp to it in their shader (tpsports `cap64`).

    With `group` (her effects), an inlined texture also moves under that group of hers: a BL2 map loading the same
    path later would otherwise get this copy instead of its own (forced exports already loaded are reused). Her skins'
    decals stay where they are: BL2 keeps its own under other paths."""
    import texdump  # noqa: PLC0415 - research helpers, only needed here
    done: Counter[str] = Counter()
    tfc_dirs = _texture_cache_dirs(src)
    outer = next((e for e in pkg.exports if pkg.path_of(e.index) == group), None) if group else None
    for export in pkg.exports:
        if export.index not in kept or pkg.class_of(export) != "Engine.Texture2D":
            continue
        values, _end = texdump._tags(pkg, export)                # noqa: SLF001 - the tags alone: no cache is read
        if values.get("TextureFileCacheName", "None") in ("None", *CARRIED_CACHES, *own):  # own: a hunter's (texcache)
            continue
        path = pkg.path_of(export.index)
        try:
            _values, levels = texdump.mips(pkg, export, tfc_dirs)
        except Exception:  # noqa: BLE001 - whatever a cache that isn't TPS's own raises (cut short, damaged)
            _values, levels = texdump.mips(pkg, export, [])            # the mips the package holds itself
        # A mip that can't be read (its cache is missing from the player's TPS or damaged, or TPS's cooker stripped
        # it) takes the larger ones with it: the texture keeps the mips below it, at worst the small ones its package
        # holds itself. Blurry, and never a read from a cache of BL2's.
        first = max((i + 1 for i, (_sx, _sy, data) in enumerate(levels) if data is None), default=0)
        if first >= len(levels):
            done[f"texture left streaming (none of its mips can be read): {path}"] += 1
            continue
        _store_mips_inline(pkg, export, [(sx, sy, data) for sx, sy, data in levels[first:]])
        done["textures inlined from TPS's caches (every mip)" if first == 0 else
             f"texture inlined without its {first} largest mips (not readable): {path}"] += 1
        if outer is not None and not path.startswith(group + ".") and not any(
                e.outer == outer.index and e.name == export.name for e in pkg.exports):
            struct.pack_into("<i", pkg.buf, export.pos + 8, outer.index)
            export.outer = outer.index
            done["inlined textures moved under her own group"] += 1
    return done


def _tps_cooked(src: Path) -> Path | None:
    for parent in src.parents:
        cooked = parent / "WillowGame" / "CookedPCConsole"
        if cooked.is_dir():
            return cooked
    return None


def _retagged(src: Package, export, dst: Package, patch: dict[str, Any]) -> tuple[bytes, int]:
    """An export's NetIndex and tagged properties re-encoded with `dst`'s name table, values in `patch` replaced (an
    int, or a name for a NameProperty); returns the bytes and where the source's native data starts. Raises KeyError
    if a name isn't in `dst`'s table (then the texture isn't carried)."""
    index = {n.text: i for i, n in enumerate(dst.names)}

    def fname(text: str) -> bytes:
        base, _, num = text.rpartition("_")
        if text in index:
            return struct.pack("<ii", index[text], 0)
        if num.isdigit() and base in index:              # Name_3 is FName(Name, 4)
            return struct.pack("<ii", index[base], int(num) + 1)
        raise KeyError(text)

    tags, end = src.tagged_properties(export)
    out = bytearray(src.buf[export.serial_offset:export.serial_offset + 4])     # NetIndex
    for t in tags:
        if t.name in patch and patch[t.name] is _DROP:
            continue
        out += fname(t.name) + fname(t.type) + struct.pack("<ii", t.size, t.array_index)
        if t.type in ("StructProperty", "ByteProperty"):
            out += fname(t.struct_name)
        if t.type == "BoolProperty":
            out += bytes(src.buf[t.value_pos:t.value_pos + 1])
            continue
        value = bytes(src.buf[t.value_pos:t.value_pos + t.size])
        if t.name in patch:
            new = patch[t.name]
            value = fname(new) if t.type == "NameProperty" else struct.pack("<i", new)
        elif t.type == "NameProperty" or (t.type == "ByteProperty" and t.size == 8):
            value = fname(src._fname_at(t.value_pos))                       # noqa: SLF001 - same tool family
        out += value
    return bytes(out + fname("None")), end


_DROP = object()


def carry_textures(pkg: Package, src: Path, closure: set[int]) -> Counter[str]:
    """CARRY_TEXTURES from TPS's always-loaded packages into her package (see there)."""
    import texdump  # noqa: PLC0415 - research helpers, only needed here
    from findexport import PartialPackage  # noqa: PLC0415
    done: Counter[str] = Counter()
    cooked = _tps_cooked(src)
    outer = next((e for e in pkg.exports if pkg.path_of(e.index) == CARRY_OUTER), None)
    texture_class = pkg.find_import("Engine.Texture2D")
    if cooked is None or outer is None or texture_class is None:
        done["textures not carried (TPS's packages or her texture group not found)"] += 1
        return done
    # textures this build cuts (disabled: their class points at a missing import, so they're found by their data)
    spare = [e for e in pkg.exports if e.index not in closure and _was_texture(pkg, e)]
    sources: dict[str, PartialPackage] = {}
    for path, package_name in CARRY_TEXTURES.items():
        name = CARRY_NAMES.get(path, path.rpartition(".")[2])
        base, _, number = name.rpartition("_")
        name_text, name_num = (base, int(number) + 1) if path in CARRY_NAMES else (name, 0)
        if not spare:
            done["textures not carried (no cut texture left to reuse)"] += 1
            break
        if not any(n.text == name_text for n in pkg.names):
            done[f"texture not carried (its name isn't in her package): {name}"] += 1
            continue
        try:
            source = sources.get(package_name) or sources.setdefault(package_name,
                                                                     PartialPackage.open(cooked / package_name))
            export = next(e for e in source.exports if source.path_of(e.index) == path)
            source.ensure_export(export)
            levels_total = struct.unpack_from("<i", source.buf, _mip_array(source, export))[0]
            sizes, _end = texdump._tags(source, export)
            top, skip = max(int(sizes.get("SizeX", 1)), int(sizes.get("SizeY", 1))), 0
            while top > CARRY_TOP and skip < levels_total - 1:      # the mips above CARRY_TOP aren't read
                top, skip = top // 2, skip + 1
            values, levels = texdump.mips(source, export, [cooked], skip=skip)
            kept = [lv for lv in levels if lv[2] is not None]
            if not kept or any(data is None for _sx, _sy, data in levels[len(levels) - len(kept):]):
                raise ValueError("a mip couldn't be read")
            top_x, top_y = kept[0][0], kept[0][1]
            patch = {"SizeX": top_x, "SizeY": top_y, "OriginalSizeX": top_x, "OriginalSizeY": top_y,
                     "MipTailBaseIdx": len(kept) - 1, "FirstResourceMemMip": 0, "LODBias": 0,
                     "TextureFileCacheName": "None"}
            head, native = _retagged(source, export, pkg, patch)
        except (KeyError, ValueError, StopIteration, OSError, struct.error) as ex:
            done[f"texture not carried ({type(ex).__name__}: {ex}): {name}"] += 1
            continue
        target = spare.pop(0)
        # after the tags: the SourceArt bulk header (empty when cooked), the mip array, a trailer kept as it is
        art_flags, _c, art_size, _o = struct.unpack_from("<Iiii", source.buf, native)
        if art_size and not art_flags & (texdump.SEPARATE_FILE | texdump.UNUSED):
            done[f"texture not carried (source art inline): {name}"] += 1
            spare.insert(0, target)
            continue
        pos = _mip_array(source, export)
        count = struct.unpack_from("<i", source.buf, pos)[0]
        pos += 4
        for _ in range(count):
            flags, _n, size, _off = struct.unpack_from("<Iiii", source.buf, pos)
            pos += 16 + (size if not flags & (texdump.SEPARATE_FILE | texdump.UNUSED) else 0) + 8
        trailer = bytes(source.buf[pos:export.serial_offset + export.serial_size])
        base = len(pkg.buf)
        body = bytearray(head + bytes(source.buf[native:native + 16]) + struct.pack("<i", len(kept)))
        for sx, sy, payload in kept:
            body += struct.pack("<Iiii", 0, len(payload), len(payload), base + len(body) + 16) + payload
            body += struct.pack("<ii", sx, sy)
        body += trailer
        pkg.set_class_index(target, texture_class.index)
        struct.pack_into("<i", pkg.buf, target.pos + 8, outer.index)
        target.outer = outer.index
        name_idx = next(i for i, n in enumerate(pkg.names) if n.text == name_text)
        struct.pack_into("<ii", pkg.buf, target.pos + 12, name_idx, name_num)
        target.name, target.name_idx, target.name_num = name, name_idx, name_num
        pkg.relocate_export(target, bytes(body))
        done[f"textures carried from TPS ({len(kept)} mips, {top_x}x{top_y} at most)"] += 1
    return done


def _mip_count(pkg: Package, export) -> int:
    return struct.unpack_from("<i", pkg.buf, _mip_array(pkg, export))[0]


def _mip_array(pkg: Package, export) -> int:
    """Where a Texture2D export's mip array (its count) starts: after the tags and the SourceArt bulk header."""
    import texdump  # noqa: PLC0415
    _tags, end = pkg.tagged_properties(export)
    flags, _count, size, _off = struct.unpack_from("<Iiii", pkg.buf, end)
    return end + 16 + (size if not flags & (texdump.SEPARATE_FILE | texdump.UNUSED) and size > 0 else 0)


def _was_texture(pkg: Package, export) -> bool:
    """A cut export that was a Texture2D (disabled exports point at a missing class; their data still reads as one)."""
    if pkg.class_of(export) == "Engine.Texture2D":
        return True
    try:
        tags, _end = pkg.tagged_properties(export)
    except ValueError:
        return False
    names = {t.name for t in tags}
    return {"SizeX", "SizeY", "Format"} <= names and "MipTailBaseIdx" in names


def skills_closure(pkg: Package) -> set[int]:
    return (closure(pkg, PAWN_ROOTS, pawn_cut_keeping_sounds)
            | closure(pkg, SKILL_ROOTS + ACTION_SKILL_ROOTS + SKILLS_EXTRA_ROOTS + FX_TEXTURES + particle_roots(pkg),
                      skills_cut))


# "startup" profile (M7, RESEARCH.md §6.5): her DLC's always-loaded package, Crocus_Startup_SF. Kept, by group: her
# class mods (definitions, name parts, balances, part lists, pools, drop materials), the skill-grade attributes they
# raise, her cosmetics (definitions, drop items, their pools), TPS's own asset sublibraries for those, her class
# identifier (read at runtime for its drop tables), her UI movies, and the slam damage attribute her High-Def class
# mod raises (cut until 0.4.2: the class mod's Slam Damage did nothing). Everything else is other characters' (the DLC
# gave all TPS characters seasonal skins), TPS's DLC registration (ours is roster.py), input, voice, weapons.
STARTUP_KEEP = (
    "Crocus_Baroness_ColdMoney.SkillGradeModifiers", "Crocus_Baroness_Huntress.SkillGradeModifiers",
    "Crocus_Baroness_Servant.SkillGradeModifiers", "Crocus_Baroness_Servant.Misc", "Crocus_Baroness_ActionSkill.Misc",
    "Crocus_ClassMods.", "Item_Crocus_ClassMods.", "GD_Crocus_ItemGrades.", "GD_Crocus_Itempools.", "GD_Crocus_AttributePres.",
    "GD_AllCustoms_crocus.Baroness", "GD_Baroness_Items_crocus.", "GD_CustomItemPools_crocus.Baroness",
    "GD_CustomItemPools_crocus.Rewards", "GD_CrocusPackageDef.PlayerClassId", "GD_Cork_ClassMods.Misc",
    "Cro_UI_CharacterPortraits.", "UI_Cro_CharacterIcons.", "UI_Cro_HUD_AAIcons.", "UI_Cro_HUD_AureliaAAMeter.",
    "UI_Cro_HUD_CharacterIcons.", "GD_Crocus_SlamScalar.")


def startup_wanted(pkg: Package, export, cls: str) -> bool:
    return cls == "Core.Package" or pkg.path_of(export.index).startswith(STARTUP_KEEP)


# "custom" profile: a head or skin package (CD_Baroness_*): the body classes plus the customization
# objects the engine loads by the definition's PackageName / CustomizationDataName.
CUSTOM_CLASSES = frozenset({
    "WillowGame.CustomizationDefinition", "WillowGame.CustomizationData_Head", "WillowGame.CustomizationData_Skin",
    "Engine.PhysicalMaterial", "WillowGame.WillowPhysicalMaterialProperty",
})


def wanted_in_profile(pkg: Package, export, cls: str, profile: str, closure: set[int] | None = None) -> bool:
    if profile == "all":
        return True
    if profile in ("pawn", "character", "skills"):
        return cls == "Core.Package" or (closure is not None and export.index in closure)
    if profile == "startup":
        return startup_wanted(pkg, export, cls)
    if cls in ("Engine.Material", "Engine.MaterialInstanceConstant"):
        path = pkg.path_of(export.index)
        if profile == "custom" and cls == "Engine.MaterialInstanceConstant" and path.startswith(CUSTOM_MATERIAL_PATHS):
            return True
        return path.startswith(BODY_MATERIAL_PATHS)
    if profile == "custom" and cls in CUSTOM_CLASSES:
        return True
    return cls in BODY_CLASSES or cls.startswith(BODY_CLASS_PREFIXES)


def neutralize_attachments(pkg: Package, disabled: set[int], keep_default_customizations: bool = False) -> int:
    """Turn body composition attachments that can't work in BL2 into inert IDT_Switch entries (in
    place: only the Type tag's enum FName changes):
    - IDT_ActorComponent whose component is a disabled export;
    - IDT_ActorTemplate whose template is a disabled export (TPS's "TetherComponent" spawns an
      OzWillowTether: spawning her pawn crashed on it, 2026-09-30);
    - IDT_CustomHead / IDT_CustomSkin default customizations, unless kept (they need her converted
      head/skin packages and customization objects, M7); the save's own customizations still apply."""
    switch = next((i for i, n in enumerate(pkg.names) if n.text == "IDT_Switch"), None)
    if switch is None:
        return 0
    changed = 0
    for body in pkg.exports:
        if body.index in disabled or pkg.class_of(body) != "WillowGame.BodyClassDefinition":
            continue
        tags, _ = pkg.tagged_properties(body)
        comp_tag = next((t for t in tags if t.name == "BodyComposition"), None)
        if comp_tag is None:
            continue
        inner, _ = pkg.tags_at(comp_tag.value_pos, comp_tag.value_pos + comp_tag.size)
        attachments = next((t for t in inner if t.name == "Attachments"), None)
        if attachments is None:
            continue
        count = struct.unpack_from("<i", pkg.buf, attachments.value_pos)[0]
        pos, end = attachments.value_pos + 4, attachments.value_pos + attachments.size
        for _ in range(count):
            element, next_pos = pkg.tags_at(pos, end)
            data = next((t for t in element if t.name == "Data"), None)
            if data is not None:
                fields, _ = pkg.tags_at(data.value_pos, data.value_pos + data.size)
                typ = next((t for t in fields if t.name == "Type" and t.size == 8), None)
                kind = pkg._fname_at(typ.value_pos) if typ is not None else ""
                ref = 0
                if kind == "IDT_ActorComponent":
                    cdata = next((t for t in fields if t.name == "ComponentData"), None)
                    if cdata is not None:
                        cfields, _ = pkg.tags_at(cdata.value_pos, cdata.value_pos + cdata.size)
                        comp = next((t for t in cfields if t.name == "Component"), None)
                        ref = struct.unpack_from("<i", pkg.buf, comp.value_pos)[0] if comp is not None else 0
                elif kind == "IDT_ActorTemplate":
                    obj = next((t for t in fields if t.name == "Object"), None)
                    ref = struct.unpack_from("<i", pkg.buf, obj.value_pos)[0] if obj is not None else 0
                inert = (ref > 0 and ref in disabled) or (
                    kind in ("IDT_CustomHead", "IDT_CustomSkin") and not keep_default_customizations)
                if inert:
                    struct.pack_into("<ii", pkg.buf, typ.value_pos, switch, 0)
                    changed += 1
            pos = next_pos
    return changed


def fix_material_instance(pkg: Package, export) -> bool:
    """TPS instances carry a static-permutation tail BL2 misreads (385 bytes vs BL2's 353). With
    bHasStaticPermutationResource off, BL2 reads nothing after the tags and draws the instance
    with its parent's shaders (BL2's Master_Player). Flip the bool and end the export at the tags."""
    tags, props_end = pkg.tagged_properties(export)
    for tag in tags:
        if tag.name == "bHasStaticPermutationResource" and pkg.buf[tag.value_pos]:
            pkg.buf[tag.value_pos] = 0
            pkg.set_serial_size(export, props_end - export.serial_offset)
            return True
    return False


def convert(src: Path, dst: Path, profile: str = "body", reference: Path | None = None,
            only: tuple[str, ...] | None = None, keep_default_customizations: bool = False,
            plan: Any = None) -> Counter[str]:
    """`only` (dev bisection): keep just exports whose class starts with one of these (plus packages). `plan` (a
    texcache.Plan): textures of its groups stream from the mod's own cache instead of being stored inline."""
    pkg = Package.load(src)
    engine, cooker = BL2_ENGINE_VERSION, BL2_COOKER_VERSION
    if reference is not None:
        ref = Package.load(reference)
        engine, cooker = ref.summary.engine_version, ref.summary.cooker_version

    stats: Counter[str] = Counter()
    if profile == "skills":
        stats += rename_class_imports(pkg, CLASS_IMPORT_RENAMES)     # before any class_of() below
    # (a renamed import no longer names a TPS-only class, so it can't be picked as the marker here)
    missing = next((imp for imp in (pkg.find_import(c) for c in sorted(TPS_ONLY_CLASSES)) if imp is not None), None)
    if missing is None:
        raise ValueError("no TPS-only class import to disable exports with")

    stats += prefer_default_gravity(pkg)                            # before the substitution changes their class
    stats += substitute_classes(pkg, {**CLASS_SUBSTITUTES, **(BEHAVIOR_SUBSTITUTES if profile == "skills" else {})})
    closure = {"pawn": pawn_closure, "character": character_closure,
               "skills": skills_closure}.get(profile, lambda _p: None)(pkg)
    meshes = ({e.index for e in pkg.exports if e.index in closure and convertible_mesh(pkg, e, pkg.class_of(e))}
              if profile == "skills" and closure is not None else set())
    disabled: set[int] = set()
    for e in pkg.exports:
        cls = pkg.class_of(e)
        if cls in TPS_ONLY_CLASSES:
            disabled.add(e.index)                  # BL2 already can't create these
            stats[f"skipped (TPS-only class): {cls}"] += 1
        elif cls in UNLOADABLE_CLASSES and e.index not in meshes:
            disabled.add(e.index)
            stats[f"disabled: {cls}"] += 1
        elif not wanted_in_profile(pkg, e, cls, profile, closure):
            disabled.add(e.index)
            stats[f"disabled by profile '{profile}'"] += 1
        elif only is not None and cls != "Core.Package" and not cls.startswith(only):
            disabled.add(e.index)
            stats["disabled by --only"] += 1

    # Subobjects of a disabled export would have no outer: disable them too.
    changed = True
    while changed:
        changed = False
        for e in pkg.exports:
            if e.index not in disabled and e.outer in disabled:
                disabled.add(e.index)
                stats["disabled: inside a disabled export"] += 1
                changed = True

    for index in disabled:
        e = pkg.exports[index - 1]
        if pkg.class_of(e) not in TPS_ONLY_CLASSES:
            pkg.disable_export(e, missing.index)

    for e in pkg.exports:
        if e.index not in disabled and pkg.class_of(e) == "Engine.MaterialInstanceConstant":
            if fix_material_instance(pkg, e):
                stats["material instances fixed"] += 1
    stats["body attachments neutralized"] = neutralize_attachments(pkg, disabled, keep_default_customizations)

    kept = {e.index for e in pkg.exports} - disabled
    if profile == "skills":
        kept_paths = {pkg.path_of(index) for index in kept}
        stats += Counter(f"texture not kept (missing?): {path}" for path in FX_TEXTURES if path not in kept_paths)
        stats += cut_out_textures(pkg, src)
    if plan is not None:                    # her Claptastic Voyage looks: their textures in her own cache
        stats += plan.apply(pkg, kept)
    # every profile: no kept texture may go on naming a cache the build doesn't carry
    stats += inline_textures(pkg, src, kept, CARRY_OUTER if profile == "skills" else None,
                             own=tuple(plan.names()) if plan is not None else ())
    if profile == "skills":
        stats += carry_textures(pkg, src, set(closure or ()) - disabled)
        stats += convert_static_meshes(pkg, meshes - disabled)
        stats["particle systems kept"] = sum(1 for e in pkg.exports if e.index not in disabled
                                             and pkg.class_of(e) == "Engine.ParticleSystem")

    stats["exports"] = len(pkg.exports)
    stats["kept"] = len(pkg.exports) - len(disabled)
    pkg.save(dst, engine_version=engine, cooker_version=cooker)
    return stats
