import json
import os
from dataclasses import dataclass, field

from ..tiles.tile import Tile
from ..tiles.ruleTile import Neighbor, NeighborCondition, Rule, RuleTile, RuleTransform

FORMAT_VERSION = 1

TARGET_CONDITIONS = (NeighborCondition.SPECIFIC, NeighborCondition.NOT_SPECIFIC)

NEIGHBOR_KEYS = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]


def unique_name(base, taken):
    if base not in taken:
        return base
    index = 2
    while f"{base} {index}" in taken:
        index += 1
    return f"{base} {index}"


@dataclass
class NeighborSpec:
    condition: NeighborCondition
    target: str | None = None

    def clone(self):
        return NeighborSpec(self.condition, self.target)


@dataclass
class RuleSpec:
    result_tile_id: int = 0
    transform: RuleTransform = RuleTransform.NONE
    neighbors: dict = field(default_factory=dict)

    def clone(self):
        return RuleSpec(
            self.result_tile_id,
            self.transform,
            {key: spec.clone() for key, spec in self.neighbors.items()},
        )


@dataclass
class TileSpec:
    name: str
    tile_id: int = 0

    def clone(self, name):
        return TileSpec(name, self.tile_id)


@dataclass
class RuleTileSpec:
    name: str
    default_tile_id: int = 0
    rules: list = field(default_factory=list)

    def clone(self, name):
        return RuleTileSpec(name, self.default_tile_id, [rule.clone() for rule in self.rules])


@dataclass
class TilemapSpec:
    name: str
    width: int
    height: int
    cells: dict = field(default_factory=dict)


@dataclass
class ProjectData:
    tileset_path: str = ""
    tile_width: int = 32
    tile_height: int = 32
    tiles: list = field(default_factory=list)
    rule_tiles: list = field(default_factory=list)
    tilemaps: list = field(default_factory=list)

    def asset(self, name):
        for spec in self.tiles:
            if spec.name == name:
                return spec
        for spec in self.rule_tiles:
            if spec.name == name:
                return spec
        return None

    def asset_names(self):
        return [spec.name for spec in self.tiles] + [spec.name for spec in self.rule_tiles]

    def tilemap(self, name):
        for spec in self.tilemaps:
            if spec.name == name:
                return spec
        return None

    def tilemap_names(self):
        return [spec.name for spec in self.tilemaps]

    def to_dict(self, base_dir=None):
        path = self.tileset_path
        if path and base_dir:
            try:
                path = os.path.relpath(path, base_dir)
            except ValueError:
                pass
        path = path.replace("\\", "/")

        rule_tiles = []
        for spec in self.rule_tiles:
            rules = []
            for index, rule in enumerate(spec.rules):
                neighbors = [
                    {"dx": dx, "dy": dy, "condition": n.condition.name, "target": n.target}
                    for (dx, dy), n in sorted(rule.neighbors.items())
                ]
                rules.append({
                    "priority": index,
                    "result_tile_id": rule.result_tile_id,
                    "transform": int(rule.transform),
                    "neighbors": neighbors,
                })
            rule_tiles.append({
                "name": spec.name,
                "default_tile_id": spec.default_tile_id,
                "rules": rules,
            })

        return {
            "version": FORMAT_VERSION,
            "tileset": {
                "path": path,
                "tile_width": self.tile_width,
                "tile_height": self.tile_height,
            },
            "tiles": [{"name": s.name, "tile_id": s.tile_id} for s in self.tiles],
            "rule_tiles": rule_tiles,
            "tilemaps": [_tilemap_to_dict(spec) for spec in self.tilemaps],
        }

    @classmethod
    def from_dict(cls, raw, base_dir=None):
        tileset = raw.get("tileset", {})
        path = tileset.get("path", "")
        if path and base_dir:
            path = os.path.normpath(os.path.join(base_dir, path))
        data = cls(
            tileset_path=path,
            tile_width=max(1, int(tileset.get("tile_width", 32))),
            tile_height=max(1, int(tileset.get("tile_height", 32))),
        )

        for item in raw.get("tiles", []):
            data.tiles.append(TileSpec(item["name"], int(item.get("tile_id", 0))))

        for item in raw.get("rule_tiles", []):
            spec = RuleTileSpec(item["name"], int(item.get("default_tile_id", 0)))
            ordered = sorted(item.get("rules", []), key=lambda r: r.get("priority", 0))
            for rule_item in ordered:
                rule = RuleSpec(
                    int(rule_item.get("result_tile_id", 0)),
                    RuleTransform(int(rule_item.get("transform", 0)) & 7),
                )
                for n in rule_item.get("neighbors", []):
                    try:
                        condition = NeighborCondition[n["condition"]]
                        key = (int(n["dx"]), int(n["dy"]))
                    except (KeyError, ValueError, TypeError):
                        continue
                    if key not in NEIGHBOR_KEYS:
                        continue
                    rule.neighbors[key] = NeighborSpec(condition, n.get("target"))
                spec.rules.append(rule)
            data.rule_tiles.append(spec)

        names = set(data.asset_names())
        for spec in data.rule_tiles:
            for rule in spec.rules:
                for key in list(rule.neighbors):
                    neighbor = rule.neighbors[key]
                    if neighbor.condition in TARGET_CONDITIONS:
                        if neighbor.target not in names:
                            del rule.neighbors[key]
                    else:
                        neighbor.target = None

        for item in raw.get("tilemaps", []):
            width = max(1, int(item["width"]))
            height = max(1, int(item["height"]))
            spec = TilemapSpec(item["name"], width, height)
            palette = item.get("palette", [])
            for y, row in enumerate(item.get("rows", [])[:height]):
                values = row.split() if isinstance(row, str) else row
                for x, value in enumerate(values[:width]):
                    index = int(value)
                    if 0 <= index < len(palette) and palette[index] in names:
                        spec.cells[(x, y)] = palette[index]
            data.tilemaps.append(spec)

        return data

    def save(self, path):
        base_dir = os.path.dirname(os.path.abspath(path))
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(base_dir), handle, indent=2)

    @classmethod
    def load(cls, path):
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
        return cls.from_dict(raw, os.path.dirname(os.path.abspath(path)))


def _tilemap_to_dict(spec):
    palette = sorted(set(spec.cells.values()))
    index = {name: i for i, name in enumerate(palette)}
    rows = []
    for y in range(spec.height):
        rows.append(" ".join(str(index.get(spec.cells.get((x, y)), -1)) for x in range(spec.width)))
    return {
        "name": spec.name,
        "width": spec.width,
        "height": spec.height,
        "palette": palette,
        "rows": rows,
    }


def compile_assets(data):
    compiled = {}
    for spec in data.tiles:
        compiled[spec.name] = Tile(spec.tile_id)
    for spec in data.rule_tiles:
        compiled[spec.name] = RuleTile(spec.default_tile_id)

    for spec in data.rule_tiles:
        rule_tile = compiled[spec.name]
        for index, rule_spec in enumerate(spec.rules):
            neighbors = []
            for (dx, dy), neighbor in sorted(rule_spec.neighbors.items()):
                target = None
                if neighbor.condition in TARGET_CONDITIONS:
                    target = compiled.get(neighbor.target)
                    if target is None:
                        continue
                neighbors.append(Neighbor(dx, dy, neighbor.condition, target))
            rule_tile.rules.append(
                Rule(index, rule_spec.result_tile_id, neighbors, rule_spec.transform)
            )
    return compiled


class CompiledGrid:
    def __init__(self, spec, compiled):
        self.spec = spec
        self.compiled = compiled

    def get_placed(self, x, y):
        name = self.spec.cells.get((x, y))
        if name is None:
            return None
        return self.compiled.get(name)


def resolve_visual(grid, x, y):
    placed = grid.get_placed(x, y)
    if placed is None:
        return None
    return placed.get_visual(grid, x, y)
