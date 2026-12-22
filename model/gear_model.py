"""
Offline rarity model for Borderlands GOTY Enhanced GEAR (shields, grenade mods, class mods,
elemental artifacts). Reuses rarity_model.py (weapon model) without modifying it.

What the game does (read from WillowGame.u + data packages):
  item rarity = ItemDefinition.BaseRarity + sum(Rarity of every part from WillowItem.AllParts)
  StaticCalculateItemRarityLevel calls AllParts(DefData, Part, bIncludeNameParts=TRUE)
      (bytecode: EX_Iterator EX_FinalFunction AllParts <DefData> <Part> EX_True), so the chosen
      Prefix/Title ItemNamePartDefinitions count too. The same is true for weapons
      (StaticCalculateWeaponRarityLevel -> WillowWeapon.AllParts(..., True)).
  ItemDefinition part slots (ObjectProperty fields): BodyParts, LeftSideParts, RightSideParts,
      MaterialParts (no Alpha/Beta/... fields exist in BL1).
  ItemDefinitionData parts: Body, LeftSide, RightSide, Material, Prefix(name), Title(name).
  InventoryBalanceDefinition.PartListCollection (ItemPartListCollectionDefinition) holds
      Body/LeftSide/RightSide/MaterialPartData {bEnabled, WeightedParts}; PartReplacementMode
      EPRM_Selective -> enabled slots replace the ItemDefinition's list. BaseDefinition supplies
      InventoryDefinition/Manufacturers when the custom balance leaves them empty.
  Class weights (ClassWeightBonus_*) are ConditionalInitialization INIs on ClassCount_<class>;
      rarity_model.eval_ini only does ValueFormula, so this file adds conditional support
      (otherwise every class-mod / artifact pool entry evaluates to 0 and silently vanishes).

Semantics ('--sem'):
  ignore_none   Manufacturer=None entry ignored; own manufacturer entry replaces DefaultWeight;
                otherwise DefaultWeight                                  (rarity_model default)
  bl2_empty100  as ignore_none, but a part whose Manufacturers[] is completely empty gets 100
  zero_fallback as ignore_none, but a slot whose weights are all 0 picks uniformly among the
                parts valid at this game stage (only shown for the custom-item section)

Usage: python -I gear_model.py [--party Roland] [--no-nameparts] [--compare-only]
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rarity_model as m  # noqa: E402

ITEM_SLOTS = ["Body", "LeftSide", "RightSide", "Material"]
CLASSES = ["Roland", "Mordecai", "Lilith", "Brick"]
NAMES = {3: "Weight_Awesome_3_Uncommoner", 4: "Weight_Awesome_4_Rare",
         5: "Weight_Awesome_5_VeryRare", 6: "Weight_Awesome_6_Legendary"}
PRESETS = {
    "vanilla": {},
    "Moderate": {3: 8, 4: 6, 5: 6, 6: 150},
    "Extreme": {3: 15, 4: 12, 5: 15, 6: 500},
    "Light": {3: 4, 4: 3, 5: 3, 6: 40},
}
GEAR_POOL = "gd_itempools.GeneralItemPools.A_Pool_Gear"
TARGETS = [  # (label, kind, ref)
    ("A_Pool_Gear", "pool", GEAR_POOL),
    ("Shields", "grade", "gd_itemgrades.Gear.ItemGrade_Gear_Shield"),
    ("GrenadeMods", "grade", "gd_itemgrades.Gear.ItemGrade_Gear_GrenadeMODs"),
    ("ClassMods", "pool", "gd_itempools.GeneralItemPools.Pool_ComDecks"),
    ("Artifacts", "pool", "gd_itempools.ElementalPools.Pool_Items_Elemental_All"),
]
EXTRA = [  # custom balances that use PartListCollection (not part of A_Pool_Gear)
    ("KingWeeWee", "pool", "gd_itempools.CustomPools.KingWeeWee_Shield"),
    ("CrackedSash", "pool", "gd_itempools.BOSSPools.Pool_Rakkinishu_Shield"),
    ("ArtCorrosive", "pool", "gd_itempools.ElementalPools.Pool_Items_Elemental_Corrosive"),
    ("ShieldCorros", "grade", "gd_customitems.Items.CustomItem_Gear_Shield_Corrosive"),
]
GEAR_BANDS = ["White", "Green", "Blue", "Purple", "Orange"]


def offsets(p: dict) -> dict:
    return {NAMES[k]: float(v) for k, v in p.items() if v}


POOL_VANILLA = True  # matches the mod (3.0 correction): offsets never touch pool entries


class GEnv(m.Env):
    def __init__(self, gs, al, offs, party=None):
        super().__init__(gs, al, offs)
        self.party = party or {"Roland": 1}


# ---------------------------------------------------------------- patches (runtime only)
_orig_attr_value = m.attr_value
_orig_eval_ini = m.eval_ini
_orig_part_weight = m.part_weight
UNRESOLVED_CMP = defaultdict(int)


def attr_value(w, ref, ctx, env):
    leaf = ref.split(".")[-1]
    if leaf.startswith("ClassCount_"):
        return float(getattr(env, "party", {"Roland": 1}).get(leaf[len("ClassCount_"):], 0))
    return _orig_attr_value(w, ref, ctx, env)


_OPS = {"OPERATOR_EqualTo": lambda a, b: abs(a - b) < 1e-6,
        "OPERATOR_NotEqualTo": lambda a, b: abs(a - b) >= 1e-6,
        "OPERATOR_GreaterThan": lambda a, b: a > b,
        "OPERATOR_GreaterThanOrEqualTo": lambda a, b: a >= b,
        "OPERATOR_LessThan": lambda a, b: a < b,
        "OPERATOR_LessThanOrEqualTo": lambda a, b: a <= b}


def eval_ini(w, ref, ctx, env):
    f, p = w.fields(ref, ctx)
    if f is not None:
        vf = m.sd(f.get("ValueFormula"))
        ci = m.sd(f.get("ConditionalInitialization"))
        if (not vf or not vf.get("bEnabled")) and ci.get("bEnabled"):
            for ce in ci.get("ConditionalExpressionList") or []:
                c = {n: v for n, _, _, v in ce}
                ok = True
                for ex in c.get("Expressions") or []:
                    e = {n: v for n, _, _, v in ex}
                    a = attr_value(w, e.get("AttributeOperand1"), p, env)
                    a2 = e.get("AttributeOperand2")
                    b = (attr_value(w, a2, p, env) if a2 not in (None, "None")
                         else float(e.get("ConstantOperand2", 0.0)))
                    op = _OPS.get(e.get("ComparisonOperator", "OPERATOR_EqualTo"))
                    if op is None:
                        UNRESOLVED_CMP[e.get("ComparisonOperator")] += 1
                        ok = False
                        break
                    if not op(a, b):
                        ok = False
                        break
                if ok:
                    return m.eval_aid(w, m.sd(c.get("BaseValueIfTrue")), p, env)
            return m.eval_aid(w, m.sd(ci.get("DefaultBaseValue")), p, env)
    return _orig_eval_ini(w, ref, ctx, env)


def part_weight(w, wp, ctx, mfg, env, sem):
    if sem == "bl2_empty100":
        if not (wp.get("Manufacturers") or []):
            lo = m.eval_aid(w, m.sd(wp.get("MinGameStage")), ctx, env)
            hi_d = m.sd(wp.get("MaxGameStage"))
            hi = m.eval_aid(w, hi_d, ctx, env) if hi_d else 100.0
            if hi <= 0:
                hi = 100.0
            return 100.0 if lo <= env.gs <= hi else 0.0
        sem = "ignore_none"
    if sem == "zero_fallback":
        sem = "ignore_none"
    return _orig_part_weight(w, wp, ctx, mfg, env, sem)


m.attr_value = attr_value
m.eval_ini = eval_ini
m.part_weight = part_weight


# ---------------------------------------------------------------- item model
class GearModel:
    def __init__(self, w: m.World, nameparts=True):
        self.w = w
        self.nameparts = nameparts
        self.issues: set[str] = set()
        self.zero_slots: dict[str, set] = defaultdict(set)

    def name_rarity(self, names, ctx, env):
        """rarity of the name part that wins among `names` (highest Priority)."""
        best = None
        for nref in names or []:
            nref = nref[4:] if isinstance(nref, str) and nref.startswith("ref:") else nref
            if nref in (None, "None"):
                continue
            f, p = self.w.fields(nref, ctx)
            if f is None:
                self.issues.add(f"name part not found {nref}")
                continue
            pr = float(f.get("Priority", 0.0) or 0.0)
            r = int(round(m.eval_aid(self.w, m.sd(f.get("Rarity")), p, env))) if f.get("Rarity") is not None else 0
            if best is None or pr > best[0]:
                best = (pr, r, nref)
        return best

    def slot_dist(self, wparts, ctx, mfg, env, sem, label):
        """distribution over (part rarity, prefix rarity, title rarity) for one slot."""
        w = self.w
        acc = defaultdict(float)
        tot = 0.0
        valid = []
        for wp in wparts or []:
            wpd = {n: v for n, _, _, v in wp}
            pf, pp = w.fields(wpd.get("Part"), ctx)
            if pf is None:
                self.issues.add(f"part not found {wpd.get('Part')}")
                continue
            r = int(round(m.eval_aid(w, m.sd(pf.get("Rarity")), pp, env))) if pf.get("Rarity") is not None else 0
            pre = self.name_rarity(pf.get("PrefixList"), pp, env) if self.nameparts else None
            tit = self.name_rarity(pf.get("TitleList"), pp, env) if self.nameparts else None
            key = (r, pre, tit)
            lo = m.eval_aid(w, m.sd(wpd.get("MinGameStage")), ctx, env)
            hi_d = m.sd(wpd.get("MaxGameStage"))
            hi = m.eval_aid(w, hi_d, ctx, env) if hi_d else 100.0
            if lo <= env.gs <= (hi if hi > 0 else 100.0):
                valid.append(key)
            wt = m.part_weight(w, wpd, ctx, mfg, env, sem)
            if wt <= 0:
                continue
            acc[key] += wt
            tot += wt
        if tot <= 0:
            # game behaviour for an all-zero list is not known; model picks "no part" (rarity 0)
            # like rarity_model; record what the valid parts would have added.
            rs = sorted({k[0] for k in valid})
            self.zero_slots[label].add(f"{mfg} gs{env.gs}: valid part rarities {rs}")
            if sem == "zero_fallback" and valid:
                out = defaultdict(float)
                for k in valid:
                    out[k] += 1.0 / len(valid)
                return out
            return {(0, None, None): 1.0}
        return {k: v / tot for k, v in acc.items()}

    def resolve_balance(self, ref, ctx):
        f, p = self.w.fields(ref, ctx)
        if f is None:
            return None
        inv, invp = f.get("InventoryDefinition"), p
        mfgs, mp = f.get("Manufacturers") or [], p
        base = f.get("BaseDefinition")
        if base not in (None, "None") and (inv in (None, "None") or not mfgs):
            bf, bp = self.w.fields(base, p)
            if bf is None:
                self.issues.add(f"{ref}: BaseDefinition {base} not found")
            else:
                if inv in (None, "None"):
                    inv, invp = bf.get("InventoryDefinition"), bp
                if not mfgs:
                    mfgs, mp = bf.get("Manufacturers") or [], bp
        return dict(f=f, p=p, inv=inv, invp=invp, mfgs=mfgs, mp=mp,
                    plc=f.get("PartListCollection"))

    def grade_dist(self, ref, ctx, env, sem):
        w = self.w
        b = self.resolve_balance(ref, ctx)
        if b is None:
            self.issues.add(f"balance not found {ref}")
            return None
        g = w.get(b["inv"], b["invp"]) if b["inv"] not in (None, "None") else None
        if g is None:
            self.issues.add(f"{ref}: InventoryDefinition missing ({b['inv']})")
            return None
        if g[2] != "ItemDefinition":
            # a weapon balance inside a gear pool: hand over to the weapon model
            return m.grade_dist(w, ref, ctx, env, sem, [])
        idf = {n: v for n, _, _, v in g[0]}
        idp = g[1]
        # part lists per slot, PartListCollection overrides enabled slots
        lists = {}
        for s in ITEM_SLOTS:
            lr = idf.get(s + "Parts")
            if lr not in (None, "None"):
                lf, lp = w.fields(lr, idp)
                if lf is None:
                    self.issues.add(f"{ref}: {s} list {lr} not found")
                else:
                    lists[s] = (lf.get("WeightedParts") or [], lp)
        if b["plc"] not in (None, "None"):
            cf, cp = w.fields(b["plc"], b["p"])
            if cf is None:
                self.issues.add(f"{ref}: PartListCollection {b['plc']} not found")
            else:
                mode = cf.get("PartReplacementMode", "EPRM_Selective")
                if mode != "EPRM_Selective":
                    self.issues.add(f"{ref}: PartReplacementMode {mode} modelled as Selective")
                for s in ITEM_SLOTS:
                    d = m.sd(cf.get(s + "PartData"))
                    if d.get("bEnabled"):
                        lists[s] = (d.get("WeightedParts") or [], cp)
        # item-level name lists compete with part-level ones
        item_pre = self.name_rarity(idf.get("PrefixList"), idp, env) if self.nameparts else None
        item_tit = self.name_rarity(idf.get("TitleList"), idp, env) if self.nameparts else None
        base = int(round(m.eval_aid(w, m.sd(idf.get("BaseRarity")), idp, env))) if idf.get("BaseRarity") else 0
        # manufacturers / grade at this game stage (same rule as rarity_model.grade_dist)
        mfgs = []
        for mm in b["mfgs"]:
            md = {n: v for n, _, _, v in mm}
            for gr in md.get("Grades") or []:
                gd = {n: v for n, _, _, v in gr}
                req = m.sd(gd.get("GameStageRequirement"))
                if req.get("MinGameStage", 0) <= env.gs <= req.get("MaxGameStage", 0):
                    mn = m.eval_aid(w, m.sd(gd.get("MinSpawnProbabilityModifier")), b["mp"], env)
                    mxd = m.sd(gd.get("MaxSpawnProbabilityModifier"))
                    mx = m.eval_aid(w, mxd, b["mp"], env) if mxd else mn
                    gm = m.sd(gd.get("GradeModifiers"))
                    if gm.get("UseRarityRange"):
                        self.issues.add(f"{ref}: grade uses rarity range (ignored)")
                    if gm.get("CustomInventoryDefinition") not in (None, "None"):
                        self.issues.add(f"{ref}: grade CustomInventoryDefinition {gm.get('CustomInventoryDefinition')} ignored")
                    mfgs.append((str(md.get("Manufacturer")).split(".")[-1], max((mn + mx) / 2, 1e-6)))
                    break
        if not mfgs:
            return None
        total = defaultdict(float)
        tw = sum(x for _, x in mfgs)
        label = ref.split(".")[-1]
        for mfg, mw in mfgs:
            # joint distribution: (rarity sum, prefix candidates, title candidates)
            dist = {(base, (), ()): 1.0}
            for s in ITEM_SLOTS:
                if s not in lists:
                    continue
                sd_ = self.slot_dist(lists[s][0], lists[s][1], mfg, env, sem, f"{label}.{s}")
                nd = defaultdict(float)
                for (r, pre, tit), pv in dist.items():
                    for (r2, p2, t2), pv2 in sd_.items():
                        nd[(r + r2, pre + ((p2,) if p2 else ()), tit + ((t2,) if t2 else ()))] += pv * pv2
                dist = nd
            for (r, pre, tit), pv in dist.items():
                extra = 0
                for cands, item_c, kind in ((pre, item_pre, "prefix"), (tit, item_tit, "title")):
                    allc = list(cands) + ([item_c] if item_c else [])
                    if not allc:
                        continue
                    if len({c[1] for c in allc}) > 1:
                        # several candidates with different rarity: winner by Priority (ties: first)
                        self.issues.add(f"{label}: {kind} candidates with different rarity; picked highest Priority")
                    extra += max(allc, key=lambda c: c[0])[1]
                total[r + extra] += pv * mw / tw
        return total

    def pool_dist(self, ref, ctx, env, sem, depth=0, shares=None):
        w = self.w
        pf, pp = w.fields(ref, ctx)
        if pf is None or depth > 6:
            self.issues.add(f"pool not found {ref}")
            return None
        acc = defaultdict(float)
        tot = 0.0
        for it in pf.get("BalancedItems") or []:
            d = {n: v for n, _, _, v in it}
            if d.get("UseRarityRange"):
                self.issues.add(f"{ref}: pool entry uses rarity range (ignored)")
            # the mod retargets part lists only; pool entries keep the shared vanilla weights
            penv = GEnv(env.gs, env.al, {}, env.party) if POOL_VANILLA else env
            wt = m.eval_aid(w, m.sd(d.get("Probability")), pp, penv)
            sub = d.get("ItmPoolDefinition")
            name = (sub if sub not in (None, "None") else d.get("InvBalanceDefinition")).split(".")[-1]
            if wt <= 0:
                self.issues.add(f"{ref.split('.')[-1]}: entry {name} weight 0 at gs{env.gs} al{env.al}")
                continue
            if sub not in (None, "None"):
                dist = self.pool_dist(sub, pp, env, sem, depth + 1)
            else:
                dist = self.grade_dist(d.get("InvBalanceDefinition"), pp, env, sem)
            if not dist:
                continue
            for r, pv in dist.items():
                acc[r] += pv * wt
            tot += wt
            if shares is not None:
                shares[name] = shares.get(name, 0.0) + wt
        if tot <= 0:
            return None
        if shares is not None:
            for k in shares:
                shares[k] /= tot
        return {r: v / tot for r, v in acc.items()}

    def target(self, kind, ref, env, sem, shares=None):
        ctx = self.w.pk["gd_itempools"]
        if kind == "pool":
            return self.pool_dist(ref, ctx, env, sem, shares=shares)
        return self.grade_dist(ref, ctx, env, sem)


def fmt(b):
    return " ".join(f"{100*b[n]:6.2f}%" for n in GEAR_BANDS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--party", default="Roland", help="comma list of classes in the party, e.g. Roland,Lilith")
    ap.add_argument("--levels", default="10,25,40,50")
    ap.add_argument("--al", default="0,5")
    ap.add_argument("--no-nameparts", action="store_true", help="ignore Prefix/Title rarity (not game behaviour)")
    ap.add_argument("--compare-only", action="store_true")
    a = ap.parse_args()
    party = defaultdict(int)
    for c in a.party.split(","):
        party[c.strip()] += 1
    levels = list(map(int, a.levels.split(",")))
    als = list(map(int, a.al.split(",")))
    w = m.World()
    gm = GearModel(w, nameparts=not a.no_nameparts)
    hdr = f"{'preset':9} {'lvl':>3} " + " ".join(f"{n:>7}" for n in GEAR_BANDS) + "   blue+  purple+"
    print(f"party={dict(party)}  name parts {'ON' if gm.nameparts else 'OFF'}  semantics ignore_none")

    if not a.compare_only:
        for label, kind, ref in TARGETS:
            for al in als:
                print(f"\n=== {label} ({ref.split('.')[-1]})  AwesomeLevel {al} ===")
                print(hdr + ("   type shares" if label == "A_Pool_Gear" else ""))
                for pname, p in PRESETS.items():
                    for gs in levels:
                        sh = {} if label == "A_Pool_Gear" else None
                        d = gm.target(kind, ref, GEnv(gs, al, offsets(p), party), "ignore_none", sh)
                        if not d:
                            print(f"{pname:9} {gs:3}  (nothing spawnable)")
                            continue
                        b = m.bands_of(d)
                        bp = b["Blue"] + b["Purple"] + b["Orange"]
                        pp_ = b["Purple"] + b["Orange"]
                        extra = ""
                        if sh:
                            extra = "   " + " ".join(f"{k.replace('ItemGrade_Gear_', '')}={100*v:.1f}%" for k, v in sh.items())
                        print(f"{pname:9} {gs:3} " + fmt(b) + f"  {100*bp:6.2f}% {100*pp_:6.2f}%" + extra)

    # ---------- bl2_empty100 comparison
    print("\n=== bl2_empty100 vs ignore_none (gear, vanilla + Generous) ===")
    print(f"{'target':12} {'preset':8} {'AL':>2} {'lvl':>3}  {'sem':12} " + " ".join(f"{n:>7}" for n in GEAR_BANDS))
    for label, kind, ref in TARGETS:
        for pname in ("vanilla", "Extreme"):
            for al in als:
                for gs in levels:
                    for sem in ("ignore_none", "bl2_empty100"):
                        d = gm.target(kind, ref, GEnv(gs, al, offsets(PRESETS[pname]), party), sem)
                        if d:
                            print(f"{label:12} {pname:8} {al:2} {gs:3}  {sem:12} " + fmt(m.bands_of(d)))
    print("\n=== PartListCollection custom items (vanilla, AL0) ===")
    for label, kind, ref in EXTRA:
        for gs in levels:
            for sem in ("ignore_none", "bl2_empty100", "zero_fallback"):
                d = gm.target(kind, ref, GEnv(gs, 0, {}, party), sem)
                if d:
                    print(f"{label:12} {gs:3}  {sem:12} " + fmt(m.bands_of(d)) + "   rarities " +
                          ", ".join(f"{r}:{100*v:.1f}%" for r, v in sorted(d.items()) if v > 0.0005))
                else:
                    print(f"{label:12} {gs:3}  {sem:12} (nothing spawnable)")
    print("\n=== weapons gd_itempools.WeaponPools.Weapons_All, vanilla (weapon model, name parts NOT included) ===")
    print(f"{'AL':>2} {'lvl':>3}  {'sem':12} " + " ".join(f"{n:>7}" for n, _, _ in m.BANDS))
    wctx = w.pk["gd_itempools"]
    for al in (0, 5):
        for gs in (10, 25, 50):
            for sem in ("ignore_none", "bl2_empty100"):
                d = m.pool_dist(w, "gd_itempools.WeaponPools.Weapons_All", wctx, GEnv(gs, al, {}, party), sem, [])
                b = m.bands_of(d)
                print(f"{al:2} {gs:3}  {sem:12} " + " ".join(f"{100*b[n]:6.2f}%" for n, _, _ in m.BANDS))

    print("\n--- slots with no positive weight (modelled as rarity-0 'no part'):")
    for k, v in sorted(gm.zero_slots.items()):
        print(f"   {k}: {len(v)} cases, e.g. {sorted(v)[:3]}")
    print("--- issues:")
    for s in sorted(gm.issues)[:60]:
        print("   ", s)
    if UNRESOLVED_CMP:
        print("--- unsupported comparison operators:", dict(UNRESOLVED_CMP))
    print("--- unresolved attributes (treated as 0):")
    for k, v in sorted(w.unknown_attrs.items(), key=lambda x: -x[1])[:30]:
        print(f"   {v:6}  {k}")
    if not w.unknown_attrs:
        print("    none")


if __name__ == "__main__":
    main()
