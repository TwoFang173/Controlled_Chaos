# BL2 TPS Vault Hunters - The Pre-Sequel's vault hunters in Borderlands 2

(Formerly BL2TPS.)

Play The Pre-Sequel's vault hunters in Borderlands 2: Wilhelm, Nisha, Athena, Claptrap, Jack and Aurelia, with
the cryo element and the slam. **Nothing from The Pre-Sequel is in this download.** The mod builds every file it
needs on your PC, from your own copy of *Borderlands: The Pre-Sequel*.

## You need

- Borderlands 2 on PC with the Python SDK (willow2-mod-manager, a current release).
- Borderlands: The Pre-Sequel installed on the same PC (Steam finds it on its own; on Linux under Proton too).
- For Aurelia: The Pre-Sequel's Lady Hammerlock the Baroness Pack. For Jack: its Handsome Jack Doppelganger Pack.
  Wilhelm, Nisha, Athena and Claptrap need no DLC.

## Install

1. Extract the zip into your Borderlands 2 folder (the one with `Binaries` and `WillowGame`). It puts the mod in
   `sdk_mods/bl2tps/`.
2. If you use another mod for one of these characters (the standalone Aurelia mod, a Claptrap, Wilhelm, Nisha,
   Athena or Doppelganger mod), switch it off in the Mods menu. If it stays on, this mod leaves that character out and
   says so.
3. Start Borderlands 2. On the main menu it tells you what isn't built yet. Open **Mods > BL2 TPS Vault Hunters** (every hunter is
   ticked; untick any you don't want) and press **Build / update now**. The build runs while you play; its progress
   shows on the left of the screen. When it says it's done, **restart the game** once.
4. Pick the hunter in New Game (or "Create New Level 30 ..." with Commander Lilith), or switch a character's class at
   the Quick Change station.

If the mod can't find The Pre-Sequel, it says so; give it the folder in the console:
`tpsvh tps <your Pre-Sequel folder>`.

**Check the mod** (in the same menu) says, for each character, whether it is built and in the game, and what is in
its way. Files another mod left where a character's go (say the standalone Aurelia mod you removed), and DLC folders
such a mod left behind (the cause of a "Corrupt File" message at start), are moved aside by **Build / update now**
and kept in `sdk_mods/settings/bl2tps_replaced`. A character whose own mod is still switched on is left out instead,
and the message says which mod to switch off.

## Console commands

Open the console (the `~` key) and type:

- `tpsvh` - build what is ticked (the same as **Build / update now**).
- `tpsvh check` - each character's state, what is in its way (the same as **Check the mod**).
- `tpsvh tps <folder>` - build from The Pre-Sequel in that folder, when it isn't found on its own; the folder is
  remembered for later starts. Spaces and backslashes are fine.

`bl2tps` works too (the mod's name up to 0.1.2).

For players, `vh help` lists the rest. Each works on your own character, in game; in co-op, the host's. Items go
into your backpack, rolled the way the game rolls a drop, so they save like any other.

- **Items:** `vh find <words>` searches item balances by name; `vh give <#n|name> [rarity] [lvl N] [xN] [cryo]`
  rolls one. `vh com <name> [alignment] [rarity]` gives a class mod (`vh com paladin lawful good`,
  `vh com mistress legendary`); `vh coms` lists your class's. `vh cryo <pistol|smg|shotgun|ar|sniper|launcher|
  grenade|nova|spike|relic|resist> [rarity]` gives cryo gear.
- **Character:** `vh level N` (up or down; down resets your skills), `vh xp N`, `vh op N`, `vh points N`,
  `vh respec`, `vh money|eridium|seraph|torgue N` (or `+N`/`-N`), `vh backpack N`, `vh ammo`.
- **Heads and skins:** `vh cosmetics [hunter]` lists yours (or that hunter's), `vh cosmetics [hunter] unlock <name|all>`,
  `vh cosmetics [hunter] lock <name|all>`, `vh cosmetics [hunter] tps` (match your Pre-Sequel profile).
- **Helpers:** `vh god [on|off]`, `vh heal`, `vh cooldown`, `vh travel [station]`, `vh playthrough tvhm|uvhm`.

## Class mods: where each character's drop

- **Aurelia**: her ten class mod families drop like any class's (enemies, chests, vending machines), and their
  cards name the skills they raise. Her legendary class mods come from where each class's do: Tubby enemies (level
  62 and up), Dragon Keep's Gold Golem (Legendary Queen), Terramorphous and The Warrior. Her nine Dragon Keep class
  mods (True Neutral Artificer to Chaotic Evil Artificer) come out of Dragon Keep's lockers, cash chests, Butt
  Stallion and the Gold Golem.
- **Wilhelm, Nisha, Athena, Claptrap, Jack**: nine Dragon Keep class mods each (Lawful Good to Chaotic Evil
  Fighter, Gunslinger, Paladin, Bard and Warlock) from Dragon Keep's lockers, cash chests, Butt Stallion and the Gold
  Golem; each raises three of his skills and two stats set by its alignment. They need Tiny Tina's Assault on Dragon
  Keep, and are for the host only in co-op for now. No other class mods of their own yet.

## Co-op

Every player needs this mod, the same version, and the same hunters built. Joined players can play every hunter,
slam, and use their action skills as the host can.

## Cryo compatibility - Controlled Chaos

Cryo gear and weapon part-list exclusions are shared with the standalone Aurelia mod in
`sdk_mods/settings/cryo_compatibility.json`. By default, the mod scans every code entry in
`Binaries\Patch_Chaos.blcm` and skips automatic cryo additions to referenced gear and weapon part lists, including
entries in unselected BLCMM categories. The Deathwish grenade and Transmogrify weapon part lists are excluded by
default; Transmogrify's element-dependent behaviors do not support cryo. This only prevents
the mod from adding cryo to those lists; it does not remove changes made by the patch. Add exact Unreal object paths
to `gear_part_lists` or `weapon_part_lists`, or change `patch_files` to scan other BLCMM projects. Restart the game
after editing the settings or a patch.

Named SDK cryo definitions are published with BL2's native public-reference flag (0x400000000) and kept alive;
their outer packages are made referenceable too. Once SDK cryo has initialized, current and future BLCMM
definitions can reference its existing damage types, parts, explosions, attributes and card presentations
directly. Restart after installing this change and execute the patch after the SDK mods finish initializing.
Re-executing the patch then binds references that previously became null.

As a fallback at map registration, both mods resolve SDK cryo parts explicitly declared in the saved patch's
executable weapon elemental and grenade accessory commands. This repairs null cryo references and truncated
arrays while preserving the other rolls, restored entries' weights and stage indices, and the live slot's
enabled state. The repair is independent of random cryo additions and honors explicit exclusions such as
Transmogrify. Existing saved items and Spark hotfix arrays are unchanged.

## Remove

Untick what you no longer want and press **Remove unused files**: it removes the files of what isn't ticked (saves
are untouched). To remove the mod, untick everything, press it, then delete `sdk_mods/bl2tps/`. If you delete the
folder first, Borderlands 2 shows a "Corrupt File" message at every start for the files the mod built.
