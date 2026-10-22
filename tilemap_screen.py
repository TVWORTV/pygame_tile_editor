import math

from PySide6.QtCore import QLineF, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QUndoCommand
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .data import CompiledGrid, RuleTileSpec, TileSpec, resolve_visual

CHUNK = 16
MIN_ZOOM = 0.05
MAX_ZOOM = 32.0

TOOL_BRUSH = "brush"
TOOL_ERASER = "eraser"
TOOL_RECT = "rect"
TOOL_FILL = "fill"
TOOL_PICKER = "picker"


class SetCellsCommand(QUndoCommand):
    def __init__(self, project, tilemap_name, changes, text):
        super().__init__(text)
        self.project = project
        self.tilemap_name = tilemap_name
        self.changes = dict(changes)
        self._skip_first = True

    def redo(self):
        if self._skip_first:
            self._skip_first = False
            return
        self.project.apply_cells(
            self.tilemap_name, {cell: new for cell, (old, new) in self.changes.items()}
        )

    def undo(self):
        self.project.apply_cells(
            self.tilemap_name, {cell: old for cell, (old, new) in self.changes.items()}
        )


def line_cells(a, b):
    x0, y0 = a
    x1, y1 = b
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    step_x = 1 if x0 < x1 else -1
    step_y = 1 if y0 < y1 else -1
    error = dx + dy
    cells = []
    while True:
        cells.append((x0, y0))
        if x0 == x1 and y0 == y1:
            break
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x0 += step_x
        if doubled <= dx:
            error += dx
            y0 += step_y
    return cells


class TilemapCanvas(QWidget):
    brush_picked = Signal(str)
    hover_changed = Signal(str)
    zoom_changed = Signal(float)

    def __init__(self, project, undo_stack, parent=None):
        super().__init__(parent)
        self.project = project
        self.undo_stack = undo_stack
        self.tilemap_name = None
        self.brush = None
        self.tool = TOOL_BRUSH
        self.zoom = 1.0
        self.offset = QPointF(20, 20)
        self.show_grid = True
        self._chunks = {}
        self._hover = None
        self._drag = None
        self._needs_fit = False
        self.setMouseTracking(True)
        self.setMinimumSize(300, 300)

        project.cells_changed.connect(self._on_cells_changed)
        project.assets_changed.connect(self._on_assets_changed)
        project.tilemaps_changed.connect(self._on_tilemaps_changed)

    @property
    def spec(self):
        if self.tilemap_name is None:
            return None
        return self.project.data.tilemap(self.tilemap_name)

    def _tile_size(self):
        tileset = self.project.tileset
        return tileset.tile_width, tileset.tile_height

    def set_tilemap(self, name, fit=True):
        if name == self.tilemap_name and self.spec is not None:
            self.update()
            return
        self.tilemap_name = name
        self._chunks.clear()
        self._drag = None
        self._hover = None
        if fit:
            self._needs_fit = True
        self.update()

    def set_brush(self, name):
        self.brush = name
        self.update()

    def set_tool(self, tool):
        self.tool = tool
        self.update()

    def set_show_grid(self, value):
        self.show_grid = value
        self.update()

    def _on_assets_changed(self):
        self._chunks.clear()
        if self.brush is not None and self.project.data.asset(self.brush) is None:
            self.brush = None
        self.update()

    def _on_tilemaps_changed(self):
        self._chunks.clear()
        if self.tilemap_name is not None and self.spec is None:
            self.tilemap_name = None
            self._drag = None
        self.update()

    def _on_cells_changed(self, name, coords):
        if name != self.tilemap_name:
            return
        dirty = set()
        for x, y in coords:
            for ny in (y - 1, y, y + 1):
                for nx in (x - 1, x, x + 1):
                    dirty.add((nx // CHUNK, ny // CHUNK))
        for key in dirty:
            self._chunks.pop(key, None)
        self.update()

    def fit(self):
        spec = self.spec
        if spec is None:
            return
        tile_w, tile_h = self._tile_size()
        map_w = spec.width * tile_w
        map_h = spec.height * tile_h
        zoom = min(max(50, self.width() - 40) / map_w, max(50, self.height() - 40) / map_h)
        if zoom >= 1:
            zoom = float(math.floor(zoom))
        self.zoom = min(MAX_ZOOM, max(MIN_ZOOM, zoom))
        self.offset = QPointF(
            (self.width() - map_w * self.zoom) / 2, (self.height() - map_h * self.zoom) / 2
        )
        self.zoom_changed.emit(self.zoom)
        self.update()

    def zoom_by(self, factor):
        self._zoom_at(QPointF(self.width() / 2, self.height() / 2), factor)

    def _zoom_at(self, pos, factor):
        new_zoom = min(MAX_ZOOM, max(MIN_ZOOM, self.zoom * factor))
        factor = new_zoom / self.zoom
        self.offset = pos - (pos - self.offset) * factor
        self.zoom = new_zoom
        self.zoom_changed.emit(self.zoom)
        self.update()

    def _cell_at(self, pos):
        tile_w, tile_h = self._tile_size()
        x = math.floor((pos.x() - self.offset.x()) / (tile_w * self.zoom))
        y = math.floor((pos.y() - self.offset.y()) / (tile_h * self.zoom))
        return (x, y)

    def _in_bounds(self, cell):
        spec = self.spec
        return spec is not None and 0 <= cell[0] < spec.width and 0 <= cell[1] < spec.height

    def _cell_rect(self, cell):
        tile_w, tile_h = self._tile_size()
        cell_w = tile_w * self.zoom
        cell_h = tile_h * self.zoom
        return QRectF(
            self.offset.x() + cell[0] * cell_w,
            self.offset.y() + cell[1] * cell_h,
            cell_w,
            cell_h,
        )

    def _chunk_image(self, cx, cy):
        key = (cx, cy)
        cached = self._chunks.get(key)
        if cached is not None:
            return cached
        spec = self.spec
        tileset = self.project.tileset
        tile_w, tile_h = self._tile_size()
        image = QImage(CHUNK * tile_w, CHUNK * tile_h, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        grid = CompiledGrid(spec, self.project.compiled)
        for ty in range(cy * CHUNK, min((cy + 1) * CHUNK, spec.height)):
            for tx in range(cx * CHUNK, min((cx + 1) * CHUNK, spec.width)):
                if (tx, ty) not in spec.cells:
                    continue
                visual = resolve_visual(grid, tx, ty)
                if visual is None:
                    continue
                local_x = (tx - cx * CHUNK) * tile_w
                local_y = (ty - cy * CHUNK) * tile_h
                sprite = tileset.image(
                    visual.sprite_id, visual.rotation, visual.flip_h, visual.flip_v
                )
                if sprite is None:
                    painter.fillRect(local_x, local_y, tile_w, tile_h, QColor(120, 40, 120))
                else:
                    painter.drawImage(local_x, local_y, sprite)
        painter.end()
        self._chunks[key] = image
        return image

    def _brush_image(self):
        if self.brush is None:
            return None
        sprite_id = self.project.preview_sprite_id(self.brush)
        if sprite_id is None:
            return None
        return self.project.tileset.image(sprite_id)

    def paintEvent(self, event):
        if self._needs_fit:
            self._needs_fit = False
            self.fit()

        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(24, 24, 29))
        spec = self.spec
        if spec is None:
            painter.setPen(QColor(150, 150, 165))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Create or select a tilemap on the left",
            )
            return

        tile_w, tile_h = self._tile_size()
        cell_w = tile_w * self.zoom
        cell_h = tile_h * self.zoom
        ox = self.offset.x()
        oy = self.offset.y()
        map_rect = QRectF(ox, oy, spec.width * cell_w, spec.height * cell_h)
        painter.fillRect(map_rect, QColor(40, 40, 50))

        chunk_w = CHUNK * cell_w
        chunk_h = CHUNK * cell_h
        max_cx = math.ceil(spec.width / CHUNK) - 1
        max_cy = math.ceil(spec.height / CHUNK) - 1
        first_cx = max(0, math.floor(-ox / chunk_w))
        last_cx = min(max_cx, math.floor((self.width() - ox) / chunk_w))
        first_cy = max(0, math.floor(-oy / chunk_h))
        last_cy = min(max_cy, math.floor((self.height() - oy) / chunk_h))
        for cy in range(first_cy, last_cy + 1):
            for cx in range(first_cx, last_cx + 1):
                image = self._chunk_image(cx, cy)
                painter.drawImage(
                    QRectF(ox + cx * chunk_w, oy + cy * chunk_h, chunk_w, chunk_h), image
                )

        if self.show_grid and cell_w >= 6 and cell_h >= 6:
            painter.setPen(QPen(QColor(255, 255, 255, 38), 1))
            col_start = max(0, math.floor(-ox / cell_w))
            col_end = min(spec.width, math.ceil((self.width() - ox) / cell_w))
            row_start = max(0, math.floor(-oy / cell_h))
            row_end = min(spec.height, math.ceil((self.height() - oy) / cell_h))
            top = max(oy, 0)
            bottom = min(oy + spec.height * cell_h, self.height())
            left = max(ox, 0)
            right = min(ox + spec.width * cell_w, self.width())
            for col in range(col_start, col_end + 1):
                x = ox + col * cell_w
                painter.drawLine(QLineF(x, top, x, bottom))
            for row in range(row_start, row_end + 1):
                y = oy + row * cell_h
                painter.drawLine(QLineF(left, y, right, y))

        painter.setPen(QPen(QColor(190, 190, 215), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(map_rect)
        self._paint_overlay(painter)

    def _paint_overlay(self, painter):
        drag = self._drag
        if drag is not None and drag["mode"] == "rect":
            cells = self._rect_cells(drag["start"], drag["end"])
            if cells:
                xs = [c[0] for c in cells]
                ys = [c[1] for c in cells]
                top_left = self._cell_rect((min(xs), min(ys)))
                bottom_right = self._cell_rect((max(xs), max(ys)))
                rect = top_left.united(bottom_right)
                color = QColor(255, 90, 90) if drag["value"] is None else QColor(255, 220, 80)
                fill = QColor(color)
                fill.setAlpha(50)
                painter.setPen(QPen(color, 2))
                painter.setBrush(fill)
                painter.drawRect(rect)
            return

        cell = self._hover
        if cell is None or not self._in_bounds(cell):
            return
        rect = self._cell_rect(cell)
        if self.tool in (TOOL_BRUSH, TOOL_RECT, TOOL_FILL):
            image = self._brush_image()
            if image is not None:
                painter.setOpacity(0.6)
                painter.drawImage(rect, image)
                painter.setOpacity(1.0)
        color = QColor(255, 90, 90) if self.tool == TOOL_ERASER else QColor(255, 220, 80)
        painter.setPen(QPen(color, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect.adjusted(1, 1, -1, -1))

    def _rect_cells(self, start, end):
        spec = self.spec
        if spec is None:
            return []
        x0 = max(0, min(start[0], end[0]))
        x1 = min(spec.width - 1, max(start[0], end[0]))
        y0 = max(0, min(start[1], end[1]))
        y1 = min(spec.height - 1, max(start[1], end[1]))
        return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self._zoom_at(event.position(), 1.15 ** (delta / 120))

    def leaveEvent(self, event):
        self._hover = None
        self.hover_changed.emit("")
        self.update()

    def mousePressEvent(self, event):
        button = event.button()
        pos = event.position()
        if button == Qt.MouseButton.MiddleButton:
            self._drag = {"mode": "pan", "button": button, "last": pos}
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if self.spec is None or button not in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            return

        cell = self._cell_at(pos)
        if self.tool == TOOL_PICKER:
            if button == Qt.MouseButton.LeftButton:
                self._pick(cell)
            return

        erase = button == Qt.MouseButton.RightButton or self.tool == TOOL_ERASER
        value = None if erase else self.brush
        if value is None and not erase:
            return

        if self.tool in (TOOL_BRUSH, TOOL_ERASER):
            self._drag = {
                "mode": "paint",
                "button": button,
                "value": value,
                "last": cell,
                "changes": {},
            }
            self._paint_cells(self._drag, [cell])
        elif self.tool == TOOL_RECT:
            self._drag = {"mode": "rect", "button": button, "value": value, "start": cell, "end": cell}
        elif self.tool == TOOL_FILL:
            self._flood_fill(cell, value)
        self.update()

    def mouseMoveEvent(self, event):
        pos = event.position()
        cell = self._cell_at(pos)
        if cell != self._hover:
            self._hover = cell
            self.hover_changed.emit(self._describe_cell(cell))
        drag = self._drag
        if drag is not None:
            if drag["mode"] == "pan":
                self.offset = self.offset + (pos - drag["last"])
                drag["last"] = pos
            elif drag["mode"] == "paint":
                self._paint_cells(drag, line_cells(drag["last"], cell))
                drag["last"] = cell
            elif drag["mode"] == "rect":
                drag["end"] = cell
        self.update()

    def mouseReleaseEvent(self, event):
        drag = self._drag
        if drag is None or event.button() != drag["button"]:
            return
        self._drag = None
        self.unsetCursor()
        if drag["mode"] == "rect":
            changes = {cell: drag["value"] for cell in self._rect_cells(drag["start"], drag["end"])}
            diff = self.project.apply_cells(self.tilemap_name, changes)
            self._push(diff, "Rectangle")
        elif drag["mode"] == "paint":
            self._push(drag["changes"], "Erase" if drag["value"] is None else "Paint")
        self.update()

    def _describe_cell(self, cell):
        if not self._in_bounds(cell):
            return ""
        name = self.spec.cells.get(cell)
        return f"({cell[0]}, {cell[1]})   {name if name else 'empty'}"

    def _paint_cells(self, drag, cells):
        diff = self.project.apply_cells(
            self.tilemap_name, {cell: drag["value"] for cell in cells}
        )
        for cell, (old, new) in diff.items():
            if cell in drag["changes"]:
                drag["changes"][cell] = (drag["changes"][cell][0], new)
            else:
                drag["changes"][cell] = (old, new)

    def _push(self, changes, text):
        effective = {cell: pair for cell, pair in changes.items() if pair[0] != pair[1]}
        if effective:
            self.undo_stack.push(SetCellsCommand(self.project, self.tilemap_name, effective, text))

    def _pick(self, cell):
        if not self._in_bounds(cell):
            return
        name = self.spec.cells.get(cell)
        if name is not None:
            self.brush = name
            self.brush_picked.emit(name)
            self.update()

    def _flood_fill(self, start, value):
        spec = self.spec
        if not self._in_bounds(start):
            return
        target = spec.cells.get(start)
        if target == value:
            return
        stack = [start]
        seen = set()
        changes = {}
        while stack:
            cell = stack.pop()
            if cell in seen:
                continue
            seen.add(cell)
            if not self._in_bounds(cell) or spec.cells.get(cell) != target:
                continue
            changes[cell] = value
            x, y = cell
            stack.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
        diff = self.project.apply_cells(self.tilemap_name, changes)
        self._push(diff, "Fill")


class TilemapDialog(QDialog):
    def __init__(self, parent, title, name, width, height, name_editable=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        form = QFormLayout(self)
        self.name_edit = QLineEdit(name)
        self.name_edit.setEnabled(name_editable)
        self.width_spin = QSpinBox()
        self.height_spin = QSpinBox()
        for spin, value in ((self.width_spin, width), (self.height_spin, height)):
            spin.setRange(1, 2048)
            spin.setValue(value)
        form.addRow("Name", self.name_edit)
        form.addRow("Width (tiles)", self.width_spin)
        form.addRow("Height (tiles)", self.height_spin)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return self.name_edit.text().strip(), self.width_spin.value(), self.height_spin.value()


class TilemapScreen(QWidget):
    def __init__(self, project, undo_stack, parent=None):
        super().__init__(parent)
        self.project = project
        self.canvas = TilemapCanvas(project, undo_stack)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_left())
        splitter.addWidget(self._build_center())
        splitter.addWidget(self._build_right())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([240, 900, 260])

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(splitter)

        self.canvas.brush_picked.connect(self._select_brush)
        self.canvas.hover_changed.connect(self.cursor_label.setText)
        self.canvas.zoom_changed.connect(lambda z: self.zoom_label.setText(f"{round(z * 100)}%"))
        project.tilemaps_changed.connect(self._rebuild_tilemap_list)
        project.assets_changed.connect(self._rebuild_brush_list)
        self._rebuild_tilemap_list()
        self._rebuild_brush_list()

    def _build_left(self):
        box = QGroupBox("Tilemaps")
        layout = QVBoxLayout(box)
        self.tilemap_list = QListWidget()
        self.tilemap_list.currentRowChanged.connect(self._on_tilemap_row_changed)
        layout.addWidget(self.tilemap_list)

        new_button = QPushButton("New Tilemap...")
        new_button.clicked.connect(self._new_tilemap)
        layout.addWidget(new_button)
        row = QHBoxLayout()
        for text, slot in (
            ("Rename", self._rename_tilemap),
            ("Resize", self._resize_tilemap),
            ("Delete", self._delete_tilemap),
        ):
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, s=slot: s())
            row.addWidget(button)
        layout.addLayout(row)
        return box

    def _build_center(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        toolbar = QHBoxLayout()
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        for tool, text, shortcut in (
            (TOOL_BRUSH, "Brush", "B"),
            (TOOL_ERASER, "Eraser", "E"),
            (TOOL_RECT, "Rectangle", "R"),
            (TOOL_FILL, "Fill", "F"),
            (TOOL_PICKER, "Picker", "I"),
        ):
            button = QToolButton()
            button.setText(text)
            button.setCheckable(True)
            button.setShortcut(shortcut)
            button.setToolTip(f"{text} ({shortcut})")
            button.setChecked(tool == TOOL_BRUSH)
            button.clicked.connect(lambda checked=False, t=tool: self.canvas.set_tool(t))
            self.tool_group.addButton(button)
            toolbar.addWidget(button)

        toolbar.addStretch(1)
        zoom_out = QToolButton()
        zoom_out.setText("-")
        zoom_out.clicked.connect(lambda: self.canvas.zoom_by(1 / 1.25))
        zoom_in = QToolButton()
        zoom_in.setText("+")
        zoom_in.clicked.connect(lambda: self.canvas.zoom_by(1.25))
        fit = QToolButton()
        fit.setText("Fit")
        fit.clicked.connect(self.canvas.fit)
        grid = QToolButton()
        grid.setText("Grid")
        grid.setCheckable(True)
        grid.setChecked(True)
        grid.toggled.connect(self.canvas.set_show_grid)
        self.zoom_label = QLabel("100%")
        self.zoom_label.setMinimumWidth(48)
        for widget in (zoom_out, self.zoom_label, zoom_in, fit, grid):
            toolbar.addWidget(widget)
        layout.addLayout(toolbar)

        layout.addWidget(self.canvas, 1)

        status = QHBoxLayout()
        self.cursor_label = QLabel("")
        hint = QLabel("Left: paint   Right: erase   Middle drag: pan   Wheel: zoom")
        hint.setStyleSheet("color: #9a9aa8;")
        status.addWidget(self.cursor_label)
        status.addStretch(1)
        status.addWidget(hint)
        layout.addLayout(status)
        return panel

    def _build_right(self):
        box = QGroupBox("Brush")
        layout = QVBoxLayout(box)
        self.brush_label = QLabel("No brush selected")
        self.brush_list = QListWidget()
        self.brush_list.setIconSize(QSize(32, 32))
        self.brush_list.currentRowChanged.connect(self._on_brush_row_changed)
        layout.addWidget(self.brush_label)
        layout.addWidget(self.brush_list, 1)
        return box

    def _rebuild_tilemap_list(self):
        names = self.project.data.tilemap_names()
        current = self.canvas.tilemap_name
        if current not in names:
            current = names[0] if names else None
        self.tilemap_list.blockSignals(True)
        self.tilemap_list.clear()
        for spec in self.project.data.tilemaps:
            item = QListWidgetItem(f"{spec.name}    ({spec.width} x {spec.height})")
            item.setData(Qt.ItemDataRole.UserRole, spec.name)
            self.tilemap_list.addItem(item)
        self.tilemap_list.blockSignals(False)
        self._select_tilemap(current)

    def _select_tilemap(self, name):
        row = -1
        for index in range(self.tilemap_list.count()):
            if self.tilemap_list.item(index).data(Qt.ItemDataRole.UserRole) == name:
                row = index
                break
        self.tilemap_list.blockSignals(True)
        self.tilemap_list.setCurrentRow(row)
        self.tilemap_list.blockSignals(False)
        self.canvas.set_tilemap(name)

    def _current_tilemap(self):
        item = self.tilemap_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _on_tilemap_row_changed(self, row):
        self.canvas.set_tilemap(self._current_tilemap())

    def _rebuild_brush_list(self):
        current = self.canvas.brush
        names = self.project.data.asset_names()
        self.brush_list.blockSignals(True)
        self.brush_list.clear()
        for spec in self.project.data.tiles:
            self._add_brush_item(spec.name, "Tile")
        for spec in self.project.data.rule_tiles:
            self._add_brush_item(spec.name, "Rule Tile")
        self.brush_list.blockSignals(False)
        if current not in names:
            current = names[0] if names else None
        self._select_brush(current)

    def _add_brush_item(self, name, kind):
        item = QListWidgetItem(QIcon(self.project.asset_pixmap(name, 32)), f"{name}    ({kind})")
        item.setData(Qt.ItemDataRole.UserRole, name)
        self.brush_list.addItem(item)

    def _select_brush(self, name):
        row = -1
        for index in range(self.brush_list.count()):
            if self.brush_list.item(index).data(Qt.ItemDataRole.UserRole) == name:
                row = index
                break
        self.brush_list.blockSignals(True)
        self.brush_list.setCurrentRow(row)
        self.brush_list.blockSignals(False)
        self.canvas.set_brush(name)
        self.brush_label.setText(f"Brush: {name}" if name else "No brush selected")

    def _on_brush_row_changed(self, row):
        item = self.brush_list.item(row)
        self._select_brush(item.data(Qt.ItemDataRole.UserRole) if item is not None else None)

    def _new_tilemap(self):
        dialog = TilemapDialog(self, "New Tilemap", "Tilemap", 30, 20)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name, width, height = dialog.values()
        spec = self.project.add_tilemap(name or "Tilemap", width, height)
        self._select_tilemap(spec.name)

    def _rename_tilemap(self):
        name = self._current_tilemap()
        if name is None:
            return
        new, accepted = QInputDialog.getText(self, "Rename", "New name:", text=name)
        if not accepted:
            return
        if not self.project.rename_tilemap(name, new):
            QMessageBox.warning(self, "Rename", "That name is empty or already in use.")
            return
        self._select_tilemap(new.strip())

    def _resize_tilemap(self):
        name = self._current_tilemap()
        spec = self.project.data.tilemap(name) if name else None
        if spec is None:
            return
        dialog = TilemapDialog(self, "Resize Tilemap", spec.name, spec.width, spec.height, False)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        _, width, height = dialog.values()
        if (width < spec.width or height < spec.height) and QMessageBox.question(
            self, "Resize", "Shrinking removes tiles outside the new bounds. Continue?"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.project.resize_tilemap(name, width, height)
        self.canvas.fit()

    def _delete_tilemap(self):
        name = self._current_tilemap()
        if name is None:
            return
        answer = QMessageBox.question(self, "Delete", f"Delete tilemap '{name}'?")
        if answer == QMessageBox.StandardButton.Yes:
            self.project.delete_tilemap(name)
