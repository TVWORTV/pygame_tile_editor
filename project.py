from PySide6.QtCore import QObject, Signal

from .data import (
    ProjectData,
    RuleTileSpec,
    TileSpec,
    TilemapSpec,
    compile_assets,
    unique_name,
)
from .tileset import Tileset


class Project(QObject):
    tileset_changed = Signal()
    assets_changed = Signal()
    tilemaps_changed = Signal()
    cells_changed = Signal(str, object)
    dirty_changed = Signal(bool)
    path_changed = Signal()
    history_invalidated = Signal()

    def __init__(self):
        super().__init__()
        self.path = None
        self._dirty = False
        self.data = ProjectData()
        self.tileset = Tileset()
        self.compiled = {}
        self._recompile()

    @property
    def dirty(self):
        return self._dirty

    def _set_dirty(self, value):
        if value != self._dirty:
            self._dirty = value
            self.dirty_changed.emit(value)

    def _recompile(self):
        self.compiled = compile_assets(self.data)

    def _assets_modified(self):
        self._recompile()
        self._set_dirty(True)
        self.assets_changed.emit()

    def reset(self, data, path=None):
        self.data = data
        self.path = path
        self.tileset = Tileset(data.tileset_path, data.tile_width, data.tile_height)
        self._recompile()
        self._set_dirty(False)
        self.history_invalidated.emit()
        self.tileset_changed.emit()
        self.assets_changed.emit()
        self.tilemaps_changed.emit()
        self.path_changed.emit()

    def new_project(self):
        self.reset(ProjectData())

    def open_project(self, path):
        self.reset(ProjectData.load(path), path)

    def save(self, path=None):
        target = path or self.path
        if not target:
            return False
        self.data.save(target)
        self.path = target
        self._set_dirty(False)
        self.path_changed.emit()
        return True

    def set_tileset(self, path, tile_width, tile_height):
        self.data.tileset_path = path
        self.data.tile_width = max(1, int(tile_width))
        self.data.tile_height = max(1, int(tile_height))
        self.tileset = Tileset(path, self.data.tile_width, self.data.tile_height)
        self._set_dirty(True)
        self.tileset_changed.emit()
        self._assets_modified()

    def preview_sprite_id(self, name):
        spec = self.data.asset(name)
        if isinstance(spec, TileSpec):
            return spec.tile_id
        if isinstance(spec, RuleTileSpec):
            return spec.default_tile_id
        return None

    def asset_pixmap(self, name, size=32):
        return self.tileset.thumbnail(self.preview_sprite_id(name) if name else -1, size)

    def touch_assets(self):
        self._assets_modified()

    def add_tile(self, tile_id=0):
        name = unique_name("Tile", set(self.data.asset_names()))
        spec = TileSpec(name, tile_id)
        self.data.tiles.append(spec)
        self._assets_modified()
        return spec

    def add_rule_tile(self, default_tile_id=0):
        name = unique_name("Rule Tile", set(self.data.asset_names()))
        spec = RuleTileSpec(name, default_tile_id)
        self.data.rule_tiles.append(spec)
        self._assets_modified()
        return spec

    def duplicate_asset(self, name):
        spec = self.data.asset(name)
        if spec is None:
            return None
        new_name = unique_name(f"{name} Copy", set(self.data.asset_names()))
        clone = spec.clone(new_name)
        if isinstance(spec, TileSpec):
            self.data.tiles.append(clone)
        else:
            self.data.rule_tiles.append(clone)
        self._assets_modified()
        return clone

    def delete_asset(self, name):
        data = self.data
        data.tiles = [s for s in data.tiles if s.name != name]
        data.rule_tiles = [s for s in data.rule_tiles if s.name != name]
        for tilemap in data.tilemaps:
            for key in [k for k, v in tilemap.cells.items() if v == name]:
                del tilemap.cells[key]
        for spec in data.rule_tiles:
            for rule in spec.rules:
                for key in [k for k, v in rule.neighbors.items() if v.target == name]:
                    del rule.neighbors[key]
        self.history_invalidated.emit()
        self._assets_modified()

    def rename_asset(self, old, new):
        new = new.strip()
        spec = self.data.asset(old)
        if spec is None or not new:
            return False
        if new == old:
            return True
        if new in self.data.asset_names():
            return False
        spec.name = new
        for tilemap in self.data.tilemaps:
            for key, value in list(tilemap.cells.items()):
                if value == old:
                    tilemap.cells[key] = new
        for rule_tile in self.data.rule_tiles:
            for rule in rule_tile.rules:
                for neighbor in rule.neighbors.values():
                    if neighbor.target == old:
                        neighbor.target = new
        self.history_invalidated.emit()
        self._assets_modified()
        return True

    def add_tilemap(self, name, width, height):
        taken = set(self.data.tilemap_names())
        spec = TilemapSpec(unique_name(name.strip() or "Tilemap", taken), width, height)
        self.data.tilemaps.append(spec)
        self._set_dirty(True)
        self.tilemaps_changed.emit()
        return spec

    def delete_tilemap(self, name):
        self.data.tilemaps = [t for t in self.data.tilemaps if t.name != name]
        self._set_dirty(True)
        self.history_invalidated.emit()
        self.tilemaps_changed.emit()

    def rename_tilemap(self, old, new):
        new = new.strip()
        spec = self.data.tilemap(old)
        if spec is None or not new:
            return False
        if new == old:
            return True
        if new in self.data.tilemap_names():
            return False
        spec.name = new
        self._set_dirty(True)
        self.history_invalidated.emit()
        self.tilemaps_changed.emit()
        return True

    def resize_tilemap(self, name, width, height):
        spec = self.data.tilemap(name)
        if spec is None:
            return
        spec.width = width
        spec.height = height
        spec.cells = {k: v for k, v in spec.cells.items() if k[0] < width and k[1] < height}
        self._set_dirty(True)
        self.history_invalidated.emit()
        self.tilemaps_changed.emit()

    def apply_cells(self, name, changes):
        spec = self.data.tilemap(name)
        if spec is None:
            return {}
        diff = {}
        for (x, y), new in changes.items():
            if not (0 <= x < spec.width and 0 <= y < spec.height):
                continue
            old = spec.cells.get((x, y))
            if old == new:
                continue
            if new is None:
                del spec.cells[(x, y)]
            else:
                spec.cells[(x, y)] = new
            diff[(x, y)] = (old, new)
        if diff:
            self._set_dirty(True)
            self.cells_changed.emit(name, list(diff.keys()))
        return diff
