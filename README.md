# Tile Editor

PySide6 GUI for building tilemaps with the engine's `Tile` and `RuleTile` classes.

## Setup

    pip install PySide6 pygame

The editor uses the engine's `Tile` and `RuleTile` classes, so the engine must be on disk. Replace `engine` and `tile_editor` below with your folder names.

| Where you are | Layout | Command |
| --- | --- | --- |
| This repo | engine folder next to the repo (or inside it) | `python __main__.py [project.tileproj]` |
| Engine folder | `engine/tile_editor/` | `python tile_editor [project.tileproj]` |
| Game folder | `game/engine/tile_editor/` | `python -m engine.tile_editor [project.tileproj]` |

If the engine is somewhere else, set `TILE_EDITOR_ENGINE` to its path:

    TILE_EDITOR_ENGINE=/path/to/engine python __main__.py        # macOS / Linux
    $env:TILE_EDITOR_ENGINE="C:\path\to\engine"; python __main__.py   # Windows PowerShell

## Assets tab

- Load a tileset image and set the tile size (sprite ids are row-major, matching `Assets.get_images_from_sheet`).
- New Tile / New Rule Tile. Pick a sprite in the palette, then use "Use palette selection".
- Rule tiles: add rules, pick the result sprite, set Rotate / Flip flags (`RuleTransform`).
- Neighbor grid: left click cycles ignore, this, not this, any, empty. Right click offers specific / not specific tile.
- Rules are evaluated top to bottom; Up/Down changes priority.

## Tilemaps tab

- New / Rename / Resize / Delete tilemaps.
- Pick a tile or rule tile as brush. Tools: Brush (B), Eraser (E), Rectangle (R), Fill (F), Picker (I).
- Right mouse erases, middle mouse pans, wheel zooms. Ctrl+Z / Ctrl+Y undo and redo.

## Using a project in the game

    from engine.tile_editor.runtime import load_project

    project = load_project("level.tileproj")
    tilemap = project.build_tilemap("Level")
    scene.addobj(tilemap)

`load_project` must run after `pygame.display.set_mode` because it uses `Assets`.
Rule tiles are the same `RuleTile` objects the engine already uses, so runtime output matches the editor preview.

## Notes

- Neighbor conditions are limited to the 8 surrounding cells, because `Tilemap` only marks the 3x3 area dirty on a change.
- Tileset paths are stored relative to the project file.
