"""
Monte Carlo verification for Loot Rebalanced 3.0.

1. Cross-check: an independent sampler picks pool entry -> item grade -> manufacturer ->
   every individual part by the game's own weights, sums the real part rarities, and the
   resulting colour shares are compared against the analytic model (rarity_model.py).
2. Player scenarios, TRIALS runs per preset (Vanilla / Moderate / Extreme):
   S1 session      200 guns from normal enemies, item level 25-50
   S2 Crawmerax    kills until the first Pearl (8 gun rolls per kill, see note)
   S3 Lance chests Knoxx Lance chests (4 guns) until the first Pearl
   S4 bosses       20 boss/badass guns at item level 40 (boss AwesomeLevel boost applied)

Note on S2: Lootlemon lists each Crawmerax Pearl at ~0.14% per kill. The data gives a Pearl
share of 0.166% per roll split over ~10 Pearl items, which matches ~8 gun rolls per kill.
"""
from __future__ import annotations

import os
import random
import statistics
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = sys.argv[:1]
import rarity_model as m  # noqa: E402

TRIALS = 500
SEED = 30
NAMES = {3: "Weight_Awesome_3_Uncommoner", 4: "Weight_Awesome_4_Rare",
         5: "Weight_Awesome_5_VeryRare", 6: "Weight_Awesome_6_Legendary"}
PRESETS = {
    "Vanilla": {"off": {}, "pearl": 1.0, "boss_al": 0},
    "Moderate": {"off": {3: 8, 4: 6, 5: 6, 6: 150}, "pearl": 8.0, "boss_al": 5},
    "Extreme": {"off": {3: 15, 4: 12, 5: 15, 6: 500}, "pearl": 20.0, "boss_al": 10},
    "Light": {"off": {3: 4, 4: 3, 5: 3, 6: 40}, "pearl": 4.0, "boss_al": 3},
}
# MC_ONLY=Light,Vanilla runs just those presets into montecarlo_results_<names>.txt, so adding a
# preset never shifts the random stream (and the published numbers) of the others
ONLY = [x for x in os.environ.get("MC_ONLY", "Vanilla,Moderate,Extreme").split(",") if x]
PRESETS = {k: PRESETS[k] for k in ONLY}
POOL = "gd_itempools.WeaponPools.Weapons_All"
W = m.World()
CTX = W.pk["gd_itempools"]


class Sampler:
    """Draws one gun at a time, choosing every part individually."""

    def __init__(self, offs: dict[int, float], gs: int, al: int):
        self.env = m.Env(gs, al, {NAMES[k]: float(v) for k, v in offs.items()})
        self.pool_cache: dict[str, list] = {}
        self.grade_cache: dict[str, list | None] = {}

    def _pool(self, ref, ctx):
        k = W.key(ref, ctx)
        if k in self.pool_cache:
            return self.pool_cache[k]
        f, p = W.fields(ref, ctx)
        entries = []
        for it in f.get("BalancedItems") or []:
            d = {n: v for n, _, _, v in it}
            wt = m.eval_aid(W, m.sd(d.get("Probability")), p, self.env)
            if wt <= 0:
                continue
            sub = d.get("ItmPoolDefinition")
            if sub not in (None, "None"):
                if self._pool(sub, p):
                    entries.append((wt, "pool", sub, p))
            elif self._grade(d.get("InvBalanceDefinition"), p):
                entries.append((wt, "grade", d.get("InvBalanceDefinition"), p))
        self.pool_cache[k] = entries
        return entries

    def _grade(self, ref, ctx):
        k = W.key(ref, ctx)
        if k in self.grade_cache:
            return self.grade_cache[k]
        gf, gp = W.fields(ref, ctx)
        out = None
        if gf:
            tf, tp = W.fields(gf.get("InventoryDefinition"), gp)
            if tf:
                base = int(round(m.eval_aid(W, m.sd(tf.get("BaseRarity")), tp, self.env))) \
                    if tf.get("BaseRarity") else 0
                mfgs = []
                for mm in gf.get("Manufacturers") or []:
                    md = {n: v for n, _, _, v in mm}
                    for gr in md.get("Grades") or []:
                        g = {n: v for n, _, _, v in gr}
                        req = m.sd(g.get("GameStageRequirement"))
                        if req.get("MinGameStage", 0) <= self.env.gs <= req.get("MaxGameStage", 0):
                            mn = m.eval_aid(W, m.sd(g.get("MinSpawnProbabilityModifier")), gp, self.env)
                            mxd = m.sd(g.get("MaxSpawnProbabilityModifier"))
                            mx = m.eval_aid(W, mxd, gp, self.env) if mxd else mn
                            mfg = str(md.get("Manufacturer")).split(".")[-1]
                            slots = []
                            for slot in m.SLOTS:
                                lr = tf.get(slot + "Parts")
                                if lr in (None, "None"):
                                    continue
                                lf, lp = W.fields(lr, tp)
                                parts = []
                                for wp in (lf.get("WeightedParts") or []) if lf else []:
                                    wpd = {n: v for n, _, _, v in wp}
                                    wt = m.part_weight(W, wpd, lp, mfg, self.env, "ignore_none")
                                    if wt <= 0:
                                        continue
                                    pf, pp = W.fields(wpd.get("Part"), lp)
                                    r = int(round(m.eval_aid(W, m.sd(pf.get("Rarity")), pp, self.env))) \
                                        if pf is not None and pf.get("Rarity") is not None else 0
                                    parts.append((r, wt))
                                if parts:
                                    slots.append(([r for r, _ in parts], [w for _, w in parts]))
                            mfgs.append((max((mn + mx) / 2, 1e-6), slots))
                            break
                if mfgs:
                    out = (base, mfgs)
        self.grade_cache[k] = out
        return out

    def draw(self, rng: random.Random) -> int:
        entries = self._pool(POOL, CTX)
        while True:
            e = rng.choices(entries, weights=[x[0] for x in entries])[0]
            if e[1] == "pool":
                entries = self._pool(e[2], e[3])
                continue
            base, mfgs = self._grade(e[2], e[3])
            _, slots = rng.choices(mfgs, weights=[x[0] for x in mfgs])[0]
            return base + sum(rng.choices(rs, weights=ws)[0] for rs, ws in slots)


SAMPLERS: dict[tuple, Sampler] = {}


def sampler(preset: str, gs: int, al: int) -> Sampler:
    key = (preset, gs, al)
    if key not in SAMPLERS:
        SAMPLERS[key] = Sampler(PRESETS[preset]["off"], gs, al)
    return SAMPLERS[key]


def pearl_share(w_pearl: float, rest: float, mult: float) -> float:
    return mult * w_pearl / (mult * w_pearl + rest)


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def main():
    rng = random.Random(SEED)
    lines = []
    out = lines.append
    out(f"Loot Rebalanced - Monte Carlo verification ({TRIALS} runs per preset, seed {SEED})")

    # ---- 1. cross-check sampler vs analytic model -----------------------------------------
    out("\n[1] Independent part-by-part sampler vs analytic model (guns, Weapons_All)")
    out(f"{'preset':9} {'lvl':>3} {'AL':>2} | {'sampled W/G/B/P/O %':^36} | {'model W/G/B/P/O %':^36} | max diff")
    worst = 0.0
    for preset in PRESETS:
        for gs, al in ((10, 0), (25, 0), (50, 0), (25, 5), (40, PRESETS[preset]["boss_al"])):
            s = sampler(preset, gs, al)
            n = 20000
            c = Counter(m.band(s.draw(rng)) for _ in range(n))
            samp = {b: c[b] / n for b, _, _ in m.BANDS}
            offs = {NAMES[k]: float(v) for k, v in PRESETS[preset]["off"].items()}
            mod = m.bands_of(m.pool_dist(W, POOL, CTX, m.Env(gs, al, offs), "ignore_none", []))
            keys = ["White", "Green", "Blue", "Purple", "Orange"]
            diff = max(abs(samp[k] - mod[k]) for k in keys) * 100
            worst = max(worst, diff)
            out(f"{preset:9} {gs:3} {al:2} | " + " ".join(f"{100*samp[k]:6.2f}" for k in keys)
                + " | " + " ".join(f"{100*mod[k]:6.2f}" for k in keys) + f" | {diff:.2f}")
    out(f"largest difference: {worst:.2f} percentage points (20,000 samples per row; "
        f"statistical noise is about +/-0.6 points at worst)")

    # ---- 2. player scenarios ----------------------------------------------------------------
    for preset, cfg in PRESETS.items():
        out(f"\n[2] {preset}: {TRIALS} simulated runs")
        # S1: session of 200 enemy guns, item level 25-50, AwesomeLevel 0
        oranges, purples_up, blues_up, whites = [], [], [], []
        for _ in range(TRIALS):
            cnt = Counter()
            for _ in range(200):
                gs = rng.choice((25, 30, 35, 40, 45, 50))
                cnt[m.band(sampler(preset, gs, 0).draw(rng))] += 1
            oranges.append(cnt["Orange"])
            purples_up.append(cnt["Purple"] + cnt["Orange"])
            blues_up.append(cnt["Blue"] + cnt["Purple"] + cnt["Orange"])
            whites.append(cnt["White"])
        out("  S1 200 enemy guns (lvl 25-50): "
            f"white avg {statistics.mean(whites):.0f} | blue+ avg {statistics.mean(blues_up):.1f} | "
            f"purple+ avg {statistics.mean(purples_up):.1f} | orange avg {statistics.mean(oranges):.2f} "
            f"(10th-90th pct {pct(oranges, .1)}-{pct(oranges, .9)}; runs with no orange "
            f"{100*sum(1 for x in oranges if x == 0)/TRIALS:.0f}%)")
        # S2: Crawmerax kills to first Pearl
        p = pearl_share(0.1, 60.0, cfg["pearl"])
        kills = []
        for _ in range(TRIALS):
            k = 0
            while k < 2000:
                k += 1
                if any(rng.random() < p for _ in range(8)):
                    break
            kills.append(k)
        out(f"  S2 Crawmerax kills to first Pearl: median {statistics.median(kills):.0f} | "
            f"90th pct {pct(kills, .9)} | per-gun Pearl chance {100*p:.2f}%")
        # S3: Lance chests (4 guns, long-gun and pistol pools alternating)
        pl, pp = pearl_share(0.1, 240.0, cfg["pearl"]), pearl_share(0.05, 100.0, cfg["pearl"])
        chests = []
        for _ in range(TRIALS):
            c = 0
            while c < 20000:
                c += 1
                if any(rng.random() < (pl if i % 2 == 0 else pp) for i in range(4)):
                    break
            chests.append(c)
        out(f"  S3 Lance chests to first Pearl: median {statistics.median(chests):.0f} | "
            f"90th pct {pct(chests, .9)}")
        # S4: boss / badass guns at level 40 with the AwesomeLevel boost
        al = cfg["boss_al"]
        b_or, b_pu = [], []
        for _ in range(TRIALS):
            cnt = Counter(m.band(sampler(preset, 40, al).draw(rng)) for _ in range(20))
            b_or.append(cnt["Orange"])
            b_pu.append(cnt["Purple"] + cnt["Orange"])
        out(f"  S4 20 boss/badass guns (lvl 40, AwesomeLevel +{al}): purple+ avg "
            f"{statistics.mean(b_pu):.1f} | orange avg {statistics.mean(b_or):.2f}")

    text = "\n".join(lines)
    print(text)
    name = "montecarlo_results.txt" if ONLY == ["Vanilla", "Moderate", "Extreme"] \
        else "montecarlo_results_" + "_".join(ONLY).lower() + ".txt"
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name),
              "w", encoding="utf-8") as fh:
        fh.write(text + "\n")


if __name__ == "__main__":
    main()
