from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from ..tiles.ruleTile import NeighborCondition
from .data import NeighborSpec

GREEN = QColor(90, 210, 120)
RED = QColor(235, 90, 90)
BLUE = QColor(90, 150, 240)
GRAY = QColor(170, 170, 185)


class SpritePalette(QWidget):
    sprite_selected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tileset = None
        self.scale = 2
        self.selected = 0
        self._refresh_size()

    def set_tileset(self, tileset):
        self.tileset = tileset
        if tileset is None or tileset.count == 0:
            self.selected = 0
        else:
            self.selected = min(self.selected, tileset.count - 1)
        self._refresh_size()
        self.update()
        self.sprite_selected.emit(self.selected)

    def set_scale(self, scale):
        self.scale = max(1, int(scale))
        self._refresh_size()
        self.update()

    def _cell(self):
        if self.tileset is None:
            return 32, 32
        return self.tileset.tile_width * self.scale, self.tileset.tile_height * self.scale

    def _refresh_size(self):
        tileset = self.tileset
        if tileset is None or tileset.count == 0:
            self.setFixedSize(260, 120)
            return
        cell_w, cell_h = self._cell()
        self.setFixedSize(tileset.columns * cell_w + 1, tileset.rows * cell_h + 1)

    def _index_at(self, pos):
        tileset = self.tileset
        if tileset is None or tileset.count == 0:
            return None
        cell_w, cell_h = self._cell()
        col = int(pos.x() // cell_w)
        row = int(pos.y() // cell_h)
        if 0 <= col < tileset.columns and 0 <= row < tileset.rows:
            return row * tileset.columns + col
        return None

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        index = self._index_at(event.position())
        if index is not None:
            self.selected = index
            self.update()
            self.sprite_selected.emit(index)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(30, 30, 36))
        tileset = self.tileset
        if tileset is None or tileset.count == 0:
            painter.setPen(QColor(160, 160, 170))
            message = tileset.error if tileset is not None and tileset.error else "No tileset loaded"
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, message)
            return

        cell_w, cell_h = self._cell()
        dirty = QRectF(event.rect())
        grid_pen = QPen(QColor(255, 255, 255, 36))
        for index, sprite in enumerate(tileset.sprites):
            row, col = divmod(index, tileset.columns)
            rect = QRectF(col * cell_w, row * cell_h, cell_w, cell_h)
            if not rect.intersects(dirty):
                continue
            painter.drawImage(rect, sprite)
            painter.setPen(grid_pen)
            painter.drawRect(rect)

        row, col = divmod(self.selected, tileset.columns)
        painter.setPen(QPen(QColor(255, 200, 60), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(col * cell_w, row * cell_h, cell_w, cell_h).adjusted(1, 1, -1, -1))


class SpriteField(QWidget):
    assign_requested = Signal()

    def __init__(self, caption, button_text="Use palette selection", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.thumb = QLabel()
        self.thumb.setFixedSize(52, 52)
        self.thumb.setFrameShape(QFrame.Shape.StyledPanel)

        text_layout = QVBoxLayout()
        self.caption = QLabel(caption)
        self.value = QLabel("-")
        self.button = QPushButton(button_text)
        self.button.clicked.connect(lambda: self.assign_requested.emit())
        text_layout.addWidget(self.caption)
        text_layout.addWidget(self.value)
        text_layout.addWidget(self.button)

        layout.addWidget(self.thumb)
        layout.addLayout(text_layout, 1)

    def set_sprite(self, tileset, sprite_id):
        self.thumb.setPixmap(tileset.thumbnail(sprite_id, 48))
        self.value.setText(f"Sprite #{sprite_id}" if sprite_id >= 0 else "No sprite")


class NeighborGrid(QWidget):
    changed = Signal()
    center_clicked = Signal()

    CELL = 60
    CYCLE = [
        None,
        NeighborCondition.THIS,
        NeighborCondition.NOT_THIS,
        NeighborCondition.ANY,
        NeighborCondition.EMPTY,
    ]
    DESCRIPTIONS = {
        NeighborCondition.THIS: "This: the neighbor is the same tile",
        NeighborCondition.NOT_THIS: "Not this: the neighbor is anything else, including empty",
        NeighborCondition.ANY: "Any: the neighbor has some tile",
        NeighborCondition.EMPTY: "Empty: the neighbor has no tile",
        NeighborCondition.SPECIFIC: "Specific: the neighbor is '{target}'",
        NeighborCondition.NOT_SPECIFIC: "Not specific: the neighbor is not '{target}'",
    }

    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project
        self.rule = None
        self._hover = None
        self.setMouseTracking(True)
        size = self.CELL * 3 + 1
        self.setFixedSize(size, size)

    def set_rule(self, rule):
        self.rule = rule
        self.update()

    def _key_at(self, pos):
        col = int(pos.x() // self.CELL)
        row = int(pos.y() // self.CELL)
        if 0 <= col < 3 and 0 <= row < 3:
            return (col - 1, row - 1)
        return None

    def _set(self, key, condition, target=None):
        if self.rule is None:
            return
        if condition is None:
            self.rule.neighbors.pop(key, None)
        else:
            self.rule.neighbors[key] = NeighborSpec(condition, target)
        self.update()
        self.changed.emit()

    def _cycle(self, key):
        current = self.rule.neighbors.get(key)
        condition = current.condition if current else None
        if condition in self.CYCLE:
            index = self.CYCLE.index(condition)
        else:
            index = len(self.CYCLE) - 1
        self._set(key, self.CYCLE[(index + 1) % len(self.CYCLE)])

    def mousePressEvent(self, event):
        key = self._key_at(event.position())
        if key is None or self.rule is None:
            return
        if key == (0, 0):
            if event.button() == Qt.MouseButton.LeftButton:
                self.center_clicked.emit()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._cycle(key)
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_menu(key, event.globalPosition().toPoint())

    def _show_menu(self, key, global_pos):
        menu = QMenu(self)
        entries = [
            ("Ignore", None),
            ("This tile", NeighborCondition.THIS),
            ("Not this tile", NeighborCondition.NOT_THIS),
            ("Any tile", NeighborCondition.ANY),
            ("Empty", NeighborCondition.EMPTY),
        ]
        for label, condition in entries:
            action = menu.addAction(label)
            action.triggered.connect(lambda checked=False, c=condition: self._set(key, c))

        names = self.project.data.asset_names()
        for label, condition in (
            ("Specific tile", NeighborCondition.SPECIFIC),
            ("Not specific tile", NeighborCondition.NOT_SPECIFIC),
        ):
            submenu = menu.addMenu(label)
            submenu.setEnabled(bool(names))
            for name in names:
                action = submenu.addAction(self.project.asset_pixmap(name, 20), name)
                action.triggered.connect(
                    lambda checked=False, c=condition, n=name: self._set(key, c, n)
                )
        menu.exec(global_pos)

    def mouseMoveEvent(self, event):
        key = self._key_at(event.position())
        if key != self._hover:
            self._hover = key
            self.update()

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            key = self._key_at(event.pos())
            text = self._describe(key)
            if text:
                QToolTip.showText(event.globalPos(), text, self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def _describe(self, key):
        if key is None or self.rule is None:
            return ""
        if key == (0, 0):
            return "Result sprite. Click to assign the palette selection."
        spec = self.rule.neighbors.get(key)
        if spec is None:
            return "Ignored. Click to cycle, right-click for more."
        return self.DESCRIPTIONS[spec.condition].format(target=spec.target)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(30, 30, 36))
        for row in range(3):
            for col in range(3):
                key = (col - 1, row - 1)
                rect = QRectF(col * self.CELL, row * self.CELL, self.CELL, self.CELL).adjusted(
                    3, 3, -3, -3
                )
                if key == (0, 0):
                    self._paint_center(painter, rect)
                    continue
                background = QColor(66, 66, 78) if key == self._hover else QColor(52, 52, 60)
                painter.setPen(QPen(QColor(90, 90, 105), 1))
                painter.setBrush(background)
                painter.drawRoundedRect(rect, 4, 4)
                spec = self.rule.neighbors.get(key) if self.rule else None
                if spec is not None:
                    self._paint_condition(painter, rect, spec)

    def _paint_center(self, painter, rect):
        painter.setPen(QPen(QColor(110, 160, 230), 2))
        painter.setBrush(QColor(45, 70, 110))
        painter.drawRoundedRect(rect, 4, 4)
        if self.rule is None:
            return
        image = self.project.tileset.image(self.rule.result_tile_id)
        inner = rect.adjusted(5, 5, -5, -5)
        if image is not None:
            painter.drawImage(inner, image)
        else:
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "?")

    def _paint_condition(self, painter, rect, spec):
        condition = spec.condition
        inner = rect.adjusted(11, 11, -11, -11)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if condition == NeighborCondition.THIS:
            pen = QPen(GREEN, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline([
                QPointF(inner.left(), inner.center().y()),
                QPointF(inner.left() + inner.width() * 0.35, inner.bottom()),
                QPointF(inner.right(), inner.top()),
            ])
        elif condition == NeighborCondition.NOT_THIS:
            pen = QPen(RED, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(inner.topLeft(), inner.bottomRight())
            painter.drawLine(inner.topRight(), inner.bottomLeft())
        elif condition == NeighborCondition.ANY:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(BLUE)
            painter.drawEllipse(inner)
        elif condition == NeighborCondition.EMPTY:
            painter.setPen(QPen(GRAY, 2, Qt.PenStyle.DashLine))
            painter.drawEllipse(inner)
        else:
            target_rect = rect.adjusted(7, 7, -7, -7)
            sprite_id = self.project.preview_sprite_id(spec.target)
            image = self.project.tileset.image(sprite_id) if sprite_id is not None else None
            if image is not None:
                painter.drawImage(target_rect, image)
            else:
                painter.fillRect(target_rect, QColor(120, 40, 120))
            accent = GREEN if condition == NeighborCondition.SPECIFIC else RED
            painter.setPen(QPen(accent, 3))
            painter.drawRect(target_rect)
            if condition == NeighborCondition.NOT_SPECIFIC:
                painter.drawLine(target_rect.topLeft(), target_rect.bottomRight())
