"""
Offline rarity model for Borderlands GOTY Enhanced, built only from the installed game data.

What the game does (verified from WillowGame.u / Engine.u / data packages):
  item rarity = WeaponTypeDefinition.BaseRarity + sum(rarity of every chosen part)
      (WillowWeapon.StaticCalculateWeaponRarityLevel, UnrealScript, read from bytecode)
  part rarity tiers (gd_Balance_Inventory constants): weapon 0/1/3/5/8/50
  part weight = AttributeInitializationData; INI formulas use
      Multiplier * ( Level^Power + Offset )        (BalanceFormula struct default text)
  colour bands (gd_globals RarityLevelColors): white<=4, green 5-10, blue 11-15,
      purple 16-49, orange 50-100, pearl 101-169

One rule is NOT readable from data and is a switch here: how a part's Manufacturers[]
entries combine with its DefaultWeight (see SEMANTICS).

Usage: python -I rarity_model.py [--sem ignore_none|none_wildcard] [--json out.json]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.environ.get("LR_TOOLS") or os.path.join(HERE, "tools")
sys.path.insert(0, TOOLS)
from upk import Pkg  # noqa: E402
from props import export_props  # noqa: E402

GAME = r"C:\Program Files (x86)\Steam\steamapps\common\BorderlandsGOTYEnhanced\WillowGame\CookedPC\Packages\GameData"
SLOTS = ["Body", "Grip", "Magazine", "Barrel", "Sight", "Stock", "Action", "Accessory", "Material"]
BANDS = [("White", -999, 4), ("Green", 5, 10), ("Blue", 11, 15), ("Purple", 16, 49),
         ("Orange", 50, 100), ("Pearl", 101, 169)]

PRESETS = {
    "vanilla": {},
    # what the mod currently ships (offset added inside the formula, like the mod does)
    "Light": {"Weight_Awesome_3_Uncommoner": 1.0, "Weight_Awesome_4_Rare": 0.75,
              "Weight_Awesome_5_VeryRare": 0.25, "Weight_Awesome_6_Legendary": 0.06},
    "Moderate": {"Weight_Awesome_3_Uncommoner": 2.0, "Weight_Awesome_4_Rare": 1.5,
                 "Weight_Awesome_5_VeryRare": 0.5, "Weight_Awesome_6_Legendary": 0.12},
    "Generous": {"Weight_Awesome_3_Uncommoner": 4.0, "Weight_Awesome_4_Rare": 3.0,
                 "Weight_Awesome_5_VeryRare": 1.0, "Weight_Awesome_6_Legendary": 0.25},
}


def band(r: int) -> str:
    for n, lo, hi in BANDS:
        if lo <= r <= hi:
            return n
    return "Other"


def sd(v):
    """struct value -> dict"""
    if isinstance(v, dict) and "v" in v:
        return {n: val for n, _, _, val in v["v"]}
    return {}


class World:
    def __init__(self):
        self.pk = {}           # stem(lower) -> Pkg
        self.idx = {}          # fullpath(lower) -> (Pkg, export index)
        self.cache = {}
        self.unknown_attrs = defaultdict(int)
        files = (glob.glob(os.path.join(GAME, "Weapons", "*.upk"))
                 + [os.path.join(GAME, "Population", f) for f in
                    ("gd_itemgrades.upk", "gd_Balance.upk", "gd_itempools.upk", "gd_Balance_Inventory.upk")]
                 + glob.glob(os.path.join(GAME, "Inventory", "*.upk")))
        for f in files:
            if os.path.getsize(f) < 1000:
                continue
            p = Pkg(f)
            stem = os.path.splitext(os.path.basename(f))[0].lower()
            p.stem = stem
            self.pk[stem] = p
            for i in range(len(p.exports)):
                self.idx[(stem + "." + p.objname(i + 1)).lower()] = (p, i)

    def key(self, ref: str, ctx) -> str | None:
        if ref in (None, "None") or ref.startswith("#"):
            return None
        first = ref.split(".")[0].lower()
        k = ref.lower() if first in self.pk else (ctx.stem + "." + ref).lower()
        return k

    def get(self, ref: str, ctx):
        """-> (props list, pkg, classname) or None"""
        k = self.key(ref, ctx)
        if k is None or k not in self.idx:
            return None
        if k not in self.cache:
            p, i = self.idx[k]
            pr, _ = export_props(p, i)
            self.cache[k] = (pr or [], p, p.clsname(p.exports[i]["cls"]))
        return self.cache[k]

    def fields(self, ref, ctx):
        g = self.get(ref, ctx)
        if not g:
            return None, None
        return {n: v for n, _, _, v in g[0]}, g[1]


class Env:
    def __init__(self, gs: int, al: int, offsets: dict[str, float]):
        self.gs, self.al, self.offsets = gs, al, offsets


def eval_aid(w: World, d: dict, ctx, env: Env) -> float:
    bvc = float(d.get("BaseValueConstant", 0.0) or 0.0)
    bva = d.get("BaseValueAttribute")
    ini = d.get("InitializationDefinition")
    bvsc = float(d.get("BaseValueScaleConstant", 1.0))
    base = bvc
    if bva not in (None, "None"):
        base = attr_value(w, bva, ctx, env)
    if ini not in (None, "None"):
        base = eval_ini(w, ini, ctx, env)
    return base * bvsc


def attr_value(w: World, ref: str, ctx, env: Env) -> float:
    leaf = ref.split(".")[-1]
    if leaf == "AwesomeLevel":
        return float(env.al)
    if leaf in ("GameStage", "ExpLevel"):
        return float(env.gs)
    f, p = w.fields(ref, ctx)
    if f:
        chain = f.get("ValueResolverChain") or []
        for r in chain:
            rr = r[4:] if isinstance(r, str) and r.startswith("ref:") else r
            rf, _ = w.fields(rr, p)
            if rf is not None and ("ConstantValue" in rf or rr.split(".")[-1].startswith("ConstantAttributeValueResolver")):
                return float(rf.get("ConstantValue", 0.0))
    w.unknown_attrs[ref] += 1
    return 0.0


def eval_ini(w: World, ref: str, ctx, env: Env) -> float:
    f, p = w.fields(ref, ctx)
    if f is None:
        w.unknown_attrs["INI:" + ref] += 1
        return 0.0
    vf = sd(f.get("ValueFormula"))
    if not vf or not vf.get("bEnabled"):
        w.unknown_attrs["INI-disabled:" + ref] += 1
        return 0.0
    M = eval_aid(w, sd(vf.get("Multiplier")), p, env)
    L = eval_aid(w, sd(vf.get("Level")), p, env)
    P = eval_aid(w, sd(vf.get("Power")), p, env)
    O = eval_aid(w, sd(vf.get("Offset")), p, env) + env.offsets.get(ref.split(".")[-1], 0.0)
    try:
        val = M * ((L ** P) + O)
    except (ZeroDivisionError, ValueError):
        val = 0.0
    rr = sd(f.get("RangeRestriction"))
    if rr.get("bEnableMinValueRestriction"):
        val = max(val, eval_aid(w, sd(rr.get("MinValue")), p, env))
    if rr.get("bEnableMaxValueRestriction"):
        val = min(val, eval_aid(w, sd(rr.get("MaxValue")), p, env))
    return val


def part_weight(w: World, wp: dict, ctx, mfg: str, env: Env, sem: str) -> float:
    lo = eval_aid(w, sd(wp.get("MinGameStage")), ctx, env)
    hi_d = sd(wp.get("MaxGameStage"))
    hi = eval_aid(w, hi_d, ctx, env) if hi_d else 100.0
    if hi <= 0:
        hi = 100.0
    if not (lo <= env.gs <= hi):
        return 0.0
    mine = none = None
    for m in wp.get("Manufacturers") or []:
        md = {n: v for n, _, _, v in m}
        name = md.get("Manufacturer")
        if name in (None, "None"):
            none = md
        elif str(name).split(".")[-1].lower() == mfg.lower():
            mine = md
    if mine is not None:
        return eval_aid(w, sd(mine.get("DefaultWeight")), ctx, env)
    if sem == "none_wildcard" and none is not None:
        return eval_aid(w, sd(none.get("DefaultWeight")), ctx, env)
    if (wp.get("Manufacturers") and sem == "ignore_none"
            and none is None):
        # only manufacturer-specific entries, none of them ours: DefaultWeight applies
        pass
    return eval_aid(w, sd(wp.get("DefaultWeight")), ctx, env)


def slot_dist(w: World, listref: str, ctx, mfg: str, env: Env, sem: str):
    f, p = w.fields(listref, ctx)
    if f is None:
        return {0: 1.0}, "missing-list"
    tot = 0.0
    acc = defaultdict(float)
    for wp in f.get("WeightedParts") or []:
        wpd = {n: v for n, _, _, v in wp}
        wt = part_weight(w, wpd, p, mfg, env, sem)
        if wt <= 0:
            continue
        pf, pp = w.fields(wpd.get("Part"), p)
        r = 0
        if pf is not None and pf.get("Rarity") is not None:
            r = int(round(eval_aid(w, sd(pf.get("Rarity")), pp, env)))
        acc[r] += wt
        tot += wt
    if tot <= 0:
        return {0: 1.0}, "zero-weight"
    return {r: v / tot for r, v in acc.items()}, None


def convolve(a, b):
    out = defaultdict(float)
    for ra, pa in a.items():
        for rb, pb in b.items():
            out[ra + rb] += pa * pb
    return out


def grade_dist(w: World, graderef: str, ctx, env: Env, sem: str, issues: list):
    """rarity distribution of one InventoryBalanceDefinition (weapon) at env.gs"""
    gf, gp = w.fields(graderef, ctx)
    if gf is None:
        issues.append(f"grade not found {graderef}")
        return None
    wt_f, wt_p = w.fields(gf.get("InventoryDefinition"), gp)
    if wt_f is None:
        issues.append(f"type not found for {graderef}")
        return None
    mfgs = []
    for m in gf.get("Manufacturers") or []:
        md = {n: v for n, _, _, v in m}
        for gr in md.get("Grades") or []:
            g = {n: v for n, _, _, v in gr}
            req = sd(g.get("GameStageRequirement"))
            lo, hi = req.get("MinGameStage", 0), req.get("MaxGameStage", 0)
            if lo <= env.gs <= hi:
                mn = eval_aid(w, sd(g.get("MinSpawnProbabilityModifier")), gp, env)
                mxd = sd(g.get("MaxSpawnProbabilityModifier"))
                mx = eval_aid(w, mxd, gp, env) if mxd else mn
                gm = sd(g.get("GradeModifiers"))
                if gm.get("UseRarityRange"):
                    issues.append(f"{graderef}: grade uses rarity range {gm.get('MinRarityLevel')}-{gm.get('MaxRarityLevel')}")
                mfgs.append((str(md.get("Manufacturer")).split(".")[-1], max((mn + mx) / 2, 1e-6)))
                break
    if not mfgs:
        return None
    base = int(round(eval_aid(w, sd(wt_f.get("BaseRarity")), wt_p, env))) if wt_f.get("BaseRarity") else 0
    total = defaultdict(float)
    tw = sum(x for _, x in mfgs)
    for mfg, mw in mfgs:
        dist = {base: 1.0}
        for slot in SLOTS:
            lr = wt_f.get(slot + "Parts")
            if lr in (None, "None"):
                continue
            sdst, prob = slot_dist(w, lr, wt_p, mfg, env, sem)
            if prob == "zero-weight":
                issues.append(f"{graderef.split('.')[-1]} {mfg} gs{env.gs}: {slot} has no valid part")
            dist = convolve(dist, sdst)
        for r, pv in dist.items():
            total[r] += pv * mw / tw
    return total


def pool_dist(w: World, poolref: str, ctx, env: Env, sem: str, issues: list, depth=0):
    pf, pp = w.fields(poolref, ctx)
    if pf is None or depth > 6:
        issues.append(f"pool not found {poolref}")
        return None
    acc = defaultdict(float)
    tot = 0.0
    for it in pf.get("BalancedItems") or []:
        d = {n: v for n, _, _, v in it}
        wt = eval_aid(w, sd(d.get("Probability")), pp, env)
        if wt <= 0:
            continue
        sub = d.get("ItmPoolDefinition")
        if sub not in (None, "None"):
            dist = pool_dist(w, sub, pp, env, sem, issues, depth + 1)
        else:
            dist = grade_dist(w, d.get("InvBalanceDefinition"), pp, env, sem, issues)
        if not dist:
            continue  # item not spawnable at this game stage
        for r, pv in dist.items():
            acc[r] += pv * wt
        tot += wt
    if tot <= 0:
        return None
    return {r: v / tot for r, v in acc.items()}


def bands_of(dist):
    out = {n: 0.0 for n, _, _ in BANDS}
    for r, pv in dist.items():
        b = band(r)
        if b in out:
            out[b] += pv
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sem", default="ignore_none", choices=["ignore_none", "none_wildcard"])
    ap.add_argument("--pool", default="gd_itempools.WeaponPools.Weapons_All")
    ap.add_argument("--levels", default="5,10,15,20,25,30,35,40,45,50")
    ap.add_argument("--al", default="0,5")
    ap.add_argument("--json")
    a = ap.parse_args()
    w = World()
    ctx = w.pk["gd_itempools"]
    results = {}
    issues: list[str] = []
    for al in map(int, a.al.split(",")):
        print(f"\n=== {a.pool}  AwesomeLevel {al}  (semantics: {a.sem}) ===")
        print(f"{'preset':9} {'lvl':>3} " + " ".join(f"{n:>7}" for n, _, _ in BANDS) + "   blue+  purple+")
        for name, offs in PRESETS.items():
            for gs in map(int, a.levels.split(",")):
                d = pool_dist(w, a.pool, ctx, Env(gs, al, offs), a.sem, issues)
                if not d:
                    print(f"{name:9} {gs:3}  (nothing spawnable)")
                    continue
                b = bands_of(d)
                results[f"{name}|al{al}|gs{gs}"] = b
                bp = b["Blue"] + b["Purple"] + b["Orange"] + b["Pearl"]
                pp = b["Purple"] + b["Orange"] + b["Pearl"]
                print(f"{name:9} {gs:3} " + " ".join(f"{100*b[n]:6.2f}%" for n, _, _ in BANDS)
                      + f"  {100*bp:6.2f}% {100*pp:6.2f}%")
    uniq = sorted(set(issues))
    print(f"\nissues ({len(uniq)} unique):")
    for s in uniq[:40]:
        print("  ", s)
    if w.unknown_attrs:
        print("unresolved attributes (treated as 0):")
        for k, v in sorted(w.unknown_attrs.items(), key=lambda x: -x[1])[:25]:
            print(f"   {v:6}  {k}")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(results, fh, indent=1)


if __name__ == "__main__":
    main()
