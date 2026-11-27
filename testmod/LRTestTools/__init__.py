"""LR Test Tools: a test-only helper for Loot Rebalanced. NOT part of the release.

Simulates a Find Rare Items class mod (Lilith's Catalyst / Mordecai's Scavenger) on any
character by making Loot Rebalanced see a bonus of N, so the enemy and container side of the
fix can be checked in game without the class mod.

Console:
  lrtest_fri 3   Loot Rebalanced sees a +3 Find Rare Items bonus
  lrtest_fri 0   back to the real value; reporting stops

It also prints what Loot Rebalanced's real equipped-item read finds on you. While active, every
enemy death and every container you use prints its loot level. Property reads only; no game
functions are called and nothing is written to your character.
"""
import sys
from typing import Any

from mods_base import build_mod, command, get_pc, hook
from unrealsdk.hooks import Type

TAG = "[LR Test]"
_state: dict[str, Any] = {"orig": None, "bonus": 0}


def _lr() -> Any:
    for mod in list(sys.modules.values()):
        if hasattr(mod, "player_find_rare") and hasattr(mod, "find_rare_bonus"):
            return mod
    return None


def _name(obj: Any) -> str:
    try:
        return str(obj.Name)
    except Exception:  # noqa: BLE001
        return "?"


@hook("WillowGame.WillowAIPawn:Died", Type.POST)
def _on_died(obj: Any, _args: Any, _ret: Any, _func: Any) -> None:
    try:
        defn = obj.BalanceDefinitionState.BalanceDefinition
        print(f"{TAG} {_name(defn)} died at loot level {int(obj.AwesomeLevel)}")
    except Exception as ex:  # noqa: BLE001
        print(f"{TAG} death report failed: {type(ex).__name__}: {ex}")


@hook("WillowGame.WillowInteractiveObject:UsedBy", Type.POST)
def _on_used(obj: Any, _args: Any, _ret: Any, _func: Any) -> None:
    try:
        if _name(obj.Class) != "WillowInteractiveObject":
            return
        print(f"{TAG} {_name(obj.InteractiveObjectDefinition)} used at loot level {int(obj.AwesomeLevel)}")
    except Exception as ex:  # noqa: BLE001
        print(f"{TAG} container report failed: {type(ex).__name__}: {ex}")


def _restore() -> None:
    lr = _lr()
    if lr is not None and _state["orig"] is not None:
        lr.find_rare_bonus = _state["orig"]
    _state.update(orig=None, bonus=0)


@command("lrtest_fri", description="Test only: lrtest_fri 3 makes Loot Rebalanced see a +3 Find Rare "
                                   "Items bonus; lrtest_fri 0 undoes it.")
def cmd_fri(args: Any) -> None:
    pc = get_pc()
    lr = _lr()
    if pc is None or pc.Pawn is None:
        print(f"{TAG} load into the game world first.")
        return
    if lr is None:
        print(f"{TAG} Loot Rebalanced is not loaded.")
        return
    try:
        n = max(0, int(args.amount))
    except (TypeError, ValueError):
        print(f"{TAG} usage: lrtest_fri 3  (or lrtest_fri 0 to undo)")
        return
    try:
        real = lr.player_find_rare(pc.Pawn)
        print(f"{TAG} real Find Rare Items from your equipped items: {real}")
    except Exception as ex:  # noqa: BLE001
        print(f"{TAG} real read failed: {type(ex).__name__}: {ex}")
    if n == 0:
        _restore()
        _on_died.disable()
        _on_used.disable()
        print(f"{TAG} off; Loot Rebalanced uses the real value again")
        return
    if _state["orig"] is None:
        _state["orig"] = lr.find_rare_bonus
    lr.find_rare_bonus = lambda: n
    _state["bonus"] = n
    _on_died.enable()
    _on_used.enable()
    print(f"{TAG} Loot Rebalanced now sees +{n} Find Rare Items; kill enemies or open containers "
          f"and watch for {TAG} lines; lrtest_fri 0 to undo")


cmd_fri.add_argument("amount", nargs="?", default="")

build_mod(hooks=[], commands=[], on_disable=_restore)
cmd_fri.enable()
