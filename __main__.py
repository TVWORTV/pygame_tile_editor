import importlib
import sys
from pathlib import Path


def _package_name():
    """Package name to use when started by path (python __main__.py)."""
    editor = Path(__file__).resolve().parent

    # Running by path puts the editor folder on sys.path, which would expose
    # data.py, project.py, etc. as top-level modules. Remove it.
    sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != editor]

    tiles = editor.parent / "tiles"
    if (tiles / "tile.py").is_file() and (tiles / "ruleTile.py").is_file():
        root, name = editor.parent.parent, f"{editor.parent.name}.{editor.name}"
    else:
        root, name = editor.parent, editor.name
    sys.path.insert(0, str(root))
    return name


if __name__ == "__main__":
    package = __package__ or _package_name()
    importlib.import_module(f"{package}.app").main()
