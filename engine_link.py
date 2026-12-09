"""Finds the engine and imports its modules, wherever the editor folder lives."""
import importlib
import os
import sys
from pathlib import Path

ENV_VAR = "TILE_EDITOR_ENGINE"
EDITOR_DIR = Path(__file__).resolve().parent


def is_engine(folder):
    tiles = Path(folder) / "tiles"
    return (tiles / "tile.py").is_file() and (tiles / "ruleTile.py").is_file()


def find_engine_dir():
    override = os.environ.get(ENV_VAR)
    if override:
        folder = Path(override).expanduser().resolve()
        if not is_engine(folder):
            raise ImportError(f"{ENV_VAR}={override} has no tiles/tile.py and tiles/ruleTile.py")
        return folder

    # The editor is inside the engine.
    if is_engine(EDITOR_DIR.parent):
        return EDITOR_DIR.parent

    # Standalone: the engine is inside the editor folder, or next to it.
    for root in (EDITOR_DIR, EDITOR_DIR.parent):
        found = sorted(p for p in root.iterdir() if p.is_dir() and is_engine(p))
        if len(found) == 1:
            return found[0]
        if found:
            names = ", ".join(str(p) for p in found)
            raise ImportError(f"Several engines found ({names}). Set {ENV_VAR} to the one to use.")

    raise ImportError(
        "Engine not found. The editor needs the engine's tiles/ package. "
        f"Put the engine folder next to {EDITOR_DIR}, or set {ENV_VAR} to its path."
    )


def _contains(module, folder):
    return any(Path(p).resolve() == folder for p in getattr(module, "__path__", []))


def _engine_package():
    # Imported as <engine>.<editor>: use the same package the game uses,
    # so Tile and RuleTile are the same classes on both sides.
    parent = __package__.rpartition(".")[0]
    if parent and any(is_engine(p) for p in sys.modules[parent].__path__):
        return parent

    folder = find_engine_dir()

    # The host already imports the engine's folders directly (import tiles...).
    tiles = sys.modules.get("tiles")
    if tiles is not None and _contains(tiles, folder / "tiles"):
        return ""

    if str(folder.parent) not in sys.path:
        sys.path.insert(0, str(folder.parent))
    if str(folder) not in sys.path:
        sys.path.append(str(folder))

    package = importlib.import_module(folder.name)
    if not _contains(package, folder):
        raise ImportError(
            f"Another module named '{folder.name}' hides the engine at {folder}. "
            "Rename the engine folder."
        )
    return folder.name


ENGINE_PACKAGE = _engine_package()


def engine_module(name):
    return importlib.import_module(f"{ENGINE_PACKAGE}.{name}" if ENGINE_PACKAGE else name)


Tile = engine_module("tiles.tile").Tile

_rules = engine_module("tiles.ruleTile")
Neighbor = _rules.Neighbor
NeighborCondition = _rules.NeighborCondition
Rule = _rules.Rule
RuleTile = _rules.RuleTile
RuleTransform = _rules.RuleTransform
