# Loot Rebalanced

Better loot without the grind, for **Borderlands Game of the Year Enhanced** (PC).

A PythonSDK mod that changes the loot data the game actually uses while it runs. Rare parts
show up on guns and gear, Pearls and Eridian weapons drop, bosses and badasses drop better
loot, red chests hold more items and creatures drop loot more often. The early game still plays
like vanilla: rare parts unlock at the same item levels (9, 18 and 22).

Three strengths, switchable at any time: **Light**, **Moderate** (default) and **Extreme**.

<p align="center">
<img src="images/screenshot-1.jpg" alt="Loot Rebalanced" width="70%">
</p>

## Download and install

1. Install the [PythonSDK for Borderlands 1 Enhanced](https://bl-sdk.github.io/willow1-mod-db/) (2.3 or newer)
2. Download `LootRebalanced-3.2a.zip` from [Releases](../../releases)
3. Copy its `sdk_mods` folder into your game folder and choose merge
4. Start the game, open MODS, select Loot Rebalanced and choose Enable

Full details, numbers and options are in [readme.txt](readme.txt).

## Console commands

- `lr_status`: the values the game is using right now; should end with "errors: none"
- `lr_stats`: counts the drops you have seen by colour
- `lr_selftest`: checks the mod's loot level changes on enemies and containers near you;
  should end in PASS

## Repository layout

| Path | What it is |
|---|---|
| `src/LootRebalanced/` | the mod (`__init__.py`, `pyproject.toml`) |
| `build.py` | builds `dist/LootRebalanced.sdkmod` and the release zip (`--install` copies it into the game) |
| `tests/test_logic.py` | offline tests against a mock of the SDK and game objects |
| `model/` | offline loot model and the 500-run Monte Carlo used for every published number |
| `testmod/LRTestTools/` | test-only helper (`lrtest_fri`), never shipped |
| `research/REFERENCE.md` | BL1E modding notes: console, SDK pitfalls, vanilla forced-rarity drops |
| `NOTES.md` | design and verification notes |

The model reads the game's own packages with the small UE3 package parser in `model/tools/`
(you need the game installed).

## License

GPL-3.0, see [LICENSE](LICENSE). Unofficial fan mod, see the [legal notice](LEGAL.md).
