# Tile Editor

PySide6 GUI for building tilemaps with the engine's `Tile` and `RuleTile` classes.

## Setup

Place this folder inside the engine package (next to `tiles/`, `files/`, ...), then:

    pip install PySide6
    python -m engine.tile_editor [project.tileproj]

Run it from the directory that contains the engine folder (use your actual folder name instead of `engine`).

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
