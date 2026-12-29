Loot Rebalanced 3.2a
for Borderlands Game of the Year Enhanced (PC)
by RetchERezzed


WHAT IT DOES

Loot Rebalanced makes good loot something you find while playing, not something you farm
for hours. Rare parts show up on guns and gear from every source, Pearls and Eridian weapons
actually drop, bosses and badasses drop better gear, red chests hold more items, and creatures
drop guns and gear more often. The early game still feels like the early game: rare parts
unlock at the same item levels as vanilla (9, 18 and 22).

Three strengths, switchable at any time from the mod options:

  Light      vanilla with less grind; blues turn up regularly, purples are rare and
             oranges very rare
  Moderate   the intended experience; a clear upgrade that still feels like Borderlands,
             with purples an occasional find and oranges rare but real
  Extreme    for loot-focused runs; purples are a regular find, oranges uncommon


WHAT CHANGES

  - Part rarity on guns and gear (shields, grenade mods, class mods); rare, very rare and
    legendary parts can now roll on normal enemies, where vanilla gives them zero weight
  - Unique, mission reward and Pearlescent guns and custom shields roll better material and
    accessory parts too, so the named guns you hunt for come in better versions
  - Pearlescent weapons; their share in the Knoxx DLC pools is raised x4 (Light), x8
    (Moderate) or x20 (Extreme)
  - Eridian weapons; x1.5 (Light), x2 (Moderate) or x3.5 (Extreme) in the pools that hold
    them, plus the Eridian superweapon chest layout
  - Bosses, named enemies and badasses get a higher AwesomeLevel (+3 Light, +5 Moderate, +10
    Extreme) when they die; that is the game's own "better loot from this source" value, and
    it makes their guns two to three times as likely to be purple as a normal enemy's
  - Creature drops; skags, spiderants, scythids and other creatures are 1.25 times (Light),
    1.5 times (Moderate) or 2 times (Extreme) as likely to roll their loot pool (mostly
    cash, plus guns and gear)
  - Red chests and metal weapon crates; the "2 guns plus ammo" layout is picked less often,
    so the 4 pistol, 4 gear and superweapon layouts come up more, and 1 (Light, Moderate) or
    2 (Extreme) of its ammo slots hold a shield, grenade mod or class mod instead


OPTIONS (MODS menu, Loot Rebalanced)

  Loot Strength              Light, Moderate (default) or Extreme, as above

  Find Rare Items Fix        On by default; the Find Rare Items bonus on Lilith's Catalyst
                             and Mordecai's Scavenger class mods does nothing in vanilla,
                             because players have no loot level for it to raise; with this
                             on, the bonus is applied to enemies and loot containers
                             instead; in co-op the best bonus in the party counts; do not
                             combine it with another Find Rare Items fix

  Loot Matches Your Level    Off by default; when on, guns and gear drop at your level instead
                             of the area's, using the switch the game already uses for the
                             Golden Key chest; part quality still follows the area, and vendors
                             follow it too; if you play far above an area's level, some
                             enemies there may also carry guns at your level


WHAT DOES NOT CHANGE

  - Experience; vanilla, nothing that affects XP is touched (enemy levels, health, numbers)
  - Ammo and health drops; vanilla
  - Money; mostly vanilla, except that creatures drop their cash-or-loot roll more often and
    boosted bosses roll big cash a little more often
  - Chest layout weights other than the two above, the Golden Key chest, the Destroyer
    crates and the Lance chests' layouts; vanilla
  - Which items missions and the Underdome hand out; their parts still roll from the improved
    part lists, but the rewards themselves are fixed by the game
  - Your save file; nothing is written to it, so you can add or remove the mod at any time

Vendors, mission rewards and the Golden Key chest build items from the same part lists, so
their quality rises a little too.

Some drops are fixed by the vanilla game, with or without this mod:

  - Many bosses, champions, badasses and some Guardians (for example Pinky and Digit,
    Skagzilla, Mothrakk and the base game's Arch, Sera and Principle Guardians) roll a loot
    pool whose guns and gear are always purple or better (item rarity 16 to 65), so early
    purples from them are normal
  - The Golden Key chest always gives blue or purple items and never an orange
  - Named bosses such as Nine-Toes and Sledge drop their own unique guns


WHAT TO EXPECT (numbers)

All numbers are calculated from the game's own data files, using the game's own rarity
formula, and checked with a 500-run Monte Carlo simulation per strength. Name prefixes and
titles add a little rarity on top of what is shown, in vanilla and in the mod alike.

Guns from normal enemies, item level 25 to 50, colour shares:

                 White    Green    Blue     Purple   Orange
  Vanilla         77%      23%     0.3%     0%       0%
  Light           50%      43%     6%       0.6%     0.2 to 0.3%
  Moderate        33%      49%     14%      2.5%     0.6 to 0.8%
  Extreme         16%      46%     27%      10%      1.3 to 1.9%

Per 200 guns from normal enemies (item level 25 to 50, 500 simulated runs):

                 Whites   Blue or better   Purple or better   Oranges
  Vanilla         154          0.5                0              0
  Light           100         14                  1.6            0.5
  Moderate         67         35                  6.4            1.4
  Extreme          32         76                 22              3.0

Pearls (500 simulated runs each):

                 Crawmerax kills to first Pearl   Lance chests to first Pearl
                 typical     unlucky (1 in 10)    typical     unlucky (1 in 10)
  Vanilla          50            159                358          1353
  Light            13             43                103           315
  Moderate          7             24                 44           155
  Extreme           3             10                 21            67

Gear from normal enemies, item level 25 to 50 (shields, grenade mods, class mods together):

                 Blue or better   Purple
  Vanilla            23%           0.3%
  Light              27%           1.3%
  Moderate           32%           3.2%
  Extreme            40%           7.3%

Bosses, named enemies and badasses drop better than the tables above: on every strength their
guns are two to three times as likely to be purple as a normal enemy's.


REQUIREMENTS

  - Borderlands Game of the Year Enhanced (Steam)
  - The PythonSDK for Borderlands 1 Enhanced, version 2.3 or newer
    Install guide: https://bl-sdk.github.io/willow1-mod-db/


INSTALL

1. Install the PythonSDK using the guide above; when it works, the main menu shows a MODS
   entry
2. Open the download; it holds an sdk_mods folder with LootRebalanced.sdkmod inside; copy
   that sdk_mods folder into your game folder and choose merge, or copy the file on its own
   into your existing sdk_mods folder; do not rename or unzip LootRebalanced.sdkmod
     ...\steamapps\common\BorderlandsGOTYEnhanced\sdk_mods\LootRebalanced.sdkmod
3. Start the game, open MODS, select Loot Rebalanced and choose Enable
4. Pick Light, Moderate or Extreme in its options; the change applies to all loot rolled
   from then on
5. Optional: see OPTIONS above for Find Rare Items Fix and Loot Matches Your Level

Co-op: loot is rolled by the host, so the host needs the mod. Clients do not.


CHECKING IT WORKS

In the MODS menu, Loot Rebalanced shows "Enabled - Moderate" (or Extreme) when it is active.

Open the console with the ~ key and type:

  lr_status    shows the active strength and the values the game is using, and lists any
               errors (there should be none)
  lr_stats     counts the real drops you have seen by colour; "lr_stats reset" starts over
  lr_selftest  checks, on enemies and containers near you, the loot level change the mod makes
               when an enemy dies or a container opens; changes nothing and should end in PASS

Reports are also saved to sdk_mods\settings\LootRebalanced\.

If the game crashes, please send the crash text, the file
Binaries\Win64\Plugins\unrealsdk.log from your game folder, and a list of your other mods.


UNINSTALL

Disable it in MODS and everything returns to vanilla straight away. To remove it completely,
delete LootRebalanced.sdkmod from sdk_mods and restart the game. No game files are changed.


UPGRADING FROM 2.0 OR EARLIER

Version 2.0 replaced .upk files in WillowGame\CookedPC\...\Population. The game never reads
those copies (the data it uses is built into Startup_INT.upk and the map files), so 2.0 had
no effect in game; earlier versions used the same file-replacement approach. 3.0 is a complete
rewrite that changes the live game data instead. To put the old files back, use Steam's
"Verify integrity of game files" for Borderlands GOTY Enhanced. This is optional; the old
files are harmless.


COMPATIBILITY

  - GOTY Enhanced only; not the original 2009 release
  - Essentials Mod (Enhanced) by LegX; compatible; it changes globals, keybinds, fast travel
    and loot beams and none of the loot data this mod changes, so both can be used together
    (its Speedrunner version raises XP; this mod does not)
  - Works alongside mods that replace .upk files, since this mod changes nothing on disk; if
    such a mod also changes loot, both changes apply on top of each other
  - Other SDK mods that change loot tables, part weights or drop chances may stack with or
    override this one; use one loot mod at a time
  - EnemyBalancer changes enemy levels as they spawn; not tested together yet; if the game
    crashes with both, try with this mod alone
  - Unofficial Patch SDK and QoLSlop (Knoxx class mods option) edit a few of the same part
    lists; not tested together; this mod picks up their changes the next time you load in
  - Find Rare Items Fix by MOW531 does the same job as this mod's option; use one or the other


LICENSE AND SOURCE CODE

Loot Rebalanced, Copyright (C) 2026 RetchERezzed

This program is free software: you can redistribute it and/or modify it under the terms of
the GNU General Public License, version 3, as published by the Free Software Foundation.
It comes WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
FITNESS FOR A PARTICULAR PURPOSE. The full license is in LICENSE.txt and at
https://www.gnu.org/licenses/gpl-3.0.html

Source code: https://github.com/RetchERez/BL1_GOTYE_LootRebalanced

This is an unofficial fan mod. It is not affiliated with or endorsed by Gearbox or 2K.


CHANGELOG

3.2a License text and source code link added to the download; the mod itself is the same as 3.2
3.2  New Light strength for players who want vanilla with less grind; purples rare, oranges
     very rare, Pearls x4; Moderate stays the default and is unchanged
3.1  Crash fix; with a Find Rare Items class mod equipped, or when a boss or badass
     spawned, the game could crash as enemies spawned; enemies are now only changed when
     they die, players are never changed, and the mod no longer does any background work
     (none while the game is loading, spawning enemies or rolling loot); vanilla values are
     put back when you quit, to prevent a crash on exit; Find Rare Items Fix now reads the
     bonus from your equipped class mod (in 3.0 it never found it); new lr_selftest command
3.0  Complete rewrite as a PythonSDK mod; changes the live game data, including the copies
     built into Startup and map files; new Moderate and Extreme strengths, Pearl and Eridian
     boosts, boss and badass AwesomeLevel boost, real extra chest items, gear rarity, loot at
     your level, Find Rare Items fix, console status and drop counter; every number calculated
     from the game data
2.0  Replaced loose .upk files; had no effect in game (see above)
1.3  Vendor quality, Pearl drops, chest AwesomeLevel
1.2  Creature drops, orange and legendary rates
1.1  Orange consistency fix
1.0  Initial release
