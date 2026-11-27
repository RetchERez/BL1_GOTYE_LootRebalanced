"""Evaluate candidate offsets with the rarity model. Offsets are raw values added to
ValueFormula.Offset (exactly what the mod writes); effective weight added = offset * Multiplier."""
import itertools
import json
import sys

sys.argv = sys.argv[:1]
import os  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rarity_model as m  # noqa: E402

W = m.World()
CTX = W.pk["gd_itempools"]
POOLS = {"guns": "gd_itempools.WeaponPools.Weapons_All"}
NAMES = {3: "Weight_Awesome_3_Uncommoner", 4: "Weight_Awesome_4_Rare",
         5: "Weight_Awesome_5_VeryRare", 6: "Weight_Awesome_6_Legendary"}


def evaluate(offs, levels=(10, 25, 40, 50), als=(0, 5)):
    o = {NAMES[k]: v for k, v in offs.items() if v}
    out = {}
    for al in als:
        for gs in levels:
            d = m.pool_dist(W, POOLS["guns"], CTX, m.Env(gs, al, o), "ignore_none", [])
            out[(al, gs)] = m.bands_of(d)
    return out


def summary(res):
    rows = []
    for (al, gs), b in sorted(res.items()):
        rows.append(f"AL{al} lvl{gs:2}: W {100*b['White']:5.1f} G {100*b['Green']:5.1f} "
                    f"B {100*b['Blue']:5.1f} P {100*b['Purple']:5.2f} O {100*b['Orange']:5.2f}")
    return "\n".join(rows)


if __name__ == "__main__":
    cands = json.loads(open(sys.stdin.fileno()).read()) if not sys.stdin.isatty() else {}
    for name, offs in cands.items():
        offs = {int(k): float(v) for k, v in offs.items()}
        print(f"--- {name} {offs}")
        print(summary(evaluate(offs)))
