# BL1E modding reference for Loot Rebalanced

Compiled 2026-11-27 from three research passes (SDK source, console/cheat commands, BL1 loot
community knowledge) plus our own checks of the game files. [C] = confirmed from source code,
game data or in-game test; [I] = inferred, verify before relying on it.

## 1. Console on BL1E

- The shipping console prefixes every line with `say `; the SDK hooks
  `Engine.Console:ShippingConsoleCommand` and passes lines to `ConsoleCommand`, which is why the
  console works at all with the SDK installed [C, unrealsdk `game/bl1e/console.cpp`]
- Console key defaults to Tilde (`unrealsdk.console_key`) [C]
- `py <one line>` runs Python; `py << EOF` ... `EOF` for blocks; `pyexec <file>` runs a file
  relative to `pyunrealsdk.pyexec_root` [C, pyunrealsdk `commands.cpp`]
- `mods` opens the console mod menu; `rlm <module glob>` reloads Python modules (handy while
  developing) [C, mods_base]
- Used by real BL1/BL1E mods through `get_pc().ConsoleCommand(...)`: `set <Object> <Prop> <Value>`,
  `openl <map>`, `open menumap`, `disconnect`, `obj garbage` [C code; BL1E support of `set`/`obj`
  not confirmed, I]
- `getall`, `obj dump`, `obj list`, `summon`, `slomo`, `exec`: standard UE3, not seen in any BL1E
  mod, unconfirmed [I]
- `set` changes live in memory only; never persist across restart; objects in map packages lose
  them on map change [C design of MOW531 LessBadTextModLoader, I for exact rules]

## 2. Cheat manager and test commands

- `PC.CheatManager` is None by default; Bonk Utilities creates it on spawn with
  `unrealsdk.construct_object("WillowGame.WillowCheatManager", get_pc())` [C]
- Real cheat functions seen in code: `SpawnItemPool(str)`, `SetTimeOfDay(x)`, `Ghost()`,
  `Walk()`, `HLQNoClipToggle()` [C]; `GiveWeapon`, `GiveExp`, `SetLevel`, `AddCurrency` were NOT
  found anywhere, do not use those names
- List the real ones in game:
  `py import unrealsdk; print(sorted(f.Name for f in unrealsdk.find_class("WillowCheatManager")._fields()))`
- Spawn a specific item (Bonk `dropitem` pattern; arguments: definition, quantity, game stage,
  awesome level, context, out list) [C]:
  ```
  py import unrealsdk; from mods_base import get_pc; pc=get_pc(); ibd=unrealsdk.find_object("InventoryBalanceDefinition","<path>"); _,items=unrealsdk.find_class("ItemPool").ClassDefaultObject.SpawnBalancedInventoryFromInventoryBalanceDefinition(ibd,1,pc.Pawn.GetExpLevel(),65,pc,[]); [i.DropFrom(pc.Pawn.Location,unrealsdk.make_struct("Vector"),False) for i in items]
  ```
- Spawn from a pool: Bonk `droppool <pool> <n>`, or `CheatManager.SpawnItemPool("<pool>")` [C]
- Level: only `py get_pc().ServerBalanceMe(100, 999)` is seen in code (level 69, WIPES and
  replaces inventory, BL1-only mod) [C call, destructive]; no verified give-XP function;
  `ExperienceResourcePool.ExpAllPointsScale` scales XP gain [C property]
- Read level: `get_pc().Pawn.GetExpLevel()` or `get_pc().MyHud.WPRI.ExpLevel` [C]
- Save editors: WillowTree# BL1E support conflicting; back up SaveData first [I]
- Our own: `lr_status`, `lr_stats`, `lr_selftest`; test-only LR Test Tools `lrtest_fri N`

## 3. PythonSDK API notes (unrealsdk 3.2 / pyunrealsdk 1.10 / mods_base 1.12)

- `find_object(cls, path)` raises ValueError when missing; `find_all(cls, exact)` walks GObjects;
  `construct_object(cls, outer, name, flags, template_obj)` calls StaticConstructObject [C]
- `WrappedArray` is a live view; struct elements are references; `emplace_struct` exists [C]
- Hooks only see ProcessEvent / script CallFunction calls; natives called from C++ are invisible;
  PRE hook can return `Block`; changing `args` does not change the real call [C]
- `prevent_hooking_direct_calls()`; `log_all_calls(True)` writes `unrealsdk.calls.tsv` [C]
- Willow1 ObjectFlags: `KEEP_ALIVE = 0x4000` (UE3 RF_RootSet: never garbage collected),
  `ALLOW_CROSS_PACKAGE_REFERENCES = 0x4`; no destroy API, so release = unlink every reference,
  clear 0x4000, let GC collect [C flags, I meaning]
- `locking_function_calls = true` on BL1E: one mutex for hooks and Python-to-Unreal calls; never
  call Unreal from Python threads or timers [C]
- mods_base: `build_mod` -> `register_mod` -> `load_settings` enables saved mods at import time,
  i.e. on pyunrealsdk's startup thread before the main menu; settings save only on enable,
  disable, option change; nothing runs at exit (no atexit, no on_disable, interpreter never
  finalized) [C source]

## 4. Pitfalls (each one bit us or is documented)

- Calling a native function (GetAwesomeLevel) on a template/archetype object from a hook
  crashed BL1E at the main menu [C, our crash]; use properties, never functions
- BL1E `WillowPlayerPawn` has NO `AwesomeLevel` property; it exists on WillowAIPawn,
  WillowInteractiveObject, WillowVehicle, WillowInventory [C, in game + Engine.u/WillowGame.u]
- `GameViewportClient.GameSessionEnded` fires while loading into the game [C, in game]
- Exit GPF with Transient copies still referenced by part lists [C seen]; fix = unlink +
  un-root in `Engine.GameInfo:PreExit` [C function exists, I that it fires on Alt+F4]
- Network RPC args (Client*/Server*) crash when read (unrealsdk#66, likely BL1-only) [C]
- Struct containing an array copied whole crashed (unrealsdk#67, fixed in #68) [C]
- Assigning a struct array onto itself can duplicate or lose entries (pyunrealsdk#73, open) [C]
- `WrappedArray.extend` with structs inserts defaults (pyunrealsdk#96, open, BL1) [C]
- Python references do not keep Unreal objects alive outside hooks (pyunrealsdk#97) [C]
- FStrings can read as corrupt during game shutdown (unrealsdk `fstring.cpp`) [C]

## 5. Loot data facts we verified in the game files

- Item colour = BaseRarity + sum of part rarities incl. name parts; bands white <=4, green 5-10,
  blue 11-15, purple 16-49, orange 50-100, Pearl 101-169 [C]
- Weapon part rarity tiers: Rarity1_Common 0, 2_Uncommon 1, 3_Uncommoner 3, 4_Rare 5,
  5_VeryRare 8, 6_Legendary 50 [C]
- Name parts: 149 Common, 39 Uncommon, 3 Uncommoner, 30 Rare (unique titles), 59 Legendary
  (orange titles) [C, Startup_INT]
- Pinky & Digit (Nine-Toes' skags) roll `Creature_Boss_Items_Pinky_n_Digit` ->
  `Weapons_All_Pinky_n_Digit`, every entry MinRarityLevel 16 = guaranteed purple, vanilla [C]
- Nine-Toes uniques: The Big Toe (grenade launcher), The Clipper (machine pistol), titles at
  Rarity4_Rare [C]
- Find Rare Items: only `Lilith_Catalyst` and `Mordecai_Scavenger` class mod bodies carry it;
  attribute `d_attributes.Balance.AwesomeLevel` (presented as "Find Rare Items") resolves to the
  balanced actor's `AwesomeLevel` property, which players lack, so it does nothing in vanilla;
  read it from `InvManager.ItemChain` -> item `AttributeSlots` (active slot, ComputedModifierValue)
  [C]
- Early levels (Moderate, normal enemies): purple+ 0.06% at level 5, 1.7% at level 9 (vanilla
  0% / 0.02%) [C, model]

## 6. Vanilla forced-rarity drops (game data)

Pool entries with `UseRarityRange=1` force the item's rarity into a range; the game re-rolls to
fit (vanilla boss guns land in 16-65 naturally only 0.03-0.07% of the time, yet bosses reliably
drop purples) [C data, I mechanism].

| Pool | Range | Used by |
|---|---|---|
| `Creatures.Creature_Boss_Items` (guns + gear) | 16-65 | Mothrakk, Skagzilla, base-game Guardian Arch/Sera/Principle [C checked]; per research also Rakkinishu, RakkHive, Moe, Marley, Skrappy, Scar, Widowmaker, Helob, KingAracobb, QueenTarantella, Slither, Bleeder, skag/alpha Champions, badass spiderants/scythids, Hanz, Franz, Roid Rage, many DLC1/3/4 named enemies [I unchecked] |
| `Creature_Boss_Items_Pinky_n_Digit` -> `Weapons_All_Pinky_n_Digit` | 16-65 (combat rifles 15-65) | Pinky, Digit [C] |
| `Chest_Items_GoldenChest` and `*_GoldenChest` pools | 15-49 (some 11-49) | Golden Key chest: blue/purple, never orange [C] |
| `VaultBoss_Pools.*` | 5-500 / 10-500 / 11-500 | The Destroyer and its crates [I] |
| `BOSSPools.RoidRagePsycho_Boss_Items` | 5-10 | Roid Rage Psycho launcher (green) [I] |

- DLC2 Guardians (`dlc2_Balance_Guardian_*`) do NOT have the boss pool [C]
- Above-65 rolls on those pools are rare even on Extreme: at most 0.33% of rolls (level 45,
  boss AL 11), so the cap does not matter in practice [C, model]
- Fixed uniques: Nine-Toes (The Clipper; Big Toe), Sledge, Bonehead, Reaver, One-Eyed Jack,
  Kobbs, McCloud, Flynt roll `gd_itempools_custom.CustomWeapons.Weapons_<Name>` [I]

## 7. Player complaints and coverage

| Complaint | Loot Rebalanced |
|---|---|
| Pearls almost never drop | covered (x8 / x20) |
| Enhanced drops feel worse than the original | covered (part weights) |
| White/green spam | covered |
| Find Rare Items does nothing | covered (3.1 reads the equipped class mod) |
| Enemies use stock gear that never drops; Lance shotguns never drop | not covered (Legit Loot, Unofficial Patch) |
| Underdome loot poor | not covered (UnderdomeBandaid) |
| DLC1 Jakobs vendor broken | not covered (Jakobs Vendor Fix) |
| Knoxx loyalty class mods rare | partly |
| Golden Key low value early | partly (Loot Matches Your Level) |
| Vendor quality | partly (part lists only) |

Sources: Steam threads app 8980 (discussions 4335357045504228778, 1473096694446754892); Fandom,
Nexus and Reddit were not reachable by the research tools.

## 8. Other BL1E mods that touch the same data

- Unofficial Patch SDK (MOW531): edits two part-list entries we also retarget, appends class
  mod materials, adds SupportMachineGun to shops, sets bDropOnDeath on Lance pools; our next
  spawn pass picks up its edits [C source, I interaction]
- QoLSlop (Yeti) Knoxx Classmods: appends DLC3 class mod bodies pointing at shared VeryRare
  weight; retargeted on our next pass [I]
- Legit Loot SDK: bDropOnDeath everywhere, stock grades swapped; stacks (more loot) [C]
- Dedicated Drops (Yeti): own drops at death via SpawnBalancedInventoryFromPool, uses our part
  lists, ignores our boss boost [C]
- MOW531 Find Rare Items Fix: same job as our option, uses the function-call path; one or the
  other [C]
- EnemyBalancer: re-invokes population spawns at player level +1; rare tiers unlock earlier [C]
- Custom Rarities: may change rarity colour bands, so lr_stats colour counts could be off [I]
- Bonk Utilities: detectors and droppool/dropitem; read-only, compatible, useful for testing [C]
