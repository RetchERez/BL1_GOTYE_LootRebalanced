"""Offline tests for Loot Rebalanced v3: mock unrealsdk/mods_base, exercise the rules on fake
game objects.

Covers: shared weights stay vanilla; part lists (default + manufacturer entries) are pointed at
the mod's copies and back; copies carry vanilla formula + offset; no stacking on repeats;
preset switching; restore on disable (including duplicate copies); map reload (fresh
objects); creatures/chests/pearls rules; hooks for streamed-in objects; commands registered
outside the mod; both struct-reference and struct-copy behaviours.
"""
import copy
import importlib.util
import sys
import types
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "LootRebalanced" / "__init__.py"
COPY_SEMANTICS = False
WORLD: dict = {}          # (class, path) -> [objects]  (a list: duplicates allowed)
ENABLED_CMDS: list = []


class Obj:
    def __init__(self, name="", cls="", path="", **fields):
        object.__setattr__(self, "_f", dict(fields))
        object.__setattr__(self, "Name", name)
        object.__setattr__(self, "_cls", cls)
        object.__setattr__(self, "_path", path)
        object.__setattr__(self, "_uobj", False)

    @property
    def Class(self):
        return types.SimpleNamespace(Name=self._cls)

    def _path_name(self):
        return self._path

    def __getattr__(self, k):
        if k.startswith("__") or k in ("_f",):
            raise AttributeError(k)
        try:
            v = self._f[k]
        except KeyError:
            raise AttributeError(k) from None
        if COPY_SEMANTICS and isinstance(v, (Obj, list)) and not getattr(v, "_uobj", False):
            return copy.deepcopy(v)
        return v

    def __setattr__(self, k, v):
        self._f[k] = v

    def __deepcopy__(self, memo):
        if self._uobj:
            return self
        n = Obj(self.Name, self._cls, self._path)
        object.__setattr__(n, "_f", copy.deepcopy(self._f, memo))
        return n


def uobj(name, cls, path, **f):
    o = Obj(name, cls, path, ObjectFlags=0, **f)
    object.__setattr__(o, "_uobj", True)
    WORLD.setdefault((cls, path), []).append(o)
    return o


def S(**f):
    return Obj("", "", "", **f)


def aid(bvc=0.0, bvsc=1.0, ini=None, bva=None):
    return S(BaseValueConstant=bvc, BaseValueScaleConstant=bvsc, InitializationDefinition=ini,
             BaseValueAttribute=bva)


TIERS = {3: ("Uncommoner", 1.0, 5.0), 4: ("Rare", 1.5, 0.0), 5: ("VeryRare", 0.5, 0.0),
         6: ("Legendary", 0.2, 0.0)}


def W(t):
    n = TIERS[t][0]
    return WORLD[("AttributeInitializationDefinition", f"gd_Balance.Weighting.Weight_Awesome_{t}_{n}")][0]


def build_world():
    WORLD.clear()
    for t, (n, mult, off) in TIERS.items():
        uobj(f"Weight_Awesome_{t}_{n}", "AttributeInitializationDefinition",
             f"gd_Balance.Weighting.Weight_Awesome_{t}_{n}",
             ValueFormula=S(bEnabled=1, Multiplier=aid(mult), Level=aid(0, bva="AL"),
                            Power=aid(1.0), Offset=aid(off)))
    a0 = uobj("Weight_Awesome_0_VeryCommon", "AttributeInitializationDefinition",
              "gd_Balance.Weighting.Weight_Awesome_0_VeryCommon",
              ValueFormula=S(bEnabled=1, Multiplier=aid(1), Level=aid(), Power=aid(), Offset=aid(100)))
    tediore = uobj("tediore", "ManufacturerDefinition", "gd_manufacturers.Manufacturers.tediore")
    plist = uobj("Body_PartList", "WeaponPartListDefinition", "gd_weap_repeater_pistol.Body.Body_PartList",
                 WeightedParts=[
                     S(Part=None, Manufacturers=[S(Manufacturer=None, DefaultWeight=aid(100))],
                       DefaultWeight=aid(ini=a0)),
                     S(Part=None, Manufacturers=[S(Manufacturer=None, DefaultWeight=aid(100))],
                       DefaultWeight=aid(ini=W(4))),
                     S(Part=None, Manufacturers=[S(Manufacturer=tediore, DefaultWeight=aid(ini=W(6)))],
                       DefaultWeight=aid()),
                 ])
    ilist = uobj("Shield_Parts", "ItemPartListDefinition", "gd_shields.Parts.Alpha",
                 WeightedParts=[S(Part=None, Manufacturers=[], DefaultWeight=aid(ini=W(5)))])
    small = uobj("Creature_Small_Items", "ItemPoolDefinition", "gd_itempools.Creatures.Creature_Small_Items",
                 BalancedItems=[])
    scav = uobj("ScavengerSkillPool", "ItemPoolDefinition", "gd_itempools.SkillPools.ScavengerSkillPool",
                BalancedItems=[])
    uobj("A_Pool_Gear", "ItemPoolDefinition", "gd_itempools.GeneralItemPools.A_Pool_Gear", BalancedItems=[])
    ammo = uobj("Chest_Ammo", "ItemPoolDefinition", "gd_itempools.Treasure_ChestPools.Chest_Ammo",
                BalancedItems=[])
    guns = uobj("Chest_Weapons_LongGuns", "ItemPoolDefinition", "x.Chest_Weapons_LongGuns", BalancedItems=[])
    pearl = uobj("dlc3_Pool_Pearlescent_AllWeapons", "ItemPoolDefinition", "dlc3_gd_itempools.Pearl",
                 BalancedItems=[])
    filler = uobj("ItemGrade_Weapon_RepeaterPistol", "InventoryBalanceDefinition", "g.Rep",
                  bMatchLootToPlayerLevel=False)
    # grades that must NOT get level matching, and the Golden Key one that already has it
    uobj("ItemGrade_Ammo_SMG", "InventoryBalanceDefinition", "g.Ammo.ItemGrade_Ammo_SMG",
         bMatchLootToPlayerLevel=False)
    uobj("ItemGrade_Stock_SMG", "InventoryBalanceDefinition", "g.Weapons_Stock.ItemGrade_Stock_SMG",
         bMatchLootToPlayerLevel=False)
    uobj("CustomWeap_repeater_starter_fast", "InventoryBalanceDefinition", "g.Custom_Starters.S",
         bMatchLootToPlayerLevel=False)
    uobj("ItemGrade_Weapon_RepeaterPistol_GoldenChest", "InventoryBalanceDefinition", "g.Gold",
         bMatchLootToPlayerLevel=True)
    uobj("ItemGrade_Gear_Shield_Stock", "InventoryBalanceDefinition", "g.Gear.ItemGrade_Gear_Shield_Stock",
         bMatchLootToPlayerLevel=False)
    uobj("CustomWeap_CombatRifle_TedioreAvenger", "InventoryBalanceDefinition", "g.Pearl.Avenger",
         bMatchLootToPlayerLevel=False)
    pearl._f["BalancedItems"] = [S(ItmPoolDefinition=None, InvBalanceDefinition=filler, Probability=aid(0, 0.1))]
    craw = uobj("Chest_Weapons_All_enhancePool_Weapons_All_plus_BSG_Crawmerax", "ItemPoolDefinition",
                "dlc3_gd_itempools.Treasure_ChestPools.Chest_Weapons_All_enhancePool_Weapons_All_plus_BSG_Crawmerax",
                BalancedItems=[S(ItmPoolDefinition=None, InvBalanceDefinition=filler, Probability=aid(1, 1)),
                               S(ItmPoolDefinition=pearl, InvBalanceDefinition=None, Probability=aid(0, 0.2))])
    money = uobj("A_Pool_Money_1or2", "ItemPoolDefinition", "gd_itempools.AmmoAndResourcePools.A_Pool_Money_1or2",
                 BalancedItems=[S(ItmPoolDefinition=None, InvBalanceDefinition=filler,
                                  Probability=aid(ini=W(4)))])
    pup = uobj("Pawn_Balance_Skag_Pup", "AIPawnBalanceDefinition", "gd.Skags.Pup",
               DefaultItemPoolList=[S(ItemPool=scav, PoolProbability=aid(0, 0.2)),
                                    S(ItemPool=small, PoolProbability=aid(0, 0.1))])
    att = [S(ItemPool=guns, AttachmentPointName="gun1", PoolProbability=aid(1, 1)),
           S(ItemPool=guns, AttachmentPointName="gun2", PoolProbability=aid(1, 1))]
    att += [S(ItemPool=ammo, AttachmentPointName=f"ammo{k}", PoolProbability=aid(1, 1)) for k in range(1, 5)]
    chest = uobj("ObjectGrade_TreasureChest", "InteractiveObjectBalanceDefinition", "gd.Chest",
                 DefaultLoot=[S(ConfigurationName="TreasureChest_2guns", Weight=aid(0, 1.0), ItemAttachments=att),
                              S(ConfigurationName="Chest_4pistols", Weight=aid(0, 1.0), ItemAttachments=[]),
                              S(ConfigurationName="Chest_Superweapon_Shotgun", Weight=aid(ini=W(3)),
                                ItemAttachments=[])])
    erg = uobj("ItemGrade_Eridan_SMG_Blaster", "InventoryBalanceDefinition", "g.Erid",
               bMatchLootToPlayerLevel=False)
    lance = uobj("Engineer_Weapons", "ItemPoolDefinition", "gd_itempools.CrimsonLance.Engineer_Weapons",
                 BalancedItems=[S(ItmPoolDefinition=None, InvBalanceDefinition=filler, Probability=aid(1, 1)),
                                S(ItmPoolDefinition=None, InvBalanceDefinition=erg, Probability=aid(1, 0.5))])
    chest._f["DefaultLoot"].append(S(ConfigurationName="Chest_Superweapon_Eridan", Weight=aid(ini=W(5)),
                                     ItemAttachments=[]))
    coll = uobj("PartCollection_CombatRifle_TedioreAvenger", "WeaponPartListCollectionDefinition",
                "dlc3_gd_customweapons.Pearlescent_PartCollections.PartCollection_CombatRifle_TedioreAvenger",
                MaterialPartData=S(bEnabled=1, WeightedParts=[
                    S(Part=None, Manufacturers=[S(Manufacturer=tediore, DefaultWeight=aid(ini=W(4)))],
                      DefaultWeight=aid())]),
                BodyPartData=S(bEnabled=1, WeightedParts=[S(Part=None, Manufacturers=[],
                                                            DefaultWeight=aid(ini=W(6)))]))
    return dict(plist=plist, ilist=ilist, pup=pup, chest=chest, craw=craw, pearl=pearl, money=money,
                lance=lance, coll=coll)


def install_mocks():
    unrealsdk = types.ModuleType("unrealsdk")

    def find_object(cls, path):
        if (cls, path) in WORLD:
            return WORLD[(cls, path)][0]
        raise ValueError(path)

    def find_all(cls, exact=True):
        return [o for (c, _), objs in list(WORLD.items()) if c == cls for o in objs]

    def construct_object(cls, outer, name="None", flags=0, template_obj=None):
        o = uobj(name, cls, f"{outer._path_name()}.{name}")
        if template_obj is not None:
            for k, v in template_obj._f.items():
                if k != "ObjectFlags":
                    o._f[k] = copy.deepcopy(v)
        return o

    unrealsdk.find_object, unrealsdk.find_all = find_object, find_all
    unrealsdk.construct_object = construct_object
    unrealsdk.find_class = lambda n: None
    unrealsdk.logging = types.SimpleNamespace(info=print, warning=print, error=print)
    hooks = types.ModuleType("unrealsdk.hooks")
    hooks.Type = types.SimpleNamespace(PRE="PRE", POST="POST")
    unreal = types.ModuleType("unrealsdk.unreal")
    unreal.BoundFunction = unreal.UObject = unreal.WrappedStruct = object
    sys.modules.update({"unrealsdk": unrealsdk, "unrealsdk.hooks": hooks, "unrealsdk.unreal": unreal})

    mb = types.ModuleType("mods_base")
    mb.SETTINGS_DIR = str(Path(__file__).parent / "_settings")
    transient = Obj("Transient", "Package", "Transient")
    object.__setattr__(transient, "_uobj", True)
    mb.ENGINE = types.SimpleNamespace(Outer=transient)

    class Opt:
        def __init__(self, ident, value, *a, **k):
            self.identifier, self.value = ident, value

    class Cmd:
        def __init__(self, fn):
            self.fn = fn

        def add_argument(self, *a, **k):
            pass

        def enable(self):
            ENABLED_CMDS.append(self.fn.__name__)

    class Mod:
        is_enabled = True

        def get_status(self):
            return "<font color='#00ff00'>Enabled</font>" if self.is_enabled else \
                "<font color='#ff0000'>Disabled</font>"

    mb.Mod = Mod
    mb.BoolOption = mb.SpinnerOption = Opt
    mb.build_mod = lambda **k: mb.__dict__.setdefault("BUILD_ARGS", k)
    mb.command = lambda *a, **k: (lambda fn: Cmd(fn))
    mb.hook = lambda *a, **k: (lambda fn: fn)
    mb.get_pc = lambda: None
    sys.modules["mods_base"] = mb
    return mb


def load_mod():
    mb = install_mocks()
    spec = importlib.util.spec_from_file_location("LootRebalanced", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, mb


def ini_name(entry):
    return entry.DefaultWeight.InitializationDefinition.Name


def check(mod, w, expect, enabled=True):
    # shared weights never change
    assert W(4).ValueFormula.Offset.BaseValueConstant == 0.0
    assert W(3).ValueFormula.Offset.BaseValueConstant == 5.0
    assert w["money"].BalancedItems[0].Probability.InitializationDefinition is W(4), "money pool must stay vanilla"
    assert w["chest"].DefaultLoot[2].Weight.InitializationDefinition is W(3), "chest layout weight must stay vanilla"
    wp = w["plist"].WeightedParts
    assert ini_name(wp[0]) == "Weight_Awesome_0_VeryCommon", "tier 0 untouched"
    pre = "LR_" if enabled else ""
    assert ini_name(wp[1]) == pre + "Weight_Awesome_4_Rare", ini_name(wp[1])
    assert wp[2].Manufacturers[0].DefaultWeight.InitializationDefinition.Name == pre + "Weight_Awesome_6_Legendary"
    assert ini_name(w["ilist"].WeightedParts[0]) == pre + "Weight_Awesome_5_VeryRare"
    c = w["coll"]
    assert c.MaterialPartData.WeightedParts[0].Manufacturers[0].DefaultWeight.InitializationDefinition.Name \
        == pre + "Weight_Awesome_4_Rare", "collection material part"
    assert ini_name(c.BodyPartData.WeightedParts[0]) == pre + "Weight_Awesome_6_Legendary"
    if enabled:
        lr4 = wp[1].DefaultWeight.InitializationDefinition
        assert abs(lr4.ValueFormula.Offset.BaseValueConstant - expect["off4"]) < 1e-6
        assert lr4.ValueFormula.Multiplier.BaseValueConstant == 1.5
        lr3 = mod._lr_defs[3]
        assert abs(lr3.ValueFormula.Offset.BaseValueConstant - (5 + expect["off3"])) < 1e-6
        assert lr3.ObjectFlags & 0x4000
    pup = w["pup"]
    assert abs(pup.DefaultItemPoolList[1].PoolProbability.BaseValueScaleConstant - 0.1 * expect["creature"]) < 1e-6
    assert pup.DefaultItemPoolList[0].PoolProbability.BaseValueScaleConstant == 0.2
    ch = w["chest"]
    assert abs(ch.DefaultLoot[0].Weight.BaseValueScaleConstant - expect["chest_2gun"]) < 1e-6
    pools = [a.ItemPool.Name for a in ch.DefaultLoot[0].ItemAttachments]
    assert pools.count("A_Pool_Gear") == expect["chest_gear"], pools
    if expect["chest_gear"]:
        assert pools[5] == "A_Pool_Gear"
    assert abs(w["craw"].BalancedItems[1].Probability.BaseValueScaleConstant - 0.2 * expect["pearl"]) < 1e-6
    assert w["craw"].BalancedItems[0].Probability.BaseValueScaleConstant == 1.0
    assert w["pearl"].BalancedItems[0].Probability.BaseValueScaleConstant == 0.1
    g = lambda path: WORLD[("InventoryBalanceDefinition", path)][0].bMatchLootToPlayerLevel
    lvl = enabled and expect.get("level", mod.opt_level.value)
    assert g("g.Rep") is lvl and g("g.Erid") is lvl and g("g.Pearl.Avenger") is lvl, "eligible grades"
    assert g("g.Ammo.ItemGrade_Ammo_SMG") is False and g("g.Weapons_Stock.ItemGrade_Stock_SMG") is False
    assert g("g.Custom_Starters.S") is False, "starter pistols keep level 1"
    assert g("g.Gear.ItemGrade_Gear_Shield_Stock") is False, "enemy-only stock gear excluded"
    assert g("g.Gold") is True, "Golden Key grade keeps its own vanilla flag"
    assert abs(w["lance"].BalancedItems[1].Probability.BaseValueScaleConstant - 0.5 * expect["eridian"]) < 1e-6
    assert w["lance"].BalancedItems[0].Probability.BaseValueScaleConstant == 1.0
    assert abs(ch.DefaultLoot[3].Weight.BaseValueScaleConstant - expect["eridian"]) < 1e-6
    assert ch.DefaultLoot[3].Weight.InitializationDefinition is W(5), "shared weight ref unchanged"


VANILLA = {"off3": 0, "off4": 0, "creature": 1, "chest_2gun": 1, "chest_gear": 0, "pearl": 1,
           "eridian": 1}


def run(copy_semantics):
    global COPY_SEMANTICS
    COPY_SEMANTICS = False
    ENABLED_CMDS.clear()
    mod, mb = load_mod()
    assert mb.BUILD_ARGS.get("commands") == [], "commands must be kept out of the mod"
    # mod menu status line shows the active strength
    m_ = mb.BUILD_ARGS["cls"]()
    mod.opt_strength.value = "Extreme"
    assert m_.get_status().endswith(" - Extreme"), m_.get_status()
    assert not hasattr(mod, "opt_proof") and not hasattr(mod, "PROOF"), "no Proof Mode in release"
    m_.is_enabled = False
    assert m_.get_status().endswith("Disabled</font>")
    mod.opt_strength.value = "Moderate"
    # pyproject parses and carries what the mod menu shows
    import tomllib
    meta = tomllib.loads((SRC.parent / "pyproject.toml").read_text(encoding="utf-8"))
    assert meta["project"]["version"] == "3.2" and meta["tool"]["sdkmod"]["version"] == "3.2"
    assert meta["tool"]["sdkmod"]["supported_games"] == ["BL1E"]
    assert meta["tool"]["sdkmod"]["coop_support"] == "HostOnly"
    assert "Light, Moderate or Extreme" in meta["project"]["description"]
    assert sorted(ENABLED_CMDS) == ["cmd_selftest", "cmd_stats", "cmd_status"]
    assert mod.opt_level.value is False, "Loot Matches Your Level ships off by default"
    assert mod.opt_fri.value is True, "Find Rare Items Fix ships on by default"
    w = build_world()
    COPY_SEMANTICS = copy_semantics
    # game launch: the SDK enables saved mods from its startup thread with no player; no object
    # work then, the first player spawn applies everything
    mod.on_enable()
    check(mod, w, VANILLA, enabled=False)
    assert not mod._lr_defs, "no weight copies built at launch"
    mod.get_pc = lambda: types.SimpleNamespace(Pawn=object())
    mod.on_spawn(None, None, None, None)
    check(mod, w, mod.PRESETS["Moderate"])          # level matching off: grades vanilla
    # game exit: unlinked back to vanilla, copies un-rooted and forgotten, nothing runs after
    assert not hasattr(mod, "on_session_end"), "session-end hook fired while loading in; removed"
    copies = list(mod._lr_defs.values())
    mod.on_pre_exit(None, None, None, None)
    check(mod, w, VANILLA, enabled=False)
    assert not mod._lr_defs and all(not (c.ObjectFlags & 0x4000) for c in copies), "copies released"
    mod.on_spawn(None, None, None, None)
    check(mod, w, VANILLA, enabled=False)
    mod.on_died_ai(None, None, None, None)
    mod.on_enable()                                 # enabled again in the world: applies at once
    check(mod, w, mod.PRESETS["Moderate"])
    mod.opt_level.value = True
    mod.apply_all("level on")
    check(mod, w, mod.PRESETS["Moderate"])          # level matching on
    for _ in range(5):
        mod.apply_all("again")
    check(mod, w, mod.PRESETS["Moderate"])
    assert list(mod.PRESETS) == ["Light", "Moderate", "Extreme"], "menu order"
    for k in ("off3", "off4", "off5", "off6", "creature", "pearl", "eridian", "boss_al"):
        assert mod.PRESETS["Light"][k] < mod.PRESETS["Moderate"][k] < mod.PRESETS["Extreme"][k], k
    for name in ("Light", "Extreme"):
        mod.opt_strength.value = name
        mod.apply_all("x")
        check(mod, w, mod.PRESETS[name])
    mod.opt_strength.value = "Moderate"
    mod.apply_all("x")
    check(mod, w, mod.PRESETS["Moderate"])
    mod.apply_all("level off", level=False)
    check(mod, w, dict(mod.PRESETS["Moderate"], level=False))
    mod.apply_all("level on", level=True)
    check(mod, w, mod.PRESETS["Moderate"])
    assert not mod._errors, mod._errors
    # a duplicate copy of the part list (map-baked + startup) gets restored too
    dup = copy.deepcopy(w["plist"])
    dup2 = Obj(dup.Name, dup._cls, dup._path)
    object.__setattr__(dup2, "_f", copy.deepcopy(w["plist"]._f))
    object.__setattr__(dup2, "_uobj", True)
    WORLD[("WeaponPartListDefinition", dup2._path)].append(dup2)
    mod.on_disable()
    check(mod, w, VANILLA, enabled=False)
    assert ini_name(dup2.WeightedParts[1]) == "Weight_Awesome_4_Rare", "duplicate not restored"
    # map reload: fresh vanilla objects at the same paths; LR copies survive (keep-alive)
    assert not mod._lr_defs, "disable releases the copies"
    keep = {k: v for k, v in WORLD.items() if k[1].startswith("Transient.")}
    lr = {o._path: o for objs in keep.values() for o in objs}
    w = build_world()
    WORLD.update(keep)
    mod.on_enable()
    check(mod, w, mod.PRESETS["Moderate"])
    assert all(lr.get(c._path) is c for c in mod._lr_defs.values()), "copies found again, not recreated"
    assert all(c.ObjectFlags & 0x4000 for c in mod._lr_defs.values()), "re-rooted on reuse"
    assert not mod._errors, mod._errors
    print(f"OK main (copy_semantics={copy_semantics})")


def run_hooks(copy_semantics):
    global COPY_SEMANTICS
    COPY_SEMANTICS = False
    mod, _ = load_mod()
    build_world()
    mod.get_pc = lambda: types.SimpleNamespace(Pawn=object())
    mod.on_enable()
    cfg = mod.PRESETS["Moderate"]
    ammo = WORLD[("ItemPoolDefinition", "gd_itempools.Treasure_ChestPools.Chest_Ammo")][0]
    crate = uobj("ObjectGrade_Crate_Metal", "InteractiveObjectBalanceDefinition", "s.Crate",
                 DefaultLoot=[S(ConfigurationName="MetalCrate_2guns", Weight=aid(0, 1.0),
                                ItemAttachments=[S(ItemPool=ammo, AttachmentPointName="ammo4",
                                                   PoolProbability=aid(1, 1))])])
    small = WORLD[("ItemPoolDefinition", "gd_itempools.Creatures.Creature_Small_Items")][0]

    def pawn(path):
        return uobj("P", "AIPawnBalanceDefinition", path,
                    DefaultItemPoolList=[S(ItemPool=small, PoolProbability=aid(0, 0.1))])

    p_init, p_fac, p_die = pawn("s.A"), pawn("s.B"), pawn("s.C")
    streamed = uobj("Grip_PartList", "WeaponPartListDefinition", "s.Grip",
                    WeightedParts=[S(Part=None, Manufacturers=[], DefaultWeight=aid(ini=W(5)))])
    COPY_SEMANTICS = copy_semantics
    NS = types.SimpleNamespace
    mod.on_chest_create(NS(ObjectBalanceDefinition=crate), None, None, None)
    assert abs(crate.DefaultLoot[0].Weight.BaseValueScaleConstant - cfg["chest_2gun"]) < 1e-6
    assert crate.DefaultLoot[0].ItemAttachments[0].ItemPool.Name == "A_Pool_Gear"
    assert ini_name(streamed.WeightedParts[0]) == "Weight_Awesome_5_VeryRare", "hooks must not scan"
    assert not hasattr(mod, "on_render") and not hasattr(mod, "_tick"), "no render/timer tick"
    mod.on_spawn(None, None, None, None)
    assert ini_name(streamed.WeightedParts[0]) == "LR_Weight_Awesome_5_VeryRare", "map load picks up new list"
    mod.on_pawn_balance(None, NS(BalanceDefinition=p_init), None, None)
    mod.on_pawn_factory(NS(PawnBalanceDefinition=p_fac), None, None, None)
    for h in (mod.on_died_ai, mod.on_death_items, mod.on_died):
        h(NS(BalanceDefinitionState=NS(BalanceDefinition=p_die)), None, None, None)
    for p in (p_init, p_fac, p_die):
        assert abs(p.DefaultItemPoolList[0].PoolProbability.BaseValueScaleConstant - 0.1 * cfg["creature"]) < 1e-6
    for _ in range(4):
        mod.on_chest_create(NS(ObjectBalanceDefinition=crate), None, None, None)
    assert abs(crate.DefaultLoot[0].Weight.BaseValueScaleConstant - cfg["chest_2gun"]) < 1e-6
    # bosses / badasses get AwesomeLevel once; normal enemies untouched
    class Pawn:
        def __init__(self, path, defn, al=0):
            self._p, self.al = path, al
            self.BalanceDefinitionState = NS(BalanceDefinition=defn)
        def _path_name(self): return self._p
        AwesomeLevel = property(lambda self: self.al, lambda self, v: setattr(self, "al", int(v)))
    named = uobj("Pawn_Balance_Sledge", "AIPawnBalanceDefinition", "gd_Balance_Enemies_Humans.Bandits.Named.Pawn_Balance_Sledge",
                 DefaultItemPoolList=[])
    champ = uobj("Pawn_Balance_Skag_Champion", "AIPawnBalanceDefinition", "x.Skags.Pawn_Balance_Skag_Champion",
                 DefaultItemPoolList=[S(ItemPool=uobj("Creature_Boss_Items", "ItemPoolDefinition", "gd_itempools.Creatures.Creature_Boss_Items", BalancedItems=[]),
                                        PoolProbability=aid(0.2, 1))])
    bosspool = uobj("Creature_Boss_Items", "ItemPoolDefinition", "gd_itempools.Creatures.Creature_Boss_Items",
                    BalancedItems=[])
    guardian = uobj("Pawn_Balance_Guardian_Arch", "AIPawnBalanceDefinition", "x.Guardians.Pawn_Balance_Guardian_Arch",
                    DefaultItemPoolList=[S(ItemPool=bosspool, PoolProbability=aid(0.2, 1))])
    craw = uobj("Pawn_Balance_Crawmerax", "AIPawnBalanceDefinition", "dlc3.CrabWorms.Pawn_Balance_Crawmerax",
                DefaultItemPoolList=[])
    boss_p, champ_p, grunt_p = Pawn("L.Sledge", named, 2), Pawn("L.Champ", champ), Pawn("L.Grunt", p_init)
    guard_p, craw_p = Pawn("L.Guardian", guardian), Pawn("L.Craw", craw)
    all_p = (boss_p, champ_p, grunt_p, guard_p, craw_p)
    for pw in all_p:  # make them findable for unboost_all on disable
        object.__setattr__(pw, "Class", NS(Name="WillowAIPawn"))
        WORLD.setdefault(("WillowAIPawn", pw._p), []).append(pw)
    assert not hasattr(mod, "on_pawn_balance_done"), "no AwesomeLevel hook at spawn"
    for pw in all_p:
        mod.on_pawn_balance(None, NS(BalanceDefinition=pw.BalanceDefinitionState.BalanceDefinition), None, None)
    assert [pw.al for pw in all_p] == [2, 0, 0, 0, 0], "spawn hooks must never change AwesomeLevel"
    for _ in range(3):
        for pw in all_p:
            mod.on_died_ai(pw, None, None, None)
    assert boss_p.al == 2 + cfg["boss_al"], boss_p.al
    assert champ_p.al == cfg["boss_al"], champ_p.al
    assert craw_p.al == cfg["boss_al"], "Crawmerax must be boosted"
    assert grunt_p.al == 0, "normal enemy must not be boosted"
    assert guard_p.al == 0, "common Guardian with a boss pool must not be boosted"
    # respawn / co-op join mid-fight, then the boss dies: still exactly one boost
    mod.on_spawn(None, None, None, None)
    for h in (mod.on_died_ai, mod.on_death_items, mod.on_died):
        h(boss_p, None, None, None)
    assert boss_p.al == 2 + cfg["boss_al"], ("double boost", boss_p.al)
    # the game resets AwesomeLevel after spawn: the death hook puts the boost back
    champ_p.al = 0
    mod.on_died_ai(champ_p, None, None, None)
    assert champ_p.al == cfg["boss_al"], champ_p.al
    # disable puts live pawns back to their original AwesomeLevel
    # Find Rare Items: a player with a +3 class-mod bonus
    # BL1E player pawns have NO AwesomeLevel; the bonus is an equipped item's attribute slot
    fri_attr = NS(_path_name=lambda: "d_attributes.Balance.AwesomeLevel")
    other_attr = NS(_path_name=lambda: "d_attributes.Weapon.Damage")

    def equipped(bonus, active=True):
        shield = NS(AttributeSlots=[NS(bActivated=True, AttributeToModify=other_attr, ComputedModifierValue=50.0)],
                    Inventory=None)
        comdeck = NS(AttributeSlots=[NS(bActivated=active, AttributeToModify=fri_attr, ComputedModifierValue=bonus),
                                     NS(bActivated=False, AttributeToModify=None, ComputedModifierValue=0.0)],
                     Inventory=shield)
        return NS(ItemChain=comdeck)

    class PlayerPawn:
        def __init__(self, path, inv):
            self._p, self.InvManager = path, inv
            self.Name = path.rsplit(".", 1)[-1]
            self.Class = NS(Name="WillowPlayerPawn")
        def _path_name(self): return self._p
        written = False
        def _no(self): raise AttributeError("'WillowPlayerPawn' object has no attribute 'AwesomeLevel'")
        def _set(self, v): object.__setattr__(self, "written", True)
        AwesomeLevel = property(_no, _set)
    player = PlayerPawn("Arid_P:PersistentLevel.WillowPlayerPawn_0", equipped(3.0))
    assert mod.player_find_rare(PlayerPawn("x:PersistentLevel.P", equipped(3.0, active=False))) == 0
    # joins after the last full pass: picked up from the kill itself, no scan
    killer = NS(Class=NS(Name="WillowPlayerController"), Pawn=player)
    mod.on_died_ai(p_init_dummy := Pawn("L.Other", p_init), NS(Killer=killer), None, None)
    assert mod.find_rare_bonus() == 3, mod.find_rare_bonus()
    WORLD.setdefault(("WillowPlayerPawn", "L.Player"), []).append(player)
    # a player template stored in a package must never be read
    tmpl = PlayerPawn("gd_Char.Soldier.Pawn_Soldier", equipped(99.0))
    WORLD.setdefault(("WillowPlayerPawn", "tmpl"), []).append(tmpl)
    for h in (mod.on_died, mod.on_death_items):   # Pawn.Died also fires for players
        h(player, None, None, None)
    assert not player.written, "player pawns are never changed"
    for _ in range(3):
        mod.on_died_ai(grunt_p, None, None, None)
        mod.on_died_ai(boss_p, None, None, None)
    assert grunt_p.al == 3, ("grunt gets the player's find-rare bonus", grunt_p.al)
    assert boss_p.al == 2 + cfg["boss_al"] + 3, ("boss gets boss bonus + find-rare", boss_p.al)
    chest_obj = Pawn("L.Chest", None, 5)
    object.__setattr__(chest_obj, "Class", NS(Name="WillowInteractiveObject"))
    object.__setattr__(chest_obj, "InteractiveObjectDefinition", uobj("IO_Chest", "InteractiveObjectDefinition", "io.Chest"))
    vendor = Pawn("L.Vendor", None, 2)
    object.__setattr__(vendor, "Class", NS(Name="WillowVendingMachine"))
    object.__setattr__(vendor, "InteractiveObjectDefinition", None)
    WORLD.setdefault(("WillowInteractiveObject", "L.Chest"), []).append(chest_obj)
    for _ in range(3):
        mod.on_container_used(chest_obj, None, None, None)
        mod.on_container_used(vendor, None, None, None)
    assert chest_obj.al == 8, ("container gets the bonus once", chest_obj.al)
    assert vendor.al == 2, "vending machines are not boosted"
    mod.opt_fri.value = False
    mod.on_died_ai(grunt_p, None, None, None)
    assert grunt_p.al == 0, "fix switched off: bonus removed on the next roll"
    mod.on_container_used(chest_obj, None, None, None)
    assert chest_obj.al == 5, "fix switched off: container back to its original on next use"
    mod.opt_fri.value = True
    mod.on_container_used(chest_obj, None, None, None)
    mod.on_disable()
    assert boss_p.al == 2 and champ_p.al == 0 and craw_p.al == 0, (boss_p.al, champ_p.al, craw_p.al)
    assert chest_obj.al == 5, "container restored on disable"
    fresh = pawn("s.D")
    mod.on_pawn_balance(None, NS(BalanceDefinition=fresh), None, None)
    assert fresh.DefaultItemPoolList[0].PoolProbability.BaseValueScaleConstant == 0.1
    assert not mod._errors, mod._errors
    print(f"OK hooks (copy_semantics={copy_semantics})")


def run_selftest():
    mod, mb = load_mod()
    build_world()
    out = []
    mod._write_report = lambda name, lines: out.extend(lines)
    mod.cmd_selftest.fn(None)
    assert out == [], "no player: refuses without touching anything"
    mb.get_pc = lambda: types.SimpleNamespace(Pawn=object())
    mod.get_pc = mb.get_pc
    NS = types.SimpleNamespace

    class Live:
        def __init__(self, cls, path, al, **f):
            self._c, self._p, self.al = cls, path, al
            self.Name = path.rsplit(".", 1)[-1]
            self.__dict__.update(f)
        @property
        def Class(self): return NS(Name=self._c)
        def _path_name(self): return self._p
        AwesomeLevel = property(lambda self: self.al, lambda self, v: setattr(self, "al", int(v)))

    defn = uobj("Pawn_Balance_Bandit", "AIPawnBalanceDefinition", "x.Pawn_Balance_Bandit", DefaultItemPoolList=[])
    e = Live("WillowAIPawn", "Arid_P:PersistentLevel.WillowAIPawn_3", 4, BalanceDefinitionState=NS(BalanceDefinition=defn))
    tmpl = Live("WillowAIPawn", "gd.Default__WillowAIPawn", 0, BalanceDefinitionState=NS(BalanceDefinition=defn))
    c = Live("WillowInteractiveObject", "Arid_P:PersistentLevel.WillowInteractiveObject_9", 2,
             InteractiveObjectDefinition=NS(Name="Chest_Red"))
    WORLD[("WillowAIPawn", "e")] = [e, tmpl]
    WORLD[("WillowInteractiveObject", "c")] = [c]
    mod.cmd_selftest.fn(None)
    assert e.al == 4 and c.al == 2 and tmpl.al == 0, "everything restored, templates skipped"
    assert out[-1].startswith("Result: PASS (2/2"), out
    print("OK selftest")


if __name__ == "__main__":
    run_selftest()
    run(False)
    run(True)
    run_hooks(False)
    run_hooks(True)
    print("ALL TESTS PASSED")
