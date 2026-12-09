from .data import ProjectData, compile_assets
from .engine_link import engine_module


class LoadedProject:
    def __init__(self, data, tileset, tiles):
        self.data = data
        self.tileset = tileset
        self.tiles = tiles
        self.tile_width = data.tile_width
        self.tile_height = data.tile_height

    def tilemap_names(self):
        return self.data.tilemap_names()

    def build_tilemap(self, name, chunk_size=16):
        Tilemap = engine_module("tiles.tilemap").Tilemap

        spec = self.data.tilemap(name)
        if spec is None:
            raise KeyError(f"Tilemap '{name}' not found")

        tilemap = Tilemap(
            tileset=self.tileset,
            tile_width=self.tile_width,
            tile_height=self.tile_height,
            map_width=spec.width,
            map_height=spec.height,
            chunk_size=chunk_size,
        )
        for (x, y), asset_name in spec.cells.items():
            tilemap.set_tile(x, y, self.tiles[asset_name])
        return tilemap


def load_project(path):
    Assets = engine_module("files.assets").Assets

    data = ProjectData.load(path)
    tileset = Assets.get_images_from_sheet(data.tileset_path, data.tile_width, data.tile_height)
    return LoadedProject(data, tileset, compile_assets(data))
