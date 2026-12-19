# Aurelia for Borderlands 2

Aurelia, the Baroness from Borderlands: The Pre-Sequel, as a playable Borderlands 2 character: her three skill trees,
Cold as Ice, cryo (freezing, shattering, cryo guns, grenades, shields and relics), her heads and skins, her class mods
and legendaries.

**Nothing from The Pre-Sequel ships with this mod.** Her files are built on your PC, from your own copy of The
Pre-Sequel, the first time you start Borderlands 2 with the mod.

## What you need

- Borderlands 2 (PC, current Steam version) with the Willow2 mod manager (Python SDK).
- Borderlands: The Pre-Sequel installed on the same PC, with **Lady Hammerlock the Baroness Pack**. Steam and Epic
  installs are found on their own, and so is a copy in a folder beside Borderlands 2; any other folder can be given in
  the console (below).
- Optional: Commander Lilith & the Fight for Sanctuary, for a "new level 30 Aurelia" in Load Character.
- DXVK (a `d3d9.dll` beside `Borderlands2.exe`; on Linux, what Proton draws with) works since 0.6.7: see DXVK.

## Install

1. Extract the zip into your Borderlands 2 folder — the one that holds `Binaries` and `WillowGame`. The zip is a
   `sdk_mods/aurelia/...` tree, so it drops her straight into `sdk_mods/aurelia` with no guessing where to put it.
2. Start Borderlands 2. The mod finds The Pre-Sequel and builds her files in the background (about half a minute).
   A message says when it's done.
3. Restart Borderlands 2. She's in New Game.

She is a real folder under `sdk_mods`, not a single `.sdkmod` file: the converter in `sdk_mods/aurelia/convert`
builds her files from real files on disk, which a `.sdkmod` (which the mod manager loads from inside the zip,
never unpacked) can't give it. (A copy of the repository's `src/aurelia` has no `convert` folder, and the mod then
says its folder is incomplete.)

Updating: delete the old `sdk_mods/aurelia` folder first, then extract the new zip. Extracting over the old folder
works, but leaves behind the files a newer version no longer has (unused, but in the way): since 0.4.0 the mod's
files sit in subfolders (`core`, `cryo`, `baroness`), and since 0.6.6 the download holds only what the mod uses, so
`core/devbridge.py`, `convert/dump.py` and `convert/upkinfo.py` of older versions would stay. Your settings, saves
and built files are elsewhere and stay.

If The Pre-Sequel isn't found, the message says so. Give its folder in the console:
`aurelia build run "D:\Games\BorderlandsPreSequel"` (the folder that holds `Binaries` and `DLC`).

## What it writes, and where

Into your Borderlands 2 folder: `WillowGame/CookedPCConsole/Crocus_*_SF.upk` (her files, and since 0.3.0
`Crocus_IceFX_SF.upk`, The Pre-Sequel's frozen-enemy effects and, since 0.3.1, its cryo explosions, from its own
Startup.upk, and since 0.3.2 its cryo icon for item cards, from its WillowGame.upk), `CD_Baroness_*_SF.upk` (her heads and skins), `CharTextures_crocus.tfc` and `Textures_crocus.tfc`, since 0.10.0
with the Claptastic Voyage DLC `Aurelia_Marigold_SF.upk` and `Aurelia_Looks.tfc` (its heads and skins of hers), and the
folder `DLC/Aurelia` (her sounds), and since 0.6.0 her texts in the game's other languages,
`WillowGame/Localization/<language>/` (eleven small files a language, and since 0.6.1 one more with cryo's
texts, `GD_AureliaTexts.<language>`: see Languages). The record
of every file written is `sdk_mods/settings/aurelia_build.json`. The build never overwrites a file it didn't write: if
one is in the way, it stops and says so (`aurelia build adopt` moves such files to
`sdk_mods/settings/aurelia_replaced` and builds).

A mod update that changes the converter rebuilds what it affects on the next start (then asks for a restart). Files
that come out the same as before are left alone, and need no restart.

If some files can't be built, the message names them and says why, and the mod tries again at every start (and at once
from **Build her files now**). Her sound packs carry a small sound bank of Borderlands 2's own, read from your
Borderlands 2 while it runs: if another program keeps that file to itself, the message says so.

Two of her files also take a little from The Pre-Sequel's base game, for the slam: its sounds, from
`WillowGame/CookedPCConsole/Audio/Audio_Banks.pck`, go into her sound pack, and its effects into `Crocus_IceFX_SF.upk`.

The mod also keeps `sdk_mods/settings/aurelia_saveedit.json` up to date: what the game knows about her items and the
cryo parts, for the save editor fork (bl2-saveedit, based on Gibbed's) to read, show and write them. It finds the
file on its own in a Steam install.

Since 0.4.19 it also keeps `sdk_mods/settings/aurelia_shaders.bin` (about 0.1 MB): the shaders of her effects and
of cryo's, as the game's own compiler made them, so that they are compiled once and not at every start. The file
is safe to delete: the next start makes it again. A file named `aurelia_shaders.off` in the same folder turns the
keeping off (every start then compiles them, as up to 0.4.18). The file is the same whether DXVK or Windows' own
Direct3D drew when it was made: changing between them compiles nothing again.

Since 0.4.20 it also keeps `sdk_mods/settings/GuidCache_aurelia.upk` (18 KB): the names of her packages, in the form
each of the game's own DLCs has them, so that players with the mod can join each other's games. It is made again
when her files are rebuilt, and is safe to delete.

Since 0.4.21 it also keeps `Aurelia_Roster.upk` and `Aurelia_Roster_Class.upk` there (1 KB each): her class, as
blank objects with a place other players' games can name, which the mod fills at each start. They hold nothing of
any game file and are safe to delete. A file named `aurelia_coop.off` in the same folder turns them off (her class
is then made as up to 0.4.20: only the host can play her, and the others don't see her).

Since 0.5.1 there is `Aurelia_Places.upk` too (3 KB): the names of the packages the mod makes its own items
and effects in (eleven since 0.6.2), so that other players' games can be told of a cryo gun's parts. It holds
nothing of any game file either, is made again at any start it is missing or behind, and the same `aurelia_coop.off`
turns it off (the mod's items are then partial on a joined player's screen, as up to 0.5.0).

Up to 0.6.1 the mod also kept `sdk_mods/settings/aurelia_missions.json`: how far each save had got in Marcus's cryo
mission, which no save file ever named. The mission is gone since 0.6.2 and nothing reads or writes the file any
more; if you have one, it is safe to delete.

## Cryo guns

Cryo rolls like the other elements, at shock's odds, on every manufacturer that rolls elements, except Bandit (The
Pre-Sequel's cryo guns are Scav's, not Bandit's), Jakobs (no elements) and Torgue (explosive only).

Their cards show The Pre-Sequel's cryo lines: Freeze Damage / sec., Freeze Chance and "Freezes enemies solid.", and its
cryo icon, a snowflake, where the other elements show theirs: beside those lines and beside the maker's name.

What a cryo gun fires is cryo too: a launcher's rockets, an E-tech gun's darts, spikes, blobs and plasma, a Maliwan
gun's splash. They explode with The Pre-Sequel's ice explosion, and a Maliwan launcher's rocket leaves a patch of cryo
damage where it lands, as it leaves one of its own element for the others.

A cryo gun's glow is The Pre-Sequel's plain white. A cryo E-tech gun, whose shell and sights are all glow, has a
bright icy white there (since 0.5.5), the white of its shots' trails; up to 0.5.4 those parts were a dull grey. If
another mod gives such a gun a glow of its own, that one is kept.

An amp shield works with a cryo gun as with any other: a shot fired with the shield full deals the shield's Amp
Damage more, split over the gun's pellets, as cryo, and takes the Amp Shot Drain off the shield (measured in 0.6.2:
the same gain a pellet as the same gun in shock).

## With the other vault hunters

Cryo guns are any class's to use. What the classes' skills do with them was tried with each class at full ranks
(0.5.2): they do with cryo what they do with shock.
- Krieg's Bloodsplosion: a cryo kill's blast is cryo (see Frozen enemies), and a chain of them stays cryo.
- Zer0's B0re: a cryo bullet that goes through an enemy hits the one behind it as cryo, for twice the damage.
- Maya's Chain Reaction and Gaige's The Nth Degree: the bullets that go on to another enemy are cryo.
- Axton's Duty Calls is a bonus for guns without an element, and cryo is an element: since 0.5.2 a cryo gun gets none
  of it (up to 0.5.1 it did: 5% gun damage and 3% fire rate a rank).
- Salvador's Gunzerk with two cryo guns, and each class's action skill beside cryo: nothing unusual.

## Frigid Touch

Frigid Touch (the fridge on its icon) is a kill skill: for eight seconds after a kill, a share of the cryo damage she
deals comes back to her as health, 2% a rank ("Cryo Damage Life Steal" on its card). That is of the damage her hits
really do, critical hits included, and since 0.5.3 of every hit: every pellet of a shotgun's volley, both bullets of
a fast gun, and Cold as Ice's hits on a frozen enemy.

In The Pre-Sequel the skill hears of a cryo hit at most once in a tenth of a second, so of hits that land together
only one heals: a shotgun's blast heals one pellet's worth. The option **Frigid Touch** (since 0.6.5) chooses
between the two: **All Pellets Heal**, which the mod starts with, or **One Pellet Heals**, The Pre-Sequel's.

## Whiteout

Whiteout's card is The Pre-Sequel's: "Nearby Enemy Damage" -20% a rank, so -100% at five ranks and -120% with a
class mod's rank on top. The game does not take that off the enemies' damage: it divides by it. At -100% enemies
near her deal half, at -120% 45% (measured: a hit of 138 on her became 63), at -200% a third; it never reaches
nothing. It reaches enemies within about 1,000 units of her, while Cold as Ice is out.

## I Never Miss and Silver Lining

**I Never Miss** gives a stack for a sniper shot that hits an enemy (two for a critical hit) and takes them all for
a shot that misses. Borderlands 2 has sniper rifles that fire several bullets a shot: the Skullmasher's five pellets,
the Lyuda's bullet that splits, the Pimpernel's that throws off more, the Pitchfork's row of five. Since 0.6.4 a
shot is a miss only when none of its bullets hits an enemy: stray pellets of a shot that hit take nothing. Up to
0.6.3 each stray pellet counted as a miss of its own, and such a rifle could not keep a stack.
- A volley's hits are one stack (two for a critical one), not one for each pellet.
- A miss counts when its bullet lands. A shot into the open sky costs the stacks a few seconds later, when the
  bullet gives out.
- As in The Pre-Sequel: each round of a burst (a Dahl sniper, zoomed in) is a shot of its own, so a burst that kills
  with its first round loses the stacks to the rounds that follow.
- The Pre-Sequel itself counts every stray pellet as a miss: fired there, a Skullmasher's shot with three of its six
  pellets on the enemy took twelve stacks. The option **I Never Miss** (since 0.6.5) chooses: **Per Shot**, which
  the mod starts with, or **Per Pellet**, The Pre-Sequel's.

**Silver Lining** gives the killing shot back on a critical kill, with any gun but a rocket launcher. For most guns
that is one round; an E-tech sniper's shot and the Pitchfork's take two rounds, and since 0.6.4 both come back (up
to 0.6.3 one did, and the magazine still went down). The Pre-Sequel gives one round whatever the shot took. The
option **Silver Lining Crit** (since 0.6.5) chooses: **Add All Consumed**, which the mod starts with, or **Add 1
Bullet**, The Pre-Sequel's.

## Markswoman

Markswoman raises critical hit damage and aim speed. The crit part always worked; the aim-speed part used a
Pre-Sequel-only stat Borderlands 2 has no home for, so until 0.7.0 it did nothing. Now each rank zooms you in faster,
up to near-instant at 5/5, as it does in The Pre-Sequel.

## Cold as Ice's cooldown

Cold as Ice recharges in 35 seconds, as the card says. Her class is built on the Mechromancer's, which until 0.7.0
left her action skill on Deathtrap's 60-second cooldown; she has her own now. Cooldown-rate gear, and skills like
Short Summer and Cold Advance, shorten it from there.

## Frozen enemies

A frozen enemy looks as in The Pre-Sequel: coated in ice (a frost layer built for Borderlands 2, whose enemy materials
have none), icicles on its body and frost around it, the ice breaking off when it thaws. An enemy that dies frozen
shatters in a burst of ice with the Cryo Nova's blast, and its body goes.

Cryo explosions are The Pre-Sequel's ice explosions (three sizes), and a Cryo Nova shield's blast is its ice nova. A cryo
kill sets off Bloodsplosion (Krieg's skill, or a skill mod's): The Pre-Sequel's shatter in place of red gore, then its
ice explosion, dealing cryo damage.

Some enemies resist cryo. "Can't be frozen" means no freeze and no slow; the others' chance to be frozen or slowed, and
how long and how much, go down by their share.
- Mercenary Day: the snowmen (Sir Tinder Snowflake, the Frost Nippers) are immune; Snow Bandits and Snow Psycho Midgets
  resist 80%, Snow Psychos 85%, Badass Snow Bandits and the Snow Goliath 90%, and none of them can be frozen; the yetis
  resist most of it.
- The Freezing Psycho resists 75% (Normal Mode), the Arctic Maniac 95% (True Vault Hunter Mode), the Frosty Lunatic 75%
  (Ultimate Vault Hunter Mode); it can't be frozen. Snow skags are immune.
- In Windshear Waste and Three Horns, Badass Bullymongs resist 10%.
- In Tiny Tina's Assault on Dragon Keep, Badass Sorcerers resist 95%, Sorcerers 90% once they turn white (until they
  die), and Paladins and Wizards 80% while their bubble holds; none of these can be frozen meanwhile.
- Commander Lilith's New Pandora troops resist more by rank: 10% (Scouts, Recruits), 20% (Heavies), 30% (Medics,
  Infectologists), 40% (Pyros, Snipers), 60% (Commanders, Badass Snipers), 75% (the lieutenants).
- Enemies that resist fire, shock and corrosive alike resist cryo as much; fire enemies don't resist it.
- A part of an enemy that lets only a fixed share of its health through takes cryo in full, whatever the enemy
  resists (since 0.5.4): a Crystalisk's three leg crystals, a third of its health each; the Rakk Hive's eyes; the
  Leviathan's parts. The game counts a hit against such a part before the mod can make it smaller.

## Cryo gear

The Pre-Sequel's cryo gear, rolling wherever shock's does, at shock's odds:
- **Grenades:** every grenade type that rolls an element can be cryo, with The Pre-Sequel's names (Cryo MIRV, Snow Ball,
  Frigid Sheila...; the Torgue DLC's Seraph grenades are Cryo O-Negative and Cryo Crossfire, since 0.9.2) and its card line, "Cryo Damage / sec.". An area-effect grenade (Vladof's) leaves The Pre-Sequel's
  cloud of cryo damage, in an icy spray; a Bouncing Betty's shots are cryo.
- **Shields:** Cryo Nova and Cryo Spike shields, and Maliwan's **Warming** shields: immune to being frozen, like
  Grounded shields are to shock.
- **Relics:** Elemental relics can raise cryo damage, Resistance relics cryo resistance.

Cryo grenades, Cryo Nova and Cryo Spike shields and cryo damage relics show the cryo icon on their cards too.

Optional compatibility exclusions shared with BL2 TPS Vault Hunters live in `sdk_mods/settings/cryo_compatibility.json`
(older installs can still use `aurelia_compatibility.json`). By default, both mods scan every code entry in the
`Binaries\Patch_Chaos.blcm` project and skip automatic cryo additions to referenced gear and weapon part lists,
including entries in unselected BLCMM categories. This conservative scan only affects automatic cryo additions; it
does not remove changes made by the patch itself. Add exact Unreal object paths to `gear_part_lists` or
`weapon_part_lists` for other exclusions; the Deathwish grenade and Transmogrify weapon part lists are excluded by
default because Transmogrify's element-dependent behaviors do not support cryo. Edit `patch_files`
to change which BLCMM projects are scanned. Restart the game after editing the file or a patch.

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

## Slam

Crouch in mid-air to drop straight down and hit the ground around you, as in The Pre-Sequel. Everything hostile within
500 units takes the hit and is thrown back; the further you fell, the harder it hits (her skill damage at about 250
units, up to about eleven times that from 1,200).

It looks and sounds as it does in The Pre-Sequel: its ring of dust and stones, as wide as the damage reaches, and its
own sound, without the hiss of the Oz kit that ends it there (Borderlands 2 has no oxygen to refill). A cryo slam adds
The Pre-Sequel's burst of snow and its ice explosion; an explosive slam, Borderlands 2's explosion. Her High-Def class
mod's Slam Damage raises it.

When a crouch slams is the **Slam height** setting:
- **Standard TPS** (the default): always. It drops you whatever your height, as The Pre-Sequel does, and hits only if
  you then fell 250 units, which in Borderlands 2's gravity needs a ledge or a drop.
- **Only When Available**: only when the ground is at least 250 units below you, so every slam hits. Lower down,
  crouch is just crouch: nothing pulls you down.
- **Always**: when the ground is at least 150 units below you, which any jump reaches near its top. A jump on level
  ground can slam, and every slam hits. Lower down, crouch is just crouch.
- **Standard BL2**: never. Crouch in the air is just crouch.

After a slam a held crouch key keeps you crouched for as long as it is down; a toggled crouch is let go, as in The
Pre-Sequel.

## The Contract

Contractual Aristocracy needs a Servant. **Contract Mode**, in the options, says how she comes by one.

- **Auto** (the default): the Contract binds by itself: the other players are her Servants. Without one she still
  has her own share of both sides (two of the sliders in the options).
- **Control an Enemy**: hold Melee and she holds up the Contract, as in The Pre-Sequel. Keep an enemy under the
  crosshair for a moment and it signs: it is on your side until it dies or you let it go.
  - A tap of Melee is still her melee. Held, she swings and then brings up the scroll, which stays up for eight
    seconds at most.
  - The enemy has to be within 3000 units (some thirty metres) and under the crosshair for a little over half a
    second. Bosses don't sign.
  - Its name and health bar turn green. It fights your enemies and they fight it; your shots and your skills pass
    it by.
  - It is her Servant as a player would be: the two "for Servant" sliders are its share, its kills build Valet and
    heal her, its hits set enemies up for Excellent Shot, Madam, and her kills heal it. The experience for what it
    kills is yours.
  - One at a time. Show the scroll to another enemy and that one serves in its place; hold the scroll up for two
    seconds with nobody under the crosshair and your Servant is dismissed. Either way the old one is let go: it
    lives, and is your enemy again (in 0.4.15 it dropped dead).
  - It stays where it is: an enemy on your side doesn't follow you. A place that waits for every enemy to die (an
    arena's round, a locked room) waits for your Servant as well: dismiss it there.
  - As with any Contract, her Valet, Glory and Duchess stacks are lost when it ends: when the Servant dies, and
    when you let it go.
  - The other players are not bound in this mode. In co-op any Aurelia can do it, the host's or one who joined
    (since 0.5.4; up to 0.5.3 only the host's own), and two Aurelias can each have a Servant.
- **Signing** (0.4.18), as in The Pre-Sequel: hold Melee and she holds up the Contract; a player who melees her
  while it is up signs it, and is her Servant.
  - One at a time: another player who signs takes the first one's place.
  - It ends with the death of either of you, and then has to be signed again; also when the Servant leaves the
    game, and when you change the mode. There is no dismissing it with the scroll.
  - While she holds it up, a melee on her starts no duel. Other Aurelias don't sign.
  - Any Aurelia can hold it up, the host's or one who joined (since 0.5.4), and the others see the scroll in her
    hand.
  - It needs a second player: see Known limits for what co-op does and doesn't do yet. It was built and tested
    with two copies of the game on one PC.

## Languages

Her own texts are in your game's language wherever The Pre-Sequel has them (since 0.6.0): German, Spanish, French,
Italian, Japanese and Korean, and Russian in the Russian edition of Borderlands 2. The Baroness Pack carries her
skills, her skill trees, their card lines, her heads and skins and her character entry in those languages. The build
copies its text files into your Borderlands 2 as they are, and the game reads them as it reads its own DLC's. They
need no restart, a file of another mod's with the same name is left alone, and **Remove her files** takes them out
again. Up to 0.5.5 everything of hers was English in every language.

Cryo's lines on item cards follow the game's language too (since 0.6.1): a cryo gun's "Freeze Chance", "Freeze
Damage / sec." and "Freezes enemies solid.", a cryo relic's lines, a cryo shield's card and the Warming shield's
line are The Pre-Sequel's own in each of those languages. They are in its base game's text files; the build picks
them out into one small file a language (`GD_AureliaTexts.<language>`). Up to 0.6.0 they were English, and a cryo
Nova or Spike shield's card named shock in every language but English. (In another language a cryo Spike shield's
card has The Pre-Sequel's two lines; the English one has Borderlands 2's three.)

Still English, in every language:
- everything of hers and of cryo's in Traditional Chinese: The Pre-Sequel has none of it in Chinese;
- what the mod says itself: Contractual Obligations' card (rewritten for the mod's Contract Modes), its options
  and its notices;
- class mod, gun, grenade and shield names where the games themselves leave them English (in German they do).

## Heads and skins

Her heads and skins are not all unlocked from the start, and each has its own source. Borderlands 2 hands a class's
cosmetics out through rewards that every class answers with its own head or skin, and the mod gives her class her
answers: each of hers comes from the boss, mission, challenge or shop that gives the other classes theirs.

- On a new profile 3 of her 13 heads and 19 of her 93 skins are unlocked.
- Nine heads come from play:

  | Head | From |
  |---|---|
  | Mad Couture | BNK-3R |
  | Let Them Eat Cake | The Warrior |
  | Austere Adornments | Vermivorous the Invincible |
  | Ghost-Vision | Terramorphous the Invincible |
  | Vacation Souvenir | Henry (The Highlands) |
  | The #1 Head Biotch | the mission Symbiosis |
  | Death Masque | the mission Statuesque |
  | The Ultimate Trophy | the mission In Memoriam |
  | Exceptional | the challenge "...To Pay the Bills" |

- Seventy skins come from play: 31 from Badass challenges, six from missions, fourteen from bosses and creatures
  (Captain Flynt, the four assassins, King Mong, Terramorphous...), five in general loot, three in Mr. Torgue's
  vending machines, two from the Headhunter packs. The full list, read from the game, is in the project's
  `docs/cosmetic-sources.md` (github.com/Grim-Reaper/bl2-aurelia).
- What is left has no source in Borderlands 2 (The Pre-Sequel's own seasonal and DLC ones).
- Since 0.10.0, if you have The Pre-Sequel's **Claptastic Voyage** DLC, its 22 heads and skins of hers too (6 heads,
  16 skins; two unlocked from the start). They have no source in Borderlands 2 either.
- **Unlock all cosmetics**, in the options, unlocks every one of them at once.

## Class mods

Her eleven class-mod families (High Definition among them since 0.9.1: it never dropped before) drop wherever
Borderlands 2 drops class mods, Grendel's reward included, by the game's own rule for every class:
the classes in the game get their own far more often than another class's (from enemies about six times as often
as each absent class's), so an Aurelia mostly finds hers, and other vault hunters now and then find one of hers as
they find each other's.

**Her Dragon Keep set, the Artificers** (new in 0.6.9). Every vault hunter has nine class mods for Tiny Tina's
Assault on Dragon Keep, named for a Dungeons-and-Dragons class and an alignment — Axton's Ranger, Maya's Cleric,
Zer0's Rogue. The Pre-Sequel gave Aurelia none, so the mod adds hers: **True Neutral Artificer** through **Chaotic
Evil Artificer**, out of Dragon Keep's own class mods (the storage lockers, the cash chests, Butt Stallion and the
Gold Golem). All nine raise **Only the Best**, **Frostbite** and **Next to Cleanliness**, and the alignment decides
the two stats it carries, as the game's own do:

| | Good | Neutral | Evil |
|---|---|---|---|
| | shield capacity | magazine size | critical hit damage |

| | Lawful | Neutral | Chaotic |
|---|---|---|---|
| | tighter spread | reload speed | freeze chance |

Which of the three skills gets the extra points, and which loses some, is the class mod's own roll, as on any class
mod in the game.

Her legendary class mods:

| Class mod | Where |
|---|---|
| Celestial Baroness | wherever legendary class mods drop; Tubby enemies |
| Legendary Big Game Hunter, Legendary Blue Blood, Legendary Mistress (the mod's own) | the same |
| Legendary Queen (the mod's own) | Dragon Keep's class mods, now the rare find beside the Artificers |
| Eridian Vanquisher | Terramorphous |
| Chronicler of Elpis | The Warrior, one kill in ten, while an Aurelia plays |

The mod's four are made the way BL2 makes its role legendaries (Legendary Binder is the Binder with two skills
more): each is its family's own bonuses and its family's three skills, plus two, every skill at +5 (since 0.9.1;
before, all four carried Celestial Baroness's bonuses):

| Class mod | Its family's bonuses | Skills |
|---|---|---|
| Legendary Big Game Hunter | sniper damage, sniper ammo | Markswoman, Culling the Herd, I Never Miss, Wait for it..., Large Caliber |
| Legendary Blue Blood | shield capacity, fire rate | Bitter Riposte, Podsnappery, Keep Your Chin Up, Frostbite, Winter's Veil |
| Legendary Mistress | health regeneration | Duchess, Valet, Next to Cleanliness, Save The Queen, Keep Your Chin Up |
| Legendary Queen | cryo damage | Avalanche, Short Summer, Whiteout, Markswoman, Duchess |

A class mod's card says each skill's points as the skill tree counts them (whole points, rounded down), as BL2's own
classes' cards do: The Pre-Sequel rounded hers to the nearest, so a purple's lowered skill read +4 and gave 3.

Tubby enemies give legendary class mods from level 62 on, which is Ultimate Vault Hunter Mode, and need Ultimate
Vault Hunter Upgrade Pack Two; the Artificers and Legendary Queen need Tiny Tina's Assault on Dragon Keep. The Tubby
drops and Legendary Queen's own weight are new in 0.6.8: up to 0.6.7 Tubbies gave an Aurelia only the other classes'
legendaries, never her own, and Legendary Queen dropped as if it were Zer0's class mod (rarely for her, and often
for a Zer0). Class mods you already have keep working: the Artificers were added after her others, so nothing in a
save moves.

## Vehicles

In the Runner and the Bandit Technical she uses her own seat animations from The Pre-Sequel's Moon Buggy: she drives
sitting low, and on a turret she sits on its rim, as she does there. In the Sandskiff and the Fan Boat she uses Maya's.

## Console commands

Open the console (the `~` key) and type `au help` for the list. Each works on your own character, in game; in co-op,
the host's. Items go into your backpack, rolled the way the game rolls a drop, so they save like any other.

- **Items:** `au find <words>` searches item balances by name; `au give <#n|name> [rarity] [lvl N] [xN] [cryo]`
  rolls one (`au give conference call`, `au give #3 lvl 50 x2`). `au com <name> [alignment] [rarity]` gives a class
  mod (`au com mistress`, `au com mistress legendary`, `au com artificer lawful good`); `au coms` lists your class's.
  `au cryo <pistol|smg|shotgun|ar|sniper|launcher|grenade|nova|spike|relic|resist> [rarity]` gives cryo gear.
- **Character:** `au level N` (up or down; down resets your skills), `au xp N`, `au op N` (overpower levels
  unlocked), `au points N`, `au respec`, `au money|eridium|seraph|torgue N` (or `+N`/`-N`), `au backpack N`, `au ammo`.
- **Cosmetics:** `au cosmetics` lists Aurelia's heads and skins; `au cosmetics unlock <name|all>`,
  `au cosmetics lock <name|all>`, and `au cosmetics tps`, which makes them match your Pre-Sequel profile.
- **Helpers:** `au god [on|off]`, `au heal`, `au cooldown`, `au travel [station]` (no name lists them),
  `au playthrough tvhm|uvhm`.

## Options (Mods menu → Aurelia)

Three sections on one page, then two buttons: **Build her files now** and **Remove her files**. In co-op the host's
settings apply. Since 0.5.4 a joined Aurelia's Contractual Obligations card says so for the Contract: it is written
from the host's Contract Mode and sliders, not from her own.

**Aurelia**
- **Cold as Ice: Normal / TVHM / UVHM (%)**: her action skill's strength in each mode. The Pre-Sequel sizes her Diadem
  shard below full skill damage: each hit deals 80% of it, and its cryo status 10% a second, in every mode. That is 100
  here, the default; 200 doubles both, 50 halves them (10 to 1000). Both also grow with your Elemental Effect Damage,
  the Badass Rank stat (and whatever else raises it).
- **Custom Loads: Slag** (Yes): slag is on Custom Loads' wheel, after The Pre-Sequel's five elements (fire, shock,
  cryo, explosive, corrosive). No: only those five.
- **Custom Loads Visuals** (On): the blast of the nova a critical hit sets off is drawn every time. **Reduced**: at
  two fifths of its size, and at most once a second. **Off**: not at all. The nova's damage is the same in all three.
- Three skills where the mod's rule and The Pre-Sequel's differ (since 0.6.5; each starts on the mod's):
  - **Silver Lining Crit** (Add All Consumed): a critical kill gives back every round the killing shot took. **Add 1
    Bullet**: one round, as in The Pre-Sequel. They differ for guns whose shot takes more than one round.
  - **I Never Miss** (Per Shot): only a shot that hits no enemy takes the stacks. **Per Pellet**: one stray pellet
    does, as in The Pre-Sequel.
  - **Frigid Touch** (All Pellets Heal): every cryo hit heals. **One Pellet Heals**: of cryo hits that land together
    one does, as in The Pre-Sequel.
- **Contractual Obligations**: a menu of its own, for Contractual Aristocracy.
  - **Contract Mode**: Auto (the default), Control an Enemy or Signing (see The Contract, above).
  - Four sliders, in percent (0 to 200, all at 100 to begin with), say who gets how much of which side:
    - **Master buffs for Master**: how much of the Master's bonuses she gets (her gun damage, her shield and health
      from Protect Your Assets, Valet's reload speed, All Glory's critical hits, Duchess).
    - **Master buffs for Servant**: how much of those her Servants get as well.
    - **Servant buffs for Master**: how much of the Servant's bonuses she gets herself (the Servant's shield, health,
      reload speed and critical hits, and the skills a Servant sets off: Excellent Shot, Madam, Save the Queen, Keep
      Your Chin Up, You First).
    - **Servant buffs for Servant**: how much of those her Servants get.

    All at 100, everyone in the Contract has both sides in full. The Pre-Sequel's own rule is 100, 0, 0, 100: she
    the Master's side, they the Servant's. A side at 0 is off for whoever it is for. Her own two (Master buffs for
    Master, Servant buffs for Master) are hers without a Servant as well.
  - **Servants**: who her Contract binds, on its own (in Auto): every other player who isn't Aurelia (the default),
    or only the closest one.
- **Unlock all cosmetics**: a button. It unlocks every head and skin of hers in your profile, for good (it asks
  first). Otherwise they come from the places the other classes' do (see Heads and skins, above).

**Cryo**
- **Cryo Item Drops** (Yes): cryo guns, grenades, shields and relics drop like the other elements, in loot, in shops
  and on enemies. No: cryo is taken out of the game's loot lists and pools, and nothing of it is added: they are
  Borderlands 2's own again, for use beside a mod that changes them. The cryo items you own stay and work as before,
  and so do her skills and the element. It takes effect at once, both ways.
- **Slag + cryo bonus cap** (On): in Normal and True Vault Hunter Mode a slagged, frozen enemy takes at most 3x from the
  two bonuses together. Ultimate Vault Hunter Mode is never capped.
- **Enemies use cryo guns** (On): enemies roll cryo guns like any other element and can freeze you. Off: cryo guns are
  player loot only. (With Cryo Item Drops on No there are none to roll.)

**Slam**
- **Slams for**: Aurelia only (the default), everyone, or no one.
- **Slam damage type**: explosive (the default; a frozen enemy takes The Pre-Sequel's frozen explosive bonus), cryo
  (can freeze) or plain.
- **Slam height**: when a crouch slams (see Slam, above).

Settings from 0.4.1 or older carry over the first time 0.4.2 or later starts. The one Contract setting became two:
"Her + partner" is All Buffs in both, "Partner only" Standard in both, "Her 60% if solo" Standard with a partner and
60% of All Buffs alone. Custom Loads' switches for The Pre-Sequel's five elements are gone (they are always on the
wheel). The slam's "TPS rule (250)" is Standard TPS; its lower rule is Always.

0.4.14 puts the Contract's settings in their menu and replaces **Contract mode** and Solo's three choices with the
four sliders. Yours carry over the first time it starts: All Buffs is 100, 60% of All Buffs 60, Standard 100 for
one's own side and 0 for the other. Her Servants' two sliders come from Contract mode and her own two from Solo, so
alone she has exactly what she had; Solo on Standard is Solo on No, and then all four come from Contract mode. Only
if the two settings differed does something change: with a partner she now has what she had alone. Servants' "All
players" is gone (her Contract never binds another Aurelia now); a setting that said so is "All non-Aurelias".

0.4.16 takes the **Solo** setting of 0.4.14 and 0.4.15 out. Without a Servant she has what her own two sliders
give, as on Solo: Yes. If you had it on No, she now has them alone too; setting both to 0 gives her nothing alone,
and nothing of her own with a Servant either.

0.4.3 removes the Bloodwing cryo phase and its setting: the phase did nothing in the real fight, which is Borderlands
2's own again.

0.4.9 changes Slam height. Only When Available now asks for The Pre-Sequel's 250 units; up to 0.4.8 it asked for 150,
a jump's height, and that rule is the new choice Always. A new install starts on Standard TPS. A setting you already
have keeps its name: if yours says Only When Available, a jump on level ground no longer slams, and Always brings
that back.

Console: `aurelia` (status), `aurelia build` (her files' state), `aurelia build run|adopt|uninstall`.

## Switching the mod off

MODS menu, Aurelia, disable. From that moment none of the mod's code runs: every hook, its console command, and the
few ticks it turns on by itself while it has work are off, and enemies it held frozen are let go. What it has built
stays in the game until you restart it (her class, cryo's objects, cryo in the loot lists).

Started switched off, the mod does nothing at all: it doesn't look at her files or build them, and adds nothing to
the game. That is the same as the mod not being there, so the first step below applies before you play that way:
her items and cryo items aren't known to the game then, and a character that saves loses them.

## Removing the mod

1. **First move her items, cryo guns, cryo grenades and cryo shields out of every character you want to keep them on.**
   Borderlands 2 can't read items it doesn't know, and drops them the next time that character saves. They are known
   only while the mod runs. (Cryo relics are Borderlands 2's own relics: they stay, without their cryo effect.)
2. Mods menu → Aurelia → **Remove her files** (or `aurelia build uninstall` in the console). If some files are in use,
   start the game once more: they go before the game opens them.
3. Delete `sdk_mods/aurelia`, and `aurelia_shaders.bin`, `GuidCache_aurelia.upk`, `Aurelia_Roster.upk`,
   `Aurelia_Roster_Class.upk`, `Aurelia_Places.upk` and (from 0.6.1 or older) `aurelia_missions.json` in
   `sdk_mods/settings` if you like (they are only read by the mod).

Removing the mod folder without step 2 leaves `DLC/Aurelia` behind, and Borderlands 2 then reports a corrupt file at
every start. Her saves stay; without the mod they show as a character whose DLC isn't installed.

## DXVK

DXVK draws Direct3D 9 with Vulkan: a `d3d9.dll` beside `Borderlands2.exe` on Windows, and what Proton uses on
Linux. The mod works with it since 0.6.7. Tried on Windows with DXVK 3.1.1, 2.4.1 and 1.10.3 on an NVIDIA card:
the game starts, her materials and effects look the same as without it, and the mod's test suite runs through.
Linux itself has not been tried by us.

Up to 0.6.6 the game could stop on the main menu with a box that began `D3D9SafeGetConstantDesc(ConstantTable,
ConstantHandle, &ConstantDesc, &NumConstants) failed ... with error D3DERR_INVALIDCALL`: at every start for some
players, and gone for them with another DXVK version. The cause was not DXVK's. Borderlands 2 may use 4 GB of
memory addresses, and the shader compiler it carries can't read back a shader's list of constants when that list
lies in the upper 2 GB. The game never compiles shaders while it runs; the mod has it compile her effects' on the
main menu. DXVK takes more of the lower 2 GB early than Windows' own Direct3D does, so with it the list landed
above the line more often (with 2.4.1 on the test PC: one shader in four on a first start). 0.6.7 hands the game a
list it can read on either side. Without DXVK the same could happen, more rarely: the lower 2 GB are nearly full
on the main menu there too.

Two things are DXVK's own way and stay. The first start after installing or updating compiles her shaders for
longer (on the test PC 72 seconds instead of 39, with two other games running); later starts take the same 3
seconds. And the first time one of her effects is drawn after that, DXVK prepares it once more for itself, which
can be felt as a short hitch.

## Known limits

- Starting the game: the first start after installing or updating the mod compiles the shaders of her effects and
  of cryo's, about 600 of them: on the test PC 23 seconds of short freezes, up to 2.7 s each, in the first half
  minute at the main menu (longer with DXVK, see there). From the second start on they are read from a file and
  take 3 seconds in all. Up to
  0.4.18 every start compiled them (the "spike at start-up"). What every start still has is 3 to 4 seconds of setup
  when the main menu first opens. Her files themselves are built once, not at each start.
- Co-op works in part (tested with two copies of the game on one PC, two players). Every player needs the mod, in
  the same version.
  - A player with the mod can join a host with the mod (since 0.4.20).
  - **A player who joins can play Aurelia too, and everyone sees her** (since 0.4.21): her body, her name, her icon
    in the party list. Up to 0.4.20 only the host could play her, and she was a name tag and a blank icon to the
    others.
  - A joined Aurelia has her skills, and Cold as Ice works for her: the host's game runs them.
  - **The mod's own items are whole on a joined player's screen** (since 0.5.1): cryo guns of every kind, cryo
    grenade mods, the two cryo shields and her class mods, in a joined player's hands and on the ground. Up to
    0.5.0 a cryo gun showed there without its cryo element (it froze all the same: the host's game does the
    damage).
  - **A frozen enemy looks frozen on a joined player's screen too** (since 0.5.3): held in its pose, coated in
    ice, with its icicles, thawing when it thaws for the host and bursting when it dies frozen. Up to 0.5.2 the
    others saw it standing still with Borderlands 2's own slow rings around it.
  - **Everyone sees the Contract held up** (since 0.5.4): the scroll hangs from her hand on the other players'
    screens too, as in The Pre-Sequel. Up to 0.5.3 only the host's own Aurelia saw hers, and nobody else's.
  - **A joined Aurelia can hold her Contract up** (since 0.5.4): Control an Enemy and Signing work with her own
    Melee key and her own crosshair, and her skill card tells of the host's Contract Mode. Up to 0.5.3 only the
    host's Aurelia could. Her game tells the host's through the mod manager's own networking library, which comes
    with the manager.
  - A player who joins on one of the game's own characters plays as usual. In the test it fought beside her, went
    down, died and came back, and was her Servant.
  - A host on one of the game's own characters with a joined Aurelia works as well: she is seen, her items are
    whole, enemies freeze for both, and the host's player can sign her Contract (tried since 0.5.3).
  - Not tried: three or four players; players far apart on a map; a real connection (both copies ran on one PC).
  - The console's `suicide`, typed by a player who has joined, crashed the host in both tries. Dying in a fight
    did not.
- A turret that rides on a bigger robot (Saturn's four, a Badass Constructor's two) is not hit by her skills' own
  damage (Custom Loads' bonus hit and nova, the slam, the Contract's cryo hit): the robot takes its share of it, as
  it does of every hit on its turrets. Up to 0.4.21 such a hit made the game stand still. Her guns, the shard and
  the cryo status hit those turrets as they hit anything.
- Her combat voice lines are hers; TPS's story dialog isn't converted. In Tiny Tina's Assault on Dragon Keep, where every
  character has their own line for spell grenades, the Grog Nozzle and the Crit, she uses lines of her own that fit.
- Her voice is built in all six languages The Pre-Sequel speaks (English, French, German, Italian, Japanese, Spanish),
  and Borderlands 2 plays the one of its own language; only English has been played. Her texts follow the game's
  language since 0.6.0, where The Pre-Sequel has them (see Languages for what is still English). Her lines have
  no subtitles, as in The Pre-Sequel, which has none for a character's battle lines.
- A few of her lines are never spoken, because nothing in Borderlands 2 sets them off: the ones for accepting and
  refusing another Baroness's Contract, for six more of her Contract skills, for a teammate's Pre-Sequel action
  skill, and for oxygen. Her line for offering the Contract is hers again since 0.4.15, when she holds up the scroll.
- Up to 0.3.2 none of her own sounds or lines could be heard (the game never opened her audio pack); 0.3.3 fixes that.
- Up to 0.3.4 thirteen of her skins stopped the game when put on or previewed ("I/O failure operating on
  ...Textures.tfc"): Vault Hunter Prime, Snick-It Whites, Bargain Bin Skin, Greed is Lovely, Hyperion Courage, Hyperion
  Defender, Jakobs Ideals, Jakobs Quality, Weapon of the Aristocracy, Mauve Mistress, I am Basically Royalty, Tediore
  After Market and Tediore Top Shelf. 0.4.1 fixes that: the first start after the update rebuilds her files and asks
  for a restart.
- In the Bandit Technical's bed she climbs in and out without an animation.
- Tested with the Steam versions of both games as of October 2026. An Epic install of The Pre-Sequel is found the
  same way, but no Epic copy has been tried. A Pre-Sequel whose files differ from the tested ones gets a warning: some
  of them may convert wrongly.
- Frozen enemies' ice coat is built for Borderlands 2 (its enemy materials have no ice layer): close to The Pre-Sequel's,
  not the same. It covers the body and what the enemy wears on it, not its gun. Cryo explosions sound like shock's.
- The cryo icon is The Pre-Sequel's own picture, taken from your copy when her files are built. After an update from
  0.3.1 or older, the first start rebuilds one file and asks for a restart; until then cryo cards show no icon.
- Her action skill's cryo damage over time is The Pre-Sequel's: a tenth of its skill damage per second, where the hit
  deals eight tenths. Badass Rank's Elemental Effect Damage raises it, like any status damage, and since 0.4.3 the
  shard's hits as well (no Badass Rank stat reached an action skill's hits before). Since 0.4.2 both can also be raised
  or lowered for each mode (Cold as Ice, in the options).
- Up to 0.4.1 her class mods raised her skills and didn't say which: their cards showed no "+5 ... Skill" lines, and
  High-Def's Slam Damage did nothing. 0.4.2 fixes both. A class mod you already have shows its lines the next time its
  save is loaded.
- In 0.4.2, with Slam height on Only When Available, a crouch in mid-air slammed at any height wherever the floor is
  one of the game's invisible ones, and the slam's sound ended in The Pre-Sequel's oxygen hiss. 0.4.3 fixes both; its
  first start rebuilds her sound pack and asks for a restart.
- Up to 0.4.3 a cryo gun's projectiles dealt explosive damage, not cryo: every cryo rocket launcher, and the E-tech
  Dart, Spiker, Splatgun, PBFG and Launcher (the Plasma Caster's splash too; the Blaster and the Railer were fine). A
  cryo Maliwan launcher's rocket left a patch of slag. A cryo area-effect grenade (Vladof's) went off once and then
  did nothing, and a cryo Bouncing Betty's shots had no element. 0.4.4 fixes all of it, for the guns and grenades you
  already have too. Its first start rebuilds one file and asks for a restart.
- Up to 0.4.13 a cryo E-tech gun shot purple: its bolts' trails and its muzzle flash were slag's (assault rifles,
  SMGs, shotguns and snipers), and a cryo Spiker's or Dart's bolts had no trail. 0.4.14 gives cryo its own, white.
- What cryo still borrows there: a rocket's trail and a plain gun's muzzle flash look as they do without an element
  (an E-tech launcher's are the same for every element); the cryo cloud's spray is a first pass at The
  Pre-Sequel's, without its sheet of ice on the ground; a cryo Singularity has no rising glow, and a cryo Fastball
  glows like an explosive one. A thrown E-tech Tediore gun explodes with explosive damage whatever its element, as
  in Borderlands 2 itself.
- Up to 0.4.4 the game stuttered with the mod on: a short freeze at every enemy that spawned if "Enemies use cryo
  guns" was off, and smaller ones at each frozen kill, slam, Custom Loads nova, save and press of the action skill
  key (any character's), with a longer one at the start of every map. 0.4.5 takes these out (the spawn freeze is
  gone, the others are a third or less of what they were). The game's own hitches, when it loads enemies or a new
  area from disk, are still its own.
- Up to 0.4.5, in a crowd (Spawn Multiplier at 25x and the like) cryo made frames long: a freeze cost 3.5 ms, a thaw
  1 ms and a frozen kill 4.4 ms, each all at once, so fifty enemies frozen by one blast were a fifth of a second.
  0.4.6: a freeze is 0.9 ms and a frozen kill 2 ms; a frozen enemy's frost and icicles come a few at a time over the
  next frames (in a big crowd up to half a second after the freeze), and a crowd thaws over a few frames. Measured
  alone; co-op is still untested.
- Up to 0.4.6 her Contract dealt with every kill by itself, all in the next frame: about a millisecond each, so
  fifteen enemies dying at once (a nova in a crowd) were 15 ms in that frame. 0.4.7 counts each player's kills of a
  frame and deals with them as one (the Valet stacks, the heals and the shield refills add up to the same), and
  takes at most 2 ms a frame for the hits it watches, one for each attacker and enemy.
- Up to 0.6.1 a shotgun fired into a crowd made single frames long ("lag spikes"; reported with Whiteout and an amp
  shield). The mod's own work for every cryo pellet (0.45 ms) and for every frozen enemy killed (2.5 to 6 ms) fell
  into the frame the blast landed in: 24 pellets and six frozen kills were 25 to 45 ms of one frame on the test PC.
  0.6.2: a cryo pellet is 0.12 ms and a frozen kill 1.4 (11 ms for the same blast), a hit without an element 0.05
  where it was 0.13, and the freeze a shattered enemy passes on to those beside it comes in the next frames.
  Neither Whiteout nor the amp shield adds to what a hit costs; the shield makes more of the hits kills.
- Up to 0.4.7 a save the mod has no record for (one written on another install or machine, or while the mod was
  off) was read in whatever order the last character's record had put the item libraries in. After a character
  from an older release, such a save's modded items could come up as other items. 0.4.8 reads it in the order the
  mods load in, whatever was played before.
- Up to 0.4.9, after going back to the main menu and into a game again, frozen enemies did not thaw for as long as
  the stay before had lasted: they stayed frozen until they died. 0.4.10 thaws them on time.
- Up to 0.4.9 the work the mod does for each map was done only for the first map of a session: after a fast travel
  or a level's exit, the lists and pools a map brings along (a DLC's, a level's uniques) got no cryo, Marcus did not
  offer the cryo step in a Sanctuary reached that way, and a boss's map did not get her legendary's drop. 0.4.10 does
  it at every map.
- Up to 0.4.9 an enemy frozen in a leap or a swing played the move out before it stood still. 0.4.10 keeps its pose
  as it is at the freeze. A frozen enemy is a statue, not a ragdoll: it is not thrown about.
- Up to 0.4.9 the landing of a slam let go of a held crouch key (you stood up with the key down), and a Goliath whose
  helmet was shot off while he was frozen kept a helmet of frost. The cryo status could also land on objects that
  take statuses (a radio, Sanctuary's piano), with an error in the log each time. 0.4.10 fixes these.
- Up to 0.4.10 the game could stop with a "Fatal error" box (`pyunrealsdk.dll` at the top of its list) a moment after
  an enemy froze that wears pieces on its body, such as a Goliath with his helmet and strap: the frost for the second
  piece was read from memory the game had just given up. It was there since 0.3.1 and struck by luck. 0.4.11 fixes it.
- From 0.4.6 to 0.4.12, beside the Sanity Saver mod on a game whose sanity check is not hex-edited out, every load
  brought in a second copy of each cryo gun the character carried, and every opening of the bank a second copy of
  each cryo gun and cryo grenade in it, which could leave no room for the bank's other items. 0.4.13 fixes it. The
  copies that are there stay: sell or drop them.
- Up to 0.5.3 a Crystalisk could not be killed with cryo guns alone: it resists the elements by half, the mod halved
  each cryo hit after the game had counted it in full against the crystal, and with all three crystals gone it
  stood there with half its health and nothing left to shoot. 0.5.4 fixes it. One left that way by an older
  version stays that way: leave the area and come back for a fresh one.
- Up to 0.6.2, beside the Unofficial Community Patch, a class mod of hers made after the patch was executed had a
  wrong card: no line for Freeze Chance, Cryo Damage or Slam Damage, and its Max Health as a share ("+149742%
  Maximum Health" on a level 38 Eridian Vanquisher). The patch writes the game's list of class-mod card lines anew,
  and the mod's lines were gone from it. Only the card was wrong: the bonus was the flat one all along. 0.6.3 gives
  her class mods their lines as their cards are drawn, whatever the list holds. The rest of the patch has not been
  run with the mod.
- Other mods it has been run beside (0.6.4, the test copy, one player): Sanity Saver 2.3, the Unofficial Community
  Patch 5.0.4, the Athena character mod (version 6) and the Doppelganger (0.9.8.2), all four at once. Starting,
  loading a character and going into the Mines of Avarice, by fast travel and through the Immortal Woods' exit,
  went without a crash. The game used 2.4 to 2.7 GB of the 4 GB a 32-bit program can address. Other mod lists, a
  higher resolution and long sessions have not been tried.
- The Eridian Vanquisher's third bonus in The Pre-Sequel is air control, which Borderlands 2 does not have: it has
  the other two (shield recharge rate, maximum health) and its five skills.
- Up to 0.6.2 the class mod a new level 30 Aurelia starts with had no title: it read "Privileged Class". 0.6.3
  gives it one for characters started from then on.
- A Raging Goliath's swollen chest and arms show the frozen tint without the frost layer: his own material swells the
  body as it is drawn, and the frost shell, which has the body's unswollen shape, lies inside there.
- With a Contract slider below or above 100, her Glory, Valet and Duchess stacks still build one at a time; what each
  stack gives follows the slider.
- The Contract with a partner: in the co-op tests (see above) it bound the other player, gave it the Servant's
  health, and counted its kills for her Valet stacks. The rest of what it gives and takes between two players is
  untested.
- Signing (0.4.18) was tested with two copies of the game on one PC, where the second player's melee on her signed
  as it should. Not tried: a third player signing in the second one's place, and a real death of either player
  (the endings were tested by telling the Contract that one had died).
- Control an Enemy (0.4.15) was built and tested without a hand on the keys: everything after "her Melee key is
  down" is tested, the key's own reading is not, nor a gamepad's. The Pre-Sequel's sound of the scroll coming up
  isn't carried over. (Up to 0.5.3 other players didn't see the scroll; since 0.5.4 they do.)
- Up to 0.4.1 her two language-neutral sound packs (`Audio_Banks_aurelia.pck`, `Audio_Streaming_aurelia.pck`) failed to
  build with a "permission error" on a PC where Borderlands 2's own sound pack couldn't be read while the game ran,
  and she and cryo stayed silent. 0.4.2 reads only the small bank it needs, takes it from one of the game's DLC packs
  when the game's own can't be read, and tries again; start the game once with 0.4.2 and restart when it says so.

## Versions

0.5.0 is the first version in which two players can play her. It is 0.4.22 under another number: 0.4.14 to 0.4.22
were built one after another and not uploaded, and this file names them where it says which of them changed what.
0.5.1 makes the mod's items whole for players who join; 0.5.2 takes Duty Calls' bonus off cryo guns; 0.5.3 draws
frozen enemies frozen for players who join and makes Frigid Touch heal for every cryo hit; 0.5.4 lets an Aurelia
who joined hold up her Contract, shows the scroll in her hand to everyone, and lets cryo guns kill Crystalisks;
0.5.5 gives cryo E-tech guns their glow. 0.6.0 brings her texts in the game's language, 0.6.1 cryo's. 0.6.2 cuts
the mod's work for each hit and each frozen kill (the lag with shotguns in crowds) and takes Marcus's cryo mission
out. 0.6.3 keeps her class mods' card lines beside the Unofficial Community Patch and gives a new level 30
Aurelia's class mod its title. 0.6.4 lets I Never Miss keep its stacks with sniper rifles that fire several bullets
a shot, and has Silver Lining give back both rounds of a two-round shot. 0.6.5 adds an option for each of the three
skills where the mod's rule is not The Pre-Sequel's (Silver Lining, I Never Miss, Frigid Touch). 0.6.6 changes
nothing in play: the download holds only what the mod uses (the development bridge and the converter's research
tools and command lines are out), and the first start after the update makes her files again and finds them the
same. 0.6.7 ends a stop at the main menu ("D3D9SafeGetConstantDesc ... failed"), which came with DXVK mostly, and
is the first version tried with DXVK. 0.6.8 has Tubby enemies drop her legendary class mods and makes Legendary
Queen hers in Dragon Keep (see Class mods). 0.6.9 gives her the nine Artificers, the Dragon Keep class mods every
other vault hunter has and The Pre-Sequel never gave her. 0.6.2, 0.6.3 and 0.6.5 were uploaded on 2026-10-07.

## Credits

Made by **Grim Reader** and **Claude** (Anthropic's AI): Grim Reader directed it, made the calls and play-tested it;
Claude did the research and wrote the converter and the mod. Built on the bl-sdk team's willow2-mod-manager.

Borderlands 2 and Borderlands: The Pre-Sequel are by Gearbox Software and 2K. This mod is not affiliated with them.
