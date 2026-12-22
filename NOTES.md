# Loot Rebalanced 3.0 (BL1 GOTY Enhanced, PythonSDK)

Release files: `dist/LootRebalanced-3.0.zip` (sdk_mods/LootRebalanced.sdkmod + readme.txt).
Public readme: `readme.txt`. Build: `python -I build.py [--install]`.
Tests: `python -I tests/test_logic.py`. Model: `model/` (see below).

## Why v2.0 failed (audit 2026-11-22)
- It replaced loose `CookedPC/Packages/GameData/Population/*.upk` files, which the game never
  reads. The live data is baked into `Startup_*.upk` (rarity weights) and about 60 LZO-compressed
  map packages (chests, creatures, Pearls).
- Its edits were also wrong:
  - the creature change hit the Scavenger skill pool
  - the chest changes raised chances that were already 100%
  - the Pearl change raised the non-Pearl filler entry
  - Weight_0..5 are item-type weights, not rarity
- 3 of its 7 files were vanilla copies.

## Game facts used (all read from the installed data / scripts)
- Item rarity = type BaseRarity + sum of all part rarities, including name parts
  (`WillowWeapon/WillowItem.StaticCalculate*RarityLevel` bytecode).
- Part rarity values:
  - weapon parts by tier: 0 / 1 / 3 / 5 / 8 / 50
  - gear parts by tier: 0 / 2 / 4 / 6 / 8 / 10
  - BaseRarity: grenade mods and class mods 6, artifacts 50
- Colour bands: white <=4, green 5-10, blue 11-15, purple 16-49, orange 50-100, Pearl 101-169.
- Weight formula: `Multiplier * (Level^Power + Offset)`; Level = AwesomeLevel for
  Weight_Awesome_N.
- Rare tiers unlock at item level 9 / 18 / 22 (MinSpawnLevels).
- Manufacturer rule: a `None` entry is ignored, and a matching manufacturer entry replaces
  DefaultWeight (BL2 LightChaosman rule). The plausibility check agrees: the other reading
  predicts 38% purple from vanilla enemies.
- Hooks: `SetupInteractiveObjectLoot` is native with no script callers, so it is never fired.
  The real chest hook is `PopulationFactoryInteractiveObject:CreateInteractiveObject`.
- `WillowPawn`/`WillowAIPawn` have native `Get/SetAwesomeLevel`.

## Mod design
- Shared `gd_Balance.Weighting.Weight_Awesome_3..6` stay vanilla, because money, chest layouts
  and a boss pool use them too.
- The mod constructs `Transient.LR_Weight_Awesome_N` (template = vanilla, KEEP_ALIVE) and points
  only part lists at them:
  - `WeaponPartListDefinition` and `ItemPartListDefinition`
  - the `*PartData.WeightedParts` inside `Weapon/ItemPartListCollectionDefinition` (uniques,
    rewards, Pearls, custom shields)
- Multiplicative edits are computed from remembered vanilla values; object references are stored
  by path:
  - creature gun/gear pool chance
  - the red chest / metal crate 2-gun layout weight
  - ammo slots turned into gear slots
  - Pearl entries in the 6 DLC3 pools
  - Eridian entries and the Eridian chest layout
- Bosses, named enemies and badasses: AwesomeLevel = original + boss_al. The original is
  remembered per pawn, so the boost is idempotent and is re-applied at death.
  - Rule: `.Named.`, `Badass` or `Champion` in the name; the explicit BOSS_NAMES; or a boss-only
    pool.
  - Excluded: common Guardians, the plain Drifter, the VaultBoss rakk and the loot dummy.
- Hooks:
  - player spawn: full pass
  - container create: that container's definition
  - pawn init / factory: that pawn's definition, plus the boss boost
  - three death hooks
  - part lists re-checked at most every 5 s
- Commands `lr_status` and `lr_stats` are registered outside the mod (`commands=[]`), so they
  work while it is disabled.
- The mod menu status line reads "Enabled - Moderate/Extreme". Proof Mode was removed from the release at the user's request.

## Presets (final, rebalanced 2026-11-22 after user review)
| | Moderate | Extreme |
|---|---|---|
| offsets 3/4/5/6 | 8/6/6/150 | 15/12/15/500 |
| creature | x1.5 | x2 |
| 2-gun layout | x0.6, 1 gear slot | x0.4, 2 gear slots |
| Pearl | x8 | x20 |
| Eridian | x2 | x3.5 |
| boss AL | +5 | +10 |

Targets:
- Moderate: Crawmerax Pearl in ~7 kills (unlucky ~24); per 200 guns 67 whites, 6.4 purple+,
  1.4 oranges.
- Extreme: Pearl in ~3 kills (unlucky ~10); per 200 guns 32 whites, 22 purple+, 3 oranges.
- Bosses: about 2x a normal enemy's purple rate.
- The first draft (x50/x200 Pearls, offsets 12/10/12/400 and 30/25/35/2000) was rejected as too
  generous.

## Verification
- Offline tests run both struct behaviours. They cover no-stacking, restore (including duplicate
  copies), map reload, streamed objects, the hooks, the boss rule and double-boost scenarios,
  collections, the menu status line and pyproject parsing.
- `model/rarity_model.py` and `model/gear_model.py` give analytic rarity from the game data;
  `tune.py` evaluates presets.
- `model/montecarlo.py` was run 500 times per preset, seed 30. The independent part-by-part
  sampler matches the model within 0.7 points. Results are in `model/montecarlo_results.txt`.
- Known model limit: weapon name parts (prefix/title rarity) are not modelled, so real drops
  skew slightly better than the tables, in vanilla and in the mod alike.
- Added on 2026-11-23, "Find Rare Items Fix" default on, "Loot Matches Your Level" default off (enemy-carried guns share grades with drops, so it cannot be limited to drops):
  - "Loot Matches Your Level" sets `bMatchLootToPlayerLevel` on gun and gear grades, the switch
    vanilla uses for the Golden Key chest.
  - "Find Rare Items Fix" adds the highest player AwesomeLevel to an enemy at death and to a
    container on UsedBy.
- Still not addressed: which items missions and the Underdome hand out (fixed by the game; their
  parts do roll from the improved part lists).

## Environment
- SDK v2.3 installed 2026-11-22 with the user's OK. To remove it, delete
  `Binaries/Win64/dinput8.dll`, `Binaries/Win64/Plugins/` and `sdk_mods/`.
- The in-game console roller (`SpawnBalancedInventoryFromPool` called from the console) fails
  about 97% of the time, so lr_test was removed. Use the model plus `lr_stats`.

## 3.1 (testing build, 2026-11-27)
- Crash fix from 3.0.1 relabelled 3.1; new lr_selftest (Get/SetAwesomeLevel round trip on live
  enemies/containers, restores, PASS/FAIL report)
- Research: no BL1E mod is known to call SetAwesomeLevel; only MOW531 Find Rare Items Fix (BL1,
  UsedBy PRE + PostBeginPlay PRE); unrealsdk issues #66/#67, pyunrealsdk #73/#96/#97 checked; mod
  uses in-place field edits and int casts, so none apply
- Untested-on-BL1E hooks: InitializeBalanceDefinitionState, SetupInteractiveObjectLoot,
  CreateInteractiveObject, SetupBalancedPopulationActor, AddInventoryOnDeath, WillowAIPawn:Died
  (all data-only writes now)
- SDK log: Binaries\Win64\Plugins\unrealsdk.log; EnemyBalancer not tested together
- 2026-11-27 load crash (user, GPF before the game loaded, GThread frames): the 3.0.1 PostRender
  tick ran find_all/edits on BL1E's loading-screen thread. Removed the tick entirely. Find Rare
  Items bonus = scan of player pawns at full passes + note_player() from Died(Killer) and
  UsedBy(User) args. 3.0 (no tick) had passed in game
- 2026-11-27 second load crash, read from WillowGame\Logs\Launch-backup-*.log: crash at the main
  menu (CONTEXT_PRESENCE_MENU), stack = ProcessEvent hook -> Python -> game function call ->
  ProcessEvent GPF. The GThread frames are normal for BL1E (game loop thread), so the PostRender
  theory was wrong. Real cause: since 3.0.1, apply_all (enable + player spawn, which also fires
  on the menu map) called GetAwesomeLevel on every WillowPlayerPawn, including player templates
  in packages. Same root as BoethiahQueen's 3.0 crash (3.0 scanned players from spawn hooks).
  Fix: AwesomeLevel read/written only as a property (Bonk Utilities reads it on BL1E); the mod
  now calls no game functions at all; player scan limited to :PersistentLevel. actors
- Game log with crash text: Documents\My Games\Borderlands Game of the Year\WillowGame\Logs
- 2026-11-27 IN GAME (user, Fyrestone/Skag Gully, lvl 2): loads past menu, lr_selftest PASS 10/10 (5 skag pups + 5 objects), lr_status errors none after kills. Boss boost (Nine-Toes) not yet run
- 2026-11-27 boss boost confirmed in game: Pawn_Balance_Skag_Pinky (badass, dead) at AwesomeLevel 6 = base 1 + Moderate boss_al 5; Nine-Toes killed, PASS 10/10 again. 3.1 ready to upload
- 2026-11-27 purples at lvl 2-4 explained: Pinky & Digit roll Creature_Boss_Items_Pinky_n_Digit ->
  Weapons_All_Pinky_n_Digit, every entry MinRarityLevel 16 (purple floor) = vanilla design
- Find Rare Items: only Lilith_Catalyst and Mordecai_Scavenger bodies carry it; the attribute
  d_attributes.Balance.AwesomeLevel resolves to the actor property AwesomeLevel (what the mod reads)
- testmod/LRTestTools (test only, never shipped): lrtest_fri N raises the player's AwesomeLevel
  property by N and prints enemy/container loot levels on death/use
- 2026-11-27 exit GPF (engine-only stack, after 'Windows client shut down'): added GameInfo.PreExit + GameViewportClient.GameSessionEnded hooks that restore_all() so part lists stop referencing Transient LR copies before teardown; not yet verified in game
- 2026-11-27 lrtest_fri showed WillowPlayerPawn has NO AwesomeLevel property (it lives on
  WillowAIPawn, WillowInteractiveObject, WillowVehicle, WillowInventory). So 3.0/3.1 player reads
  always failed -> FRI bonus was always 0. Now player_find_rare(): InvManager.ItemChain -> each
  item's AttributeSlots, active slot with AttributeToModify d_attributes.Balance.AwesomeLevel,
  sum ComputedModifierValue (MOW531's approach, property reads only)
- Removed the GameViewportClient.GameSessionEnded hook: it fired while loading into the game
- Player deaths no longer log a "death" error (players have no BalanceDefinitionState)
- LR Test Tools lrtest_fri N now patches LR's find_rare_bonus to return N (test only)
- 2026-11-27 lifecycle (from SDK source research): on_enable at launch runs on pyunrealsdk's
  startup thread -> now no object work unless a player exists; first SpawningProcessComplete
  applies. PreExit: _shutting_down, _enabled=False, restore_all, release_lr_defs (clear 0x4000 =
  RF_RootSet, forget copies), writes settings/LootRebalanced/last_exit.txt (fsync) as proof it ran.
  on_disable also releases copies. SDK never runs anything at exit (no atexit, no on_disable).
- 2026-11-27 research pass: see research/REFERENCE.md (console/cheats, SDK API + pitfalls, vanilla forced-rarity pools, complaints, mod overlaps); readme now has a vanilla guaranteed-drops note and Unofficial Patch/QoLSlop/MOW531 FRI compatibility lines
- 2026-11-27 IN GAME: lrtest_fri 3 -> grunts died at loot level 3 (0+3), TreasureChest 3, Crate_Military 5; real equipped read 0 on Roland (no error); quit to desktop clean (Exit: Exiting / Log file closed, no dump), last_exit.txt: restored 824 values, copies released. Exit crash fixed

## 3.2 (2026-12-21): Light strength
- Asked for by a Nexus user (3 "legendaries" in a Dahl Badlands shop; asked about halving off3..)
- Light = off 4/3/3/40, creature 1.25, chest_2gun 0.8, chest_gear 1, pearl 4, eridian 1.5,
  boss_al 3; Moderate default and unchanged; menu order Light, Moderate, Extreme
- Model (normal enemies, lvl 25-50): W 49-50 G 43-44 B 6.1-6.5 P 0.6 O 0.2-0.3; Monte Carlo
  (model/montecarlo_results_light.txt, MC_ONLY=Light, seed 30): per 200 guns whites 100, blue+
  14, purple+ 1.6, orange 0.47; Crawmerax 13/43, Lance 103/315; boss lvl40 AL+3 purple 1.95%
- Gear (gear_model.py, POOL_VANILLA=True = the 3.0 corrected method): Light 27% blue+, 1.3% purple
- Halving offsets is not linear: oranges ~halve (one legendary part), purples drop far more
  (several rare parts at once); other preset keys are separate
- model/tools/ now holds the UE3 parser (upk.py, props.py, lzo.py), rebuilt from the session
  transcript; it used to live only in a temp folder. Watch for the ByteProperty enum block: it
  must appear once (a doubled copy makes every object with a ByteProperty fail to parse)
- Game reinstalled 2026-12-21 (build 9171464); SDK + mod need reinstalling for in-game tests
