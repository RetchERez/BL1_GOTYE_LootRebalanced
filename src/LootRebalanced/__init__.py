"""
Loot Rebalanced v3 - Borderlands GOTY Enhanced (PythonSDK)

Why this is an SDK mod: the loot data the game actually uses is baked into Startup_*.upk and
into each map package, so replacing the loose Packages/GameData/Population/*.upk files does
nothing. This mod edits the live objects instead, and re-checks them right before loot is
rolled (player spawn, enemy spawn, container creation, enemy death), so map-baked copies are
covered too.

Rarity: the game's shared part-tier weights (gd_Balance.Weighting.Weight_Awesome_3..6) are also
used by money drops, chest layouts and a boss pool. To change item quality without touching
those, the mod leaves the shared definitions vanilla, makes its own copies (LR_Weight_Awesome_N)
with a higher Offset, and points only weapon/gear part lists at the copies. (The boss
AwesomeLevel boost does reach boss money pools through the shared weights: bosses roll big cash
a little more often. The readme says so.)

Every edit is computed from the vanilla value captured the first time the mod touches it, so
re-applying never stacks, and disabling restores vanilla.
"""

from __future__ import annotations

import re
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from unrealsdk import construct_object, find_all, find_object, logging
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from mods_base import (
    ENGINE,
    SETTINGS_DIR,
    BoolOption,
    Mod,
    SpinnerOption,
    build_mod,
    command,
    get_pc,
    hook,
)

TAG = "[Loot Rebalanced]"
REPORT_DIR = Path(SETTINGS_DIR) / "LootRebalanced"
KEEP_ALIVE = 0x4000  # Willow1 object flag (mods_base ObjectFlags.KEEP_ALIVE)

# --------------------------------------------------------------------------------------------------
# Tuning (calibrated with model/rarity_model.py against the installed game data)
#
# off3..off6   added to ValueFormula.Offset of the mod's copies of Weight_Awesome_3..6.
#              The game formula is  Multiplier * (Level^Power + Offset)  with Level =
#              AwesomeLevel, so the weight actually added is off * Multiplier
#              (tier 3: x1, tier 4: x1.5, tier 5: x0.5, tier 6: x0.2). Vanilla weights at
#              AwesomeLevel 0 (normal enemies) are ~101 / 60 / 20 / 5 / 0 / 0 / 0 for tiers
#              0..6. Rare tiers still unlock at vanilla item levels 9 / 18 / 22.
# creature     multiplier on the chance a creature rolls its Creature_Small/Large_Items pool
#              (the pool that holds its guns and gear).
# chest_2gun   multiplier on how often red chests / metal crates pick the "2 long guns + ammo"
#              layout (vanilla ~101 against ~20 for each 4-item layout).
# chest_gear   how many of that layout's ammo slots become a gear item instead.
# pearl        multiplier on the Pearlescent entries inside the six DLC3 pools that hold them
#              (vanilla share per gun rolled: 0.17% Crawmerax / all-weapons pools, 0.04-0.05%
#              Lance chest long-gun / pistol pools).
# eridian      multiplier on Eridian weapon entries inside item pools (Lance enemies, Knoxx
#              chests, Underdome) and on the Eridian "superweapon" chest layout.
# boss_al      AwesomeLevel added to bosses, named enemies and badasses when they spawn. This
#              is the game's own "better loot from this source" value; it raises the part-tier
#              weights for that enemy's drops only.
# --------------------------------------------------------------------------------------------------
PRESETS: dict[str, dict[str, float]] = {
    "Light": {
        "off3": 4.0, "off4": 3.0, "off5": 3.0, "off6": 40.0,
        "creature": 1.25, "chest_2gun": 0.8, "chest_gear": 1, "pearl": 4.0,
        "eridian": 1.5, "boss_al": 3,
    },
    "Moderate": {
        "off3": 8.0, "off4": 6.0, "off5": 6.0, "off6": 150.0,
        "creature": 1.5, "chest_2gun": 0.6, "chest_gear": 1, "pearl": 8.0,
        "eridian": 2.0, "boss_al": 5,
    },
    "Extreme": {
        "off3": 15.0, "off4": 12.0, "off5": 15.0, "off6": 500.0,
        "creature": 2.0, "chest_2gun": 0.4, "chest_gear": 2, "pearl": 20.0,
        "eridian": 3.5, "boss_al": 10,
    },
}
WEIGHT_DEFS = {
    3: "gd_Balance.Weighting.Weight_Awesome_3_Uncommoner",
    4: "gd_Balance.Weighting.Weight_Awesome_4_Rare",
    5: "gd_Balance.Weighting.Weight_Awesome_5_VeryRare",
    6: "gd_Balance.Weighting.Weight_Awesome_6_Legendary",
}
TIER_OF_NAME = {path.split(".")[-1]: tier for tier, path in WEIGHT_DEFS.items()}
PART_LIST_CLASSES = ("WeaponPartListDefinition", "ItemPartListDefinition")
CREATURE_POOLS = {"Creature_Small_Items", "Creature_Large_Items"}
GEAR_POOL = "gd_itempools.GeneralItemPools.A_Pool_Gear"
CHEST_GEAR_SLOTS = ("ammo4", "ammo3")  # converted in this order
# Red chests ("TreasureChest_2guns": base, awesome, custom, Jakobs, Knoxx no-ammo variants) and
# metal weapon crates ("MetalCrate_2guns"). Golden Key chest, Destroyer crates and Lance chests
# use other layout names and are deliberately left alone.
TWO_GUN_SUFFIX = "_2guns"
# The only pools that hold Pearlescent entries (scan of all base + DLC data).
PEARL_POOLS = tuple(f"dlc3_gd_itempools.Treasure_ChestPools.{n}" for n in (
    "Chest_Weapons_All_enhance",
    "Chest_Weapons_All_enhancePool_Weapons_All_plus_BSG_Crawmerax",
    "Chest_Weapons_CombatRifle_enhance",
    "Chest_Weapons_Launchers_enhance",
    "Chest_Weapons_LongGuns_enhance",
    "Chest_Weapons_Pistols_enhance",
))

# Rarity bands from gd_globals.General.Globals RarityLevelColors.
TIERS = (
    ("White", -999, 4),
    ("Green", 5, 10),
    ("Blue", 11, 15),
    ("Purple", 16, 49),
    ("Orange", 50, 100),
    ("Pearl", 101, 169),
)


def tier_of(level: int) -> str:
    for name, lo, hi in TIERS:
        if lo <= level <= hi:
            return name
    return "Other"


# --------------------------------------------------------------------------------------------------
# Options
# --------------------------------------------------------------------------------------------------
def _reapply_strength(_opt: Any, value: str) -> None:
    apply_all("strength changed", strength=value)


opt_strength = SpinnerOption(
    "Strength",  # identifier (keeps saved settings); shown as "Loot Strength"
    "Moderate",
    ["Light", "Moderate", "Extreme"],
    wrap_enabled=True,
    display_name="Loot Strength",
    description_title="Loot Strength",
    description=(
        "Light: vanilla with less grind. Blues turn up regularly, purples are rare, oranges "
        "very rare, and a Pearl usually takes about 13 Crawmerax kills instead of 50.\n\n"
        "Moderate (recommended): a clear upgrade that still feels like Borderlands. Blues are "
        "common, purples an occasional find, oranges rare but real, and a Pearl usually "
        "takes about 7 Crawmerax kills instead of 50.\n\n"
        "Extreme: for loot-focused runs. Purples are a regular find, oranges uncommon, and a "
        "Pearl usually takes about 3 Crawmerax kills.\n\n"
        "All three keep the early game intact. Changes apply to loot rolled from now on."
    ),
    on_change_while_enabled=_reapply_strength,
)


opt_level = BoolOption(
    "Loot Matches Your Level",
    False,
    "On",
    "Off",
    description_title="Loot Matches Your Level",
    description=(
        "On: guns and gear drop at your level instead of the area's, so earlier areas, late "
        "chests and farming stay worthwhile. Part quality still follows the area. This is the "
        "switch the game itself uses for the Golden Key chest; vendors follow it too.\n\n"
        "Off (default): vanilla item levels. If you play far above an area's level, some "
        "enemies there may also carry guns at your level."
    ),
    on_change_while_enabled=lambda _o, v: apply_all("level option changed", level=v),
)
opt_fri = BoolOption(
    "Find Rare Items Fix",
    True,
    "On",
    "Off",
    description_title="Find Rare Items Fix",
    description=(
        "The Find Rare Items bonus on Lilith's Catalyst and Mordecai's Scavenger class mods "
        "does nothing in vanilla, because players have no loot level for it to raise. With "
        "this on, the bonus is added to an enemy right before it drops loot and to a container "
        "when you open it.\n\nOff: vanilla behaviour."
    ),
)


def current_cfg(strength: str | None = None) -> dict[str, float]:
    return PRESETS.get(strength or opt_strength.value, PRESETS["Moderate"])


# --------------------------------------------------------------------------------------------------
# Safe, verified, non-stacking edits
# --------------------------------------------------------------------------------------------------
_TOKEN = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(?:\[(\d+)\])?")

# (class name, object path, field path) -> vanilla value. Object references are stored as
# ("__obj__", class, path) and looked up again when needed, never as raw pointers, because the
# object they point at may unload with a map and reload elsewhere.
_vanilla: dict[tuple[str, str, str], Any] = {}
_stats: Counter[str] = Counter()
_errors: list[str] = []
_last_apply = {"reason": "never", "time": 0.0, "ms": 0.0}
_enabled = False


def _tokens(path: str) -> list[tuple[str, int | None]]:
    return [(m.group(1), int(m.group(2)) if m.group(2) else None) for m in _TOKEN.finditer(path)]


def _walk(root: Any, toks: list[tuple[str, int | None]]) -> Any:
    cur = root
    for name, idx in toks:
        cur = getattr(cur, name)
        if idx is not None:
            cur = cur[idx]
    return cur


def _assign(root: Any, toks: list[tuple[str, int | None]], value: Any) -> None:
    parent = _walk(root, toks[:-1])
    name, idx = toks[-1]
    if idx is None:
        setattr(parent, name, value)
    else:
        getattr(parent, name)[idx] = value


def _set_deep(root: Any, toks: list[tuple[str, int | None]], value: Any) -> None:
    """Fallback for struct access that returns copies: rebuild and write back every level."""
    name, idx = toks[0]
    if len(toks) == 1:
        if idx is None:
            setattr(root, name, value)
        else:
            arr = getattr(root, name)
            arr[idx] = value
            setattr(root, name, arr)
        return
    container = getattr(root, name)
    child = container if idx is None else container[idx]
    _set_deep(child, toks[1:], value)
    if idx is not None:
        container[idx] = child
    setattr(root, name, container)


def _is_obj(v: Any) -> bool:
    return hasattr(v, "_path_name") and hasattr(v, "Class")


def _freeze(v: Any) -> Any:
    if _is_obj(v):
        return ("__obj__", str(v.Class.Name), v._path_name())
    return v


def _thaw(v: Any) -> Any:
    if isinstance(v, tuple) and len(v) == 3 and v[0] == "__obj__":
        try:
            return find_object(v[1], v[2])
        except ValueError:
            return None
    return v


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) < 1e-5
        except (TypeError, ValueError):
            return False
    if _is_obj(a) and _is_obj(b):
        return a._path_name() == b._path_name()
    return a == b


def _obj_key(obj: UObject) -> tuple[str, str]:
    return (str(obj.Class.Name), obj._path_name())


def _write(obj: Any, toks: list[tuple[str, int | None]], value: Any) -> bool:
    """Write and verify. Falls back to a full write-back chain if struct access gave copies."""
    _assign(obj, toks, value)
    if _same(_walk(obj, toks), value):
        return True
    _set_deep(obj, toks, value)
    return _same(_walk(obj, toks), value)


def edit(obj: UObject, path: str, target_from_vanilla: Callable[[Any], Any], rule: str) -> None:
    """Set obj.<path> to target_from_vanilla(vanilla). Verifies the write landed."""
    toks = _tokens(path)
    cls, opath = _obj_key(obj)
    key = (cls, opath, path)
    cur = _walk(obj, toks)
    if key not in _vanilla:
        _vanilla[key] = _freeze(cur)
    target = target_from_vanilla(_thaw(_vanilla[key]))
    if target is None and _is_obj(cur):
        _stats[rule + " (skipped: reference not loaded)"] += 1
        return
    if _same(cur, target):
        _stats[rule + " (already set)"] += 1
        return
    if not _write(obj, toks, target):
        msg = f"write did not stick: {opath}.{path}"
        if msg not in _errors:
            _errors.append(msg)
            logging.warning(f"{TAG} {msg}")
        _stats[rule + " (FAILED)"] += 1
        return
    _stats[rule] += 1


def restore_all() -> int:
    """Put every remembered value back on every loaded copy of the object."""
    restored = 0
    by_class: dict[str, list[tuple[str, str, Any]]] = {}
    for (cls, opath, path), value in _vanilla.items():
        by_class.setdefault(cls, []).append((opath, path, value))
    for cls, entries in by_class.items():
        wanted = {opath for opath, _, _ in entries}
        objs: dict[str, list[Any]] = {}
        try:
            for o in find_all(cls, exact=True):
                p = o._path_name()
                if p in wanted:
                    objs.setdefault(p, []).append(o)
        except Exception as ex:  # noqa: BLE001
            logging.warning(f"{TAG} restore scan failed for {cls}: {ex}")
            continue
        for opath, path, value in entries:
            for obj in objs.get(opath, ()):
                try:
                    toks = _tokens(path)
                    target = _thaw(value)
                    if target is None and isinstance(value, tuple):
                        continue
                    if _same(_walk(obj, toks), target) or _write(obj, toks, target):
                        restored += 1
                    else:
                        logging.warning(f"{TAG} restore did not stick for {opath}.{path}")
                except Exception as ex:  # noqa: BLE001
                    logging.warning(f"{TAG} restore failed for {opath}.{path}: {ex}")
    return restored


# --------------------------------------------------------------------------------------------------
# Rarity: mod-owned copies of the tier weights, used only by part lists
# --------------------------------------------------------------------------------------------------
_lr_defs: dict[int, Any] = {}


def _name(obj: Any) -> str:
    return str(obj.Name) if obj is not None else ""


def ensure_lr_defs(cfg: dict[str, float]) -> None:
    """Create (once) and keep current the mod's weight copies."""
    for tier, path in WEIGHT_DEFS.items():
        van = find_object("AttributeInitializationDefinition", path)
        lr = _lr_defs.get(tier)
        if lr is None:
            name = "LR_" + path.split(".")[-1]
            try:
                lr = find_object("AttributeInitializationDefinition",
                                 f"{ENGINE.Outer._path_name()}.{name}")
            except ValueError:
                lr = construct_object("AttributeInitializationDefinition", ENGINE.Outer, name,
                                      0, template_obj=van)
            lr.ObjectFlags |= KEEP_ALIVE
        # The copy was built from the vanilla definition as its template, so it already has
        # the vanilla formula; only the Offset differs.
        want = float(van.ValueFormula.Offset.BaseValueConstant) + float(cfg[f"off{tier}"])
        if not _write(lr, _tokens("ValueFormula.Offset.BaseValueConstant"), want):
            raise RuntimeError(f"weight copy for tier {tier} did not take the new offset")
        if not _same(lr.ValueFormula.Multiplier.BaseValueConstant,
                     van.ValueFormula.Multiplier.BaseValueConstant):
            raise RuntimeError(f"weight copy for tier {tier} does not match the vanilla formula")
        _lr_defs[tier] = lr  # only a verified copy is ever used


def _retarget(v: Any) -> Any:
    """vanilla weight reference -> the mod's copy (anything else unchanged)."""
    tier = TIER_OF_NAME.get(_name(v)) if v is not None else None
    if tier is None or tier not in _lr_defs:
        return v
    try:
        if not v._path_name().startswith("gd_Balance.Weighting."):
            return v
    except Exception:  # noqa: BLE001
        return v
    return _lr_defs[tier]


def _is_tier_ref(ref: Any) -> bool:
    n = _name(ref)
    return n in TIER_OF_NAME or (n.startswith("LR_") and n[3:] in TIER_OF_NAME)


# part-list path -> field path of its first tier-weighted entry (None = list has none).
# Lets the periodic re-check skip lists that already point at the mod's copies.
_first_tier_slot: dict[str, str | None] = {}


def _list_done(obj: Any, prefix: str) -> bool:
    try:
        key = obj._path_name() + "|" + prefix
    except Exception:  # noqa: BLE001
        return False
    if key not in _first_tier_slot:
        return False
    slot = _first_tier_slot[key]
    if slot is None:
        return True
    try:
        return _name(_walk(obj, _tokens(slot))).startswith("LR_")
    except Exception:  # noqa: BLE001
        return False


def patch_part_list(obj: Any, prefix: str = "") -> None:
    """Point every tier-weighted entry of obj.<prefix>WeightedParts at the mod's copies.
    prefix is "" for part lists, or e.g. "MaterialPartData." inside part-list collections
    (unique, reward and Pearlescent guns, custom shields)."""
    if _list_done(obj, prefix):
        _stats["part list (already set)"] += 1
        return
    try:
        parts = _walk(obj, _tokens(prefix + "WeightedParts"))
    except AttributeError:
        return
    first: str | None = None
    for i in range(len(parts)):
        wp = parts[i]
        if _is_tier_ref(wp.DefaultWeight.InitializationDefinition):
            first = first or f"{prefix}WeightedParts[{i}].DefaultWeight.InitializationDefinition"
            break
        mfgs = wp.Manufacturers
        for k in range(len(mfgs)):
            if _is_tier_ref(mfgs[k].DefaultWeight.InitializationDefinition):
                first = (f"{prefix}WeightedParts[{i}].Manufacturers[{k}].DefaultWeight."
                         f"InitializationDefinition")
                break
        if first:
            break
    for i in range(len(parts)):
        wp = parts[i]
        if _is_tier_ref(wp.DefaultWeight.InitializationDefinition):
            edit(obj, f"{prefix}WeightedParts[{i}].DefaultWeight.InitializationDefinition",
                 _retarget, "part weight -> mod tier copy")
        mfgs = wp.Manufacturers
        for k in range(len(mfgs)):
            if _is_tier_ref(mfgs[k].DefaultWeight.InitializationDefinition):
                edit(obj, f"{prefix}WeightedParts[{i}].Manufacturers[{k}].DefaultWeight."
                          f"InitializationDefinition", _retarget, "part weight -> mod tier copy")
    try:
        _first_tier_slot[obj._path_name() + "|" + prefix] = first
    except Exception:  # noqa: BLE001
        pass


# Part-list collections hold per-slot part data for unique, reward and Pearlescent guns and for
# custom shields (378 tier-weighted entries across base game and DLC, mostly material parts).
COLLECTION_SLOTS = {
    "WeaponPartListCollectionDefinition": (
        "BodyPartData", "GripPartData", "MagazinePartData", "BarrelPartData", "SightPartData",
        "StockPartData", "ActionPartData", "AccessoryPartData", "MaterialPartData"),
    "ItemPartListCollectionDefinition": (
        "BodyPartData", "LeftSidePartData", "RightSidePartData", "MaterialPartData"),
}


def patch_part_lists() -> None:
    if len(_lr_defs) != len(WEIGHT_DEFS):
        _stats["part lists skipped (weight copies not ready)"] += 1
        return
    for cls in PART_LIST_CLASSES:
        for obj in find_all(cls, exact=False):
            patch_part_list(obj)
    for cls, slots in COLLECTION_SLOTS.items():
        for obj in find_all(cls, exact=False):
            for slot in slots:
                if hasattr(obj, slot):
                    patch_part_list(obj, slot + ".")


# --------------------------------------------------------------------------------------------------
# Drops: creatures, chests, Pearls
# --------------------------------------------------------------------------------------------------
def patch_pawn_def(obj: Any, cfg: dict[str, float]) -> None:
    """Creatures: raise the chance of rolling the pool that holds their guns and gear."""
    if obj is None:
        return
    try:
        pools = obj.DefaultItemPoolList
    except AttributeError:
        return
    mult = float(cfg["creature"])
    for i in range(len(pools)):
        pool = pools[i].ItemPool
        if _name(pool) in CREATURE_POOLS:
            edit(obj, f"DefaultItemPoolList[{i}].PoolProbability.BaseValueScaleConstant",
                 lambda v, m=mult: float(v) * m, "creature gear drop chance")
        patch_pool_bonus(pool, cfg)


def patch_pool_bonus(pool: Any, cfg: dict[str, float]) -> None:
    """Pearlescent and Eridian entries inside a pool. Only the entry that points at the Pearl
    pool is raised, never the non-Pearl filler inside it (the v2.0 mistake)."""
    if pool is None:
        return
    try:
        items = pool.BalancedItems
    except AttributeError:
        return
    pearl = float(cfg["pearl"])
    eridian = float(cfg["eridian"])
    for i in range(len(items)):
        it = items[i]
        sub = _name(it.ItmPoolDefinition)
        target = sub or _name(it.InvBalanceDefinition)
        if sub.startswith("dlc3_Pool_Pearlescent_"):
            edit(pool, f"BalancedItems[{i}].Probability.BaseValueScaleConstant",
                 lambda v, m=pearl: float(v) * m, "pearlescent weight")
        elif "Eridan" in target:
            edit(pool, f"BalancedItems[{i}].Probability.BaseValueScaleConstant",
                 lambda v, m=eridian: float(v) * m, "eridian weight")


def patch_known_pearl_pools(cfg: dict[str, float]) -> None:
    for path in PEARL_POOLS:
        try:
            pool = find_object("ItemPoolDefinition", path)
        except ValueError:
            continue
        patch_pool_bonus(pool, cfg)


def _gear_pool() -> Any:
    try:
        return find_object("ItemPoolDefinition", GEAR_POOL)
    except ValueError:
        _stats["chest gear pool (not loaded)"] += 1
        return None


def patch_chest_def(obj: Any, cfg: dict[str, float]) -> None:
    """Chests/crates: pick the 2-gun layout less often; turn spare ammo slots into gear."""
    if obj is None:
        return
    try:
        loot = obj.DefaultLoot
    except AttributeError:
        return
    mult = float(cfg["chest_2gun"])
    slots = int(cfg["chest_gear"])
    for i in range(len(loot)):
        att = loot[i].ItemAttachments
        for j in range(len(att)):  # Pearl entries in the pools this container rolls
            patch_pool_bonus(att[j].ItemPool, cfg)
        cname = str(loot[i].ConfigurationName)
        if "Superweapon_Eridan" in cname:
            edit(obj, f"DefaultLoot[{i}].Weight.BaseValueScaleConstant",
                 lambda v, m=float(cfg["eridian"]): float(v) * m, "eridian chest layout weight")
        if not cname.endswith(TWO_GUN_SUFFIX):
            continue
        edit(obj, f"DefaultLoot[{i}].Weight.BaseValueScaleConstant",
             lambda v, m=mult: float(v) * m, "chest 2-gun layout weight")
        for j in range(len(att)):
            point = str(att[j].AttachmentPointName)
            if point not in CHEST_GEAR_SLOTS:
                continue
            use_gear = CHEST_GEAR_SLOTS.index(point) < slots

            def target(v: Any, on: bool = use_gear) -> Any:
                if on and _name(v) == "Chest_Ammo":  # vanilla-ammo slots only
                    return _gear_pool() or v
                return v

            edit(obj, f"DefaultLoot[{i}].ItemAttachments[{j}].ItemPool", target,
                 "chest ammo slot -> gear")


def patch_pawns(cfg: dict[str, float]) -> None:
    for obj in find_all("AIPawnBalanceDefinition", exact=False):
        patch_pawn_def(obj, cfg)


def patch_chests(cfg: dict[str, float]) -> None:
    for obj in find_all("InteractiveObjectBalanceDefinition", exact=False):
        patch_chest_def(obj, cfg)


def patch_all_pools(cfg: dict[str, float]) -> None:
    """Pearl / Eridian entries in every loaded pool. Runs from apply_all (enable, option
    change, player spawn/respawn), never from per-kill hooks."""
    for obj in find_all("ItemPoolDefinition", exact=False):
        patch_pool_bonus(obj, cfg)


# ---- Bosses, named enemies, badasses: higher AwesomeLevel -------------------------------------
BOSS_POOL_HINTS = ("Creature_Boss_Items", "BossPool_", "Money_Boss")
# Real bosses with no boss marker in their data.
BOSS_NAMES = ("Pawn_Balance_Crawmerax", "Pawn_Balance_VaultBoss_Main", "Pawn_Balance_Knoxx",
              "Pawn_Balance_Kyros", "Pawn_Balance_Typhon", "Pawn_Balance_Ajax")
# Common enemies that carry a boss pool (checked against all 825 enemy definitions).
NOT_BOSS = ("Guardian_", "Pawn_Balance_Drifter", "Rakk_VaultBoss", "VaultBoss_LootDummy")
_boss_cache: dict[str, bool] = {}
# pawn path -> (its AwesomeLevel before the boost, its balance definition path). Lets the boost be
# re-applied idempotently; the definition path guards against a reused pawn name.
_boost_base: dict[str, tuple[int, str]] = {}


def is_boss_def(defn: Any) -> bool:
    if defn is None:
        return False
    try:
        key = defn._path_name()
    except Exception:  # noqa: BLE001
        return False
    if key in _boss_cache:
        return _boss_cache[key]
    leaf = key.split(".")[-1]
    hit = any(t in key for t in (".Named.", "Badass", "Champion")) or leaf in BOSS_NAMES
    if not hit and not any(t in leaf for t in NOT_BOSS):
        try:
            pools = defn.DefaultItemPoolList
            hit = any(any(h in _name(pools[i].ItemPool) for h in BOSS_POOL_HINTS)
                      for i in range(len(pools)))
        except AttributeError:
            hit = False
    _boss_cache[key] = hit
    return hit


def boost_pawn(pawn: Any, cfg: dict[str, float], extra: int = 0) -> None:
    """Set an enemy's AwesomeLevel to (its original value + boss bonus + extra).

    Called ONLY from the death hooks, right before the drop is rolled, when the enemy is fully
    set up. (3.0 also called it while an enemy was still being initialised, which could crash
    the game.) boss bonus applies to bosses, named enemies and badasses; extra is the Find Rare
    Items bonus. The original value is remembered per pawn, so the three death hooks never
    stack."""
    if pawn is None:
        return
    try:
        if _name(pawn.Class) != "WillowAIPawn":
            return  # never players, vehicles or anything else
        key = pawn._path_name()
        defn = pawn.BalanceDefinitionState.BalanceDefinition
        dpath = defn._path_name()
    except Exception:  # noqa: BLE001  (not a balanced pawn: nothing to do)
        return
    bonus = (int(cfg["boss_al"]) if is_boss_def(defn) else 0) + max(int(extra), 0)
    known = _boost_base.get(key)
    if known is not None and known[1] != dpath:
        known = None  # a different pawn now uses that name
    if bonus <= 0 and known is None:
        return
    try:
        cur = _get_al(pawn)
        if known is None:
            if len(_boost_base) > 20000:  # pawns from long sessions; safe to forget
                _boost_base.clear()
            known = _boost_base[key] = (cur, dpath)
        want = known[0] + bonus
        if cur != want:
            _set_al(pawn, want)
            _stats["enemy AwesomeLevel set"] += 1
    except Exception as ex:  # noqa: BLE001
        msg = f"AwesomeLevel boost: {type(ex).__name__}: {ex}"
        if msg not in _errors:
            _errors.append(msg)
            logging.error(f"{TAG} {msg}")


# ---- AwesomeLevel access ------------------------------------------------------------------
# Always through the AwesomeLevel property (a plain value on the actor), never through the
# native GetAwesomeLevel/SetAwesomeLevel functions. Calling a game function from Python runs
# through the engine's function dispatcher; doing that on a player template object (stored in a
# package, not a real pawn) crashed BL1E at the main menu. A property read or write is a memory
# access only and cannot reach the dispatcher.
def _get_al(obj: Any) -> int:
    return int(obj.AwesomeLevel)


def _set_al(obj: Any, value: int) -> None:
    obj.AwesomeLevel = int(value)


def _live_actor(obj: Any) -> bool:
    """A real actor in a loaded level, not a template or class default stored in a package."""
    try:
        return ":PersistentLevel." in obj._path_name() and not _name(obj).startswith("Default__")
    except Exception:  # noqa: BLE001
        return False


# ---- Find Rare Items: the players' bonus, applied to the loot source -------------------------
_fri_cache = {"t": 0.0, "v": 0}
_fri_seen: dict[str, int] = {}  # player pawn path -> that player's AwesomeLevel


FRI_ATTRIBUTE = "d_attributes.Balance.AwesomeLevel"


def player_find_rare(pawn: Any) -> int:
    """Find Rare Items from the player's equipped items (Lilith's Catalyst, Mordecai's Scavenger).

    BL1E player pawns have no AwesomeLevel of their own, which is why the class mod bonus does
    nothing in vanilla. The bonus lives in the equipped item's AttributeSlots: an active slot whose
    AttributeToModify is d_attributes.Balance.AwesomeLevel, worth ComputedModifierValue. Walks
    InvManager.ItemChain (equipped items, linked through Inventory) with property reads only."""
    total = 0.0
    item = pawn.InvManager.ItemChain if pawn.InvManager is not None else None
    for _ in range(32):  # equipped items only: a handful; the cap guards against a bad chain
        if item is None:
            break
        try:
            for slot in item.AttributeSlots:
                attr = slot.AttributeToModify
                if slot.bActivated and attr is not None and attr._path_name() == FRI_ATTRIBUTE:
                    total += float(slot.ComputedModifierValue)
        except Exception:  # noqa: BLE001  (not an attribute item)
            pass
        item = getattr(item, "Inventory", None)
    return max(int(round(total)), 0)


def note_player(who: Any) -> None:
    """Record the Find Rare Items value of a player (a pawn or a controller), if it is one.
    Reads one value from one object; never scans and never writes to the player."""
    if who is None:
        return
    try:
        pawn = who
        if _name(who.Class) != "WillowPlayerPawn":
            pawn = getattr(who, "Pawn", None)
        if pawn is None or _name(pawn.Class) != "WillowPlayerPawn" or not _live_actor(pawn):
            return
        _fri_seen[pawn._path_name()] = player_find_rare(pawn)
        _fri_cache.update(t=time.time(), v=max(_fri_seen.values()))
    except Exception:  # noqa: BLE001
        return


def find_rare_bonus() -> int:
    """The players' Find Rare Items bonus, as last measured by refresh_find_rare_bonus().
    Hooks only read this cached value; they never scan objects themselves."""
    if not opt_fri.value:
        return 0
    return int(_fri_cache["v"])


def refresh_find_rare_bonus() -> None:
    """Highest Find Rare Items value among the players' equipped items.
    Runs only from full passes (player spawn, option change, enable), never from loot code."""
    now = time.time()
    seen: dict[str, int] = {}
    try:
        for pp in find_all("WillowPlayerPawn", exact=False):
            try:
                if not _live_actor(pp):
                    continue
                seen[pp._path_name()] = player_find_rare(pp)
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        seen = {}
    _fri_seen.clear()
    _fri_seen.update(seen)
    _fri_cache.update(t=now, v=max(seen.values(), default=0))


# container path -> (AwesomeLevel before the bonus, its InteractiveObjectDefinition path)
_chest_base: dict[str, tuple[int, str]] = {}


def boost_container(obj: Any, extra: int) -> None:
    """Set a loot container's AwesomeLevel to (its original value + the Find Rare Items bonus).

    Only plain WillowInteractiveObject containers: vending machines, New-U stations and props
    are subclasses and are skipped. When the bonus is gone (class mod removed, option off) the
    container goes back to its original value the next time it is used."""
    if obj is None:
        return
    try:
        if _name(obj.Class) != "WillowInteractiveObject":
            return
        key = obj._path_name()
        dpath = obj.InteractiveObjectDefinition._path_name() \
            if obj.InteractiveObjectDefinition is not None else ""
    except Exception:  # noqa: BLE001
        return
    known = _chest_base.get(key)
    if known is not None and known[1] != dpath:
        known = None
    if extra <= 0 and known is None:
        return
    try:
        cur = _get_al(obj)
        if known is None:
            if len(_chest_base) > 20000:
                _chest_base.clear()
            known = _chest_base[key] = (cur, dpath)
        want = known[0] + max(int(extra), 0)
        if cur != want:
            _set_al(obj, want)
            _stats["container AwesomeLevel set"] += 1
    except Exception as ex:  # noqa: BLE001
        msg = f"container boost: {type(ex).__name__}: {ex}"
        if msg not in _errors:
            _errors.append(msg)
            logging.error(f"{TAG} {msg}")


# ---- Loot matches your level ----------------------------------------------------------------
# Guns, gear, Eridians, artifacts, uniques, Pearls, Gearbox/BSG, retail and reward guns, custom
# shields. Not ammo, cash, health, enemy-only stock weapons/shields/grenades, vehicle/turret
# weapons, Roland's turret, storage deck upgrades, bank or skill items, or the level-1 starter
# pistols. Enemy-carried guns share grades with dropped guns, which is why this is opt-in.
LEVEL_PREFIXES = ("ItemGrade_Weapon_", "ItemGrade_Gear_", "ItemGrade_Eridan_",
                  "ItemGrade_Elemental_", "CustomWeap_", "CustomItem_")


def level_eligible(obj: Any) -> bool:
    leaf = _name(obj)
    if not leaf.startswith(LEVEL_PREFIXES):
        return False
    low = leaf.lower()
    if "starter" in low or "sdu" in low or "ammo" in low:
        return False
    if leaf.endswith("_Stock") or "FireGrenadeForPsychos" in leaf or "Scorpio" in leaf:
        return False  # enemy-only equipment and Roland's turret
    try:
        path = obj._path_name()
    except Exception:  # noqa: BLE001
        return False
    return "DELETE" not in path and "Weapons_Stock" not in path


def patch_grades(on: bool) -> None:
    for obj in find_all("InventoryBalanceDefinition", exact=False):
        if level_eligible(obj):
            edit(obj, "bMatchLootToPlayerLevel", lambda v, o=on: True if o else v,
                 "item level: your level" if on else "item level: vanilla (option off)")


def _guard(what: str, fn: Callable[[], Any]) -> None:
    try:
        fn()
    except Exception as ex:  # noqa: BLE001
        msg = f"{what}: {type(ex).__name__}: {ex}"
        if msg not in _errors:
            _errors.append(msg)
            logging.error(f"{TAG} {msg}")


def apply_all(reason: str, strength: str | None = None, level: bool | None = None) -> None:
    """Full pass over everything loaded. Used on enable, option change, player spawn and
    respawn. strength / level pass a new option value (callbacks run before it is stored)."""
    if not _enabled:
        return
    cfg = current_cfg(strength)
    level_on = opt_level.value if level is None else level
    t0 = time.perf_counter()
    _stats.clear()
    _guard("weight copies", lambda: ensure_lr_defs(cfg))
    _guard("part lists", patch_part_lists)
    _guard("creatures", lambda: patch_pawns(cfg))
    _guard("chests", lambda: patch_chests(cfg))
    _guard("pearls", lambda: patch_known_pearl_pools(cfg))
    _guard("pools", lambda: patch_all_pools(cfg))
    _guard("item levels", lambda: patch_grades(level_on))
    _guard("find rare items", refresh_find_rare_bonus)
    _last_apply.update(reason=reason, time=time.time(), ms=(time.perf_counter() - t0) * 1000)


# There is deliberately no render or timer tick. BL1E draws its loading screen on a separate
# thread, so a PostRender hook can run while the game is still loading objects; scanning or
# editing objects there crashed the game while loading (3.0.1). Full passes run only from
# player spawn (after every map load), option changes and enable/disable, all on the game
# thread with no loading in progress.


# --------------------------------------------------------------------------------------------------
# Hooks. Loot is decided at spawn time (chest contents while the container is created, enemy
# pool items when the pawn is initialised) and again at death, so each hook patches the exact
# definition about to be used, before the game reads it. Spawn hooks only edit definition data;
# they never touch the actor being created and never scan objects.
#
# Checked against WillowGame.u / Engine.u: every hooked function below is a script function
# (always hookable), except SetupInteractiveObjectLoot, which is native and has no script
# callers, so it is kept only as a harmless extra. CreateInteractiveObject is the real chest hook.
# --------------------------------------------------------------------------------------------------
@hook("WillowGame.WillowPlayerController:SpawningProcessComplete", Type.POST)
def on_spawn(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    apply_all("player spawn")


def _chest(defn: Any, what: str) -> None:
    if _enabled and defn is not None:
        cfg = current_cfg()
        _guard(what, lambda: patch_chest_def(defn, cfg))


@hook("WillowGame.PopulationFactoryInteractiveObject:CreateInteractiveObject", Type.PRE)
def on_chest_create(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _chest(obj.ObjectBalanceDefinition, "chest create")


@hook("WillowGame.InteractiveObjectBalanceDefinition:SetupInteractiveObjectLoot", Type.PRE)
def on_chest_setup(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _chest(obj, "chest setup")


@hook("Engine.Pawn:InitializeBalanceDefinitionState", Type.PRE)
def on_pawn_balance(_obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _enabled:
        cfg = current_cfg()
        _guard("pawn setup", lambda: patch_pawn_def(args.BalanceDefinition, cfg))


@hook("WillowGame.WillowInteractiveObject:UsedBy", Type.PRE)
def on_container_used(obj: UObject, args: WrappedStruct, _ret: Any,
                      _func: BoundFunction) -> None:
    if _enabled:
        note_player(_arg(args, "User"))
        boost_container(obj, find_rare_bonus())


@hook("WillowGame.PopulationFactoryBalancedAIPawn:SetupBalancedPopulationActor", Type.PRE)
def on_pawn_factory(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _enabled:
        cfg = current_cfg()
        _guard("pawn factory", lambda: patch_pawn_def(obj.PawnBalanceDefinition, cfg))


def _death(pawn: Any) -> None:
    if not _enabled or pawn is None:
        return
    cfg = current_cfg()

    def run() -> None:
        boost_pawn(pawn, cfg, find_rare_bonus())
        state = getattr(pawn, "BalanceDefinitionState", None)  # players and vehicles have none
        defn = getattr(state, "BalanceDefinition", None) if state is not None else None
        if defn is not None:
            patch_pawn_def(defn, cfg)
        # Boss loot (e.g. Crawmerax) comes from map scripts: the six Pearl pools are looked up
        # by name (cheap, no full scan).
        patch_known_pearl_pools(cfg)

    _guard("death", run)


# WillowAIPawn.Died runs before it reaches Pawn.Died, and AddInventoryOnDeath is where death
# items are added, so all three are hooked (no-stacking makes repeats cheap).
def _arg(args: Any, name: str) -> Any:
    try:
        return getattr(args, name)
    except Exception:  # noqa: BLE001
        return None


@hook("WillowGame.WillowAIPawn:Died", Type.PRE)
def on_died_ai(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _enabled:
        note_player(_arg(args, "Killer"))
    _death(obj)


@hook("WillowGame.WillowPawn:AddInventoryOnDeath", Type.PRE)
def on_death_items(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    _death(obj)


@hook("Engine.Pawn:Died", Type.PRE)
def on_died(obj: UObject, args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    if _enabled:
        note_player(_arg(args, "Killer"))
    _death(obj)


# --------------------------------------------------------------------------------------------------
# Drop tracker (real drops while you play)
# --------------------------------------------------------------------------------------------------
_drops: Counter[str] = Counter()
_drop_start = time.time()


def _kind(inv: UObject) -> str:
    # BL1E classes (WillowGame.u): guns are WillowWeapon; shields, grenade mods, class mods and
    # artifacts are all WillowEquipAbleItem; health/ammo/cash are WillowUsableItem (ignored).
    cls = _name(inv.Class) if inv is not None else ""
    if cls == "WillowWeapon":
        return "Weapon"
    if cls == "WillowEquipAbleItem":
        return "Gear"
    return ""


@hook("WillowGame.WillowPickup:InitializeFromInventory", Type.POST)
def on_pickup(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    try:
        kind = _kind(obj.Inventory)
        if not kind:
            return
        _drops[f"{kind}:{tier_of(int(obj.InventoryRarityLevel))}"] += 1
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------------------------------
# Console commands (registered outside build_mod so they also work with the mod off)
# --------------------------------------------------------------------------------------------------
def _write_report(name: str, lines: list[str]) -> Path | None:
    for line in lines:
        print(line)
    try:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        path = REPORT_DIR / f"{name}_{stamp}.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{TAG} saved {path}")
        return path
    except OSError as ex:
        print(f"{TAG} could not save report: {ex}")
        return None


def _mode_line() -> str:
    return f"mod {'ON' if _enabled else 'OFF'} | strength {opt_strength.value}"


@command("lr_status", description="Show the loot values the game is using right now.")
def cmd_status(_args: Any) -> None:
    if _enabled:
        apply_all("lr_status")
    lines = [f"{TAG} status: {_mode_line()}",
             f"last full pass: {_last_apply['reason']} ({_last_apply['ms']:.1f} ms)"]
    for tier, path in WEIGHT_DEFS.items():
        try:
            f = find_object("AttributeInitializationDefinition", path).ValueFormula
            line = (f"  tier {tier}: shared weight (vanilla) multiplier "
                    f"{f.Multiplier.BaseValueConstant:g} offset {f.Offset.BaseValueConstant:g}")
            if tier in _lr_defs:
                g = _lr_defs[tier].ValueFormula
                line += (f" | mod copy multiplier {g.Multiplier.BaseValueConstant:g} offset "
                         f"{g.Offset.BaseValueConstant:g}")
            lines.append(line)
        except Exception as ex:  # noqa: BLE001
            lines.append(f"  tier {tier}: unreadable ({ex})")
    lines.append("edits this pass:")
    for k, v in sorted(_stats.items()):
        lines.append(f"  {v:5d}  {k}")
    lines.append(f"vanilla values remembered: {len(_vanilla)}")
    lines.append("errors: " + ("none" if not _errors else ""))
    lines.extend(f"  {e}" for e in _errors)
    _write_report("status", lines)


@command("lr_stats", description="Real drops seen since load/reset, by rarity. 'lr_stats reset' clears.")
def cmd_stats(args: Any) -> None:
    global _drop_start
    if args.action == "reset":
        _drops.clear()
        _drop_start = time.time()
        print(f"{TAG} drop counter reset.")
        return
    mins = (time.time() - _drop_start) / 60
    lines = [f"{TAG} drops seen in {mins:.0f} min: {_mode_line()}"]
    for kind in ("Weapon", "Gear"):
        row = {name: _drops[f"{kind}:{name}"] for name, _, _ in TIERS}
        total = sum(row.values())
        lines.append(f"  {kind}s: {total}  " + " | ".join(
            f"{k} {v} ({100 * v / total:.0f}%)" if total else f"{k} 0" for k, v in row.items()))
    lines.append("  (items you drop yourself are counted too)")
    _write_report("stats", lines)


cmd_stats.add_argument("action", nargs="?", default="", choices=["", "reset"])


def _probe_awesome(obj: Any, label: str, lines: list[str]) -> bool:
    """Read AwesomeLevel, raise it by 1, read it back, restore it. Returns True if all agree."""
    try:
        before = _get_al(obj)
        _set_al(obj, before + 1)
        after = _get_al(obj)
        _set_al(obj, before)
        restored = _get_al(obj)
        ok = after == before + 1 and restored == before
        lines.append(f"  {label}: {before} -> {after} -> {restored}  {'OK' if ok else 'MISMATCH'}")
        return ok
    except Exception as ex:  # noqa: BLE001
        lines.append(f"  {label}: ERROR {type(ex).__name__}: {ex}")
        return False


@command("lr_selftest", description="Checks the game calls this mod relies on, on live enemies and "
                                   "containers near you. Changes nothing permanently.")
def cmd_selftest(_args: Any) -> None:
    pc = get_pc()
    if pc is None or pc.Pawn is None:
        print(f"{TAG} load into the game world first.")
        return
    lines = [f"{TAG} self-test: {_mode_line()}"]
    results: list[bool] = []
    lines.append("Enemy loot level (used when an enemy dies):")
    n = 0
    for pawn in find_all("WillowAIPawn", exact=False):
        if n >= 5 or not _live_actor(pawn) or _name(pawn.Class) != "WillowAIPawn":
            continue
        try:
            defn = pawn.BalanceDefinitionState.BalanceDefinition
        except Exception:  # noqa: BLE001
            continue
        if defn is None:
            continue
        results.append(_probe_awesome(pawn, f"{_name(defn)}{' (boss/badass)' if is_boss_def(defn) else ''}", lines))
        n += 1
    if n == 0:
        lines.append("  no enemies loaded nearby; walk toward some and run lr_selftest again")
    lines.append("Container loot level (used when you open a container):")
    n = 0
    for obj in find_all("WillowInteractiveObject", exact=False):
        if n >= 5 or not _live_actor(obj) or _name(obj.Class) != "WillowInteractiveObject":
            continue
        results.append(_probe_awesome(obj, _name(obj.InteractiveObjectDefinition) or _name(obj), lines))
        n += 1
    if n == 0:
        lines.append("  no containers loaded nearby")
    try:
        refresh_find_rare_bonus()
        lines.append(f"Your Find Rare Items bonus: {int(_fri_cache['v'])} "
                     f"(0 means no Find Rare Items class mod is equipped)")
    except Exception as ex:  # noqa: BLE001
        lines.append(f"Find Rare Items bonus: ERROR {type(ex).__name__}: {ex}")
    lines.append(f"Result: {'PASS' if results and all(results) else ('no live targets' if not results else 'FAIL')}"
                 f" ({sum(results)}/{len(results)} checks OK)")
    _write_report("selftest", lines)


# --------------------------------------------------------------------------------------------------
# Enable / disable
# --------------------------------------------------------------------------------------------------
def _in_world() -> bool:
    try:
        pc = get_pc()
        return pc is not None and pc.Pawn is not None
    except Exception:  # noqa: BLE001
        return False


def on_enable() -> None:
    """At game launch the SDK enables saved mods from its own startup thread, before the main
    menu; no object work is done then, and the first player spawn applies everything on the game
    thread. Enabling from the MODS menu while in the world applies straight away."""
    global _enabled, _shutting_down
    _enabled = True
    _shutting_down = False
    if _in_world():
        try:
            apply_all("enabled")
        except Exception as ex:  # noqa: BLE001
            logging.error(f"{TAG} apply on enable failed: {ex}")
    logging.info(f"{TAG} enabled ({opt_strength.value})")


def unboost_all() -> int:
    """Put live enemies and containers back to their original AwesomeLevel."""
    n = 0
    try:
        for pawn in find_all("WillowAIPawn", exact=False):
            try:
                known = _boost_base.get(pawn._path_name())
                if known is None:
                    continue
                base, dpath = known
                if pawn.BalanceDefinitionState.BalanceDefinition._path_name() != dpath:
                    continue  # a different pawn now uses that name
                if _get_al(pawn) != base:
                    _set_al(pawn, base)
                    n += 1
            except Exception:  # noqa: BLE001
                continue
    except Exception as ex:  # noqa: BLE001
        logging.warning(f"{TAG} could not restore enemy AwesomeLevel: {ex}")
    try:
        for obj in find_all("WillowInteractiveObject", exact=False):
            try:
                known = _chest_base.get(obj._path_name())
                if known is not None and _get_al(obj) != known[0]:
                    _set_al(obj, known[0])
                    n += 1
            except Exception:  # noqa: BLE001
                continue
    except Exception as ex:  # noqa: BLE001
        logging.warning(f"{TAG} could not restore container AwesomeLevel: {ex}")
    _boost_base.clear()
    _chest_base.clear()
    return n


def release_lr_defs() -> None:
    """After restore_all() nothing references the weight copies; drop their GC root flag so the
    game can free them normally, and forget them (a re-enable finds or rebuilds them)."""
    for lr in list(_lr_defs.values()):
        try:
            lr.ObjectFlags &= ~KEEP_ALIVE
        except Exception:  # noqa: BLE001
            pass
    _lr_defs.clear()
    _first_tier_slot.clear()


def on_disable() -> None:
    global _enabled
    _enabled = False
    unboost_all()
    n = restore_all()
    release_lr_defs()
    logging.info(f"{TAG} disabled, restored {n} vanilla values")


# Shutdown: point every part list back at the vanilla weights before the engine tears down its
# objects, so nothing in the game data still references the mod's Transient copies while they
# are being destroyed (an exit-time GPF was seen with the copies still linked).
_shutting_down = False


def _exit_marker(text: str) -> None:
    """A small file written and flushed to disk at exit (the SDK log may not flush in time), so a
    crash report shows whether the mod's exit cleanup ran."""
    try:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        with open(REPORT_DIR / "last_exit.txt", "w", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
            fh.flush()
            os.fsync(fh.fileno())
    except Exception:  # noqa: BLE001
        pass


@hook("Engine.GameInfo:PreExit", Type.PRE)
def on_pre_exit(_obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    global _enabled, _shutting_down
    if _shutting_down:
        return
    _shutting_down = True
    _enabled = False  # every hook and pass is a no-op from here on
    try:
        n = restore_all() if _vanilla else 0
        release_lr_defs()
        _exit_marker(f"exit cleanup done: restored {n} vanilla values, weight copies released")
    except Exception as ex:  # noqa: BLE001
        _exit_marker(f"exit cleanup failed: {type(ex).__name__}: {ex}")



class LootRebalancedMod(Mod):
    """Shows the active strength in the mod menu's status line, e.g. "Enabled - Moderate"."""

    def get_status(self) -> str:
        status = super().get_status()
        if self.is_enabled:
            status += f" - {opt_strength.value}"
        return status


build_mod(
    cls=LootRebalancedMod,
    options=[opt_strength, opt_level, opt_fri],
    hooks=[on_spawn, on_chest_create, on_chest_setup, on_pawn_balance,
           on_pawn_factory, on_container_used, on_died_ai, on_death_items, on_died, on_pickup,
           on_pre_exit],
    commands=[],  # an explicit empty list stops mods_base auto-adding (and disabling) them
    on_enable=on_enable,
    on_disable=on_disable,
)

for _cmd in (cmd_status, cmd_stats, cmd_selftest):
    _cmd.enable()
