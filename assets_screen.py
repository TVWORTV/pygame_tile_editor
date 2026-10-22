from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..tiles.ruleTile import RuleTransform
from .data import RuleSpec, RuleTileSpec, TileSpec
from .widgets import NeighborGrid, SpriteField, SpritePalette


class TileInspector(QWidget):
    def __init__(self, project, get_sprite, parent=None):
        super().__init__(parent)
        self.project = project
        self.get_sprite = get_sprite
        self.spec = None

        layout = QVBoxLayout(self)
        self.title = QLabel()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.field = SpriteField("Sprite")
        self.field.assign_requested.connect(self._assign)
        layout.addWidget(self.title)
        layout.addWidget(self.field)
        layout.addStretch(1)

    def set_spec(self, spec):
        self.spec = spec
        self.refresh()

    def refresh(self):
        if self.spec is None:
            return
        self.title.setText(f"Tile: {self.spec.name}")
        self.field.set_sprite(self.project.tileset, self.spec.tile_id)

    def _assign(self):
        if self.spec is None:
            return
        sprite_id = self.get_sprite()
        if sprite_id != self.spec.tile_id:
            self.spec.tile_id = sprite_id
            self.project.touch_assets()


class RuleTileInspector(QWidget):
    def __init__(self, project, get_sprite, parent=None):
        super().__init__(parent)
        self.project = project
        self.get_sprite = get_sprite
        self.spec = None
        self._pending_row = None

        layout = QVBoxLayout(self)
        self.title = QLabel()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        layout.addWidget(self.title)

        self.default_field = SpriteField("Default sprite (used when no rule matches)")
        self.default_field.assign_requested.connect(self._assign_default)
        layout.addWidget(self.default_field)

        rules_box = QGroupBox("Rules (first match wins)")
        rules_layout = QVBoxLayout(rules_box)
        self.rule_list = QListWidget()
        self.rule_list.setIconSize(QSize(32, 32))
        self.rule_list.setMinimumHeight(130)
        self.rule_list.currentRowChanged.connect(lambda row: self._load_rule_editor())
        rules_layout.addWidget(self.rule_list)

        buttons = QHBoxLayout()
        for text, slot in (
            ("Add", self._add_rule),
            ("Duplicate", self._duplicate_rule),
            ("Remove", self._remove_rule),
            ("Up", lambda: self._move_rule(-1)),
            ("Down", lambda: self._move_rule(1)),
        ):
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, s=slot: s())
            buttons.addWidget(button)
        rules_layout.addLayout(buttons)
        layout.addWidget(rules_box)

        self.editor_box = QGroupBox("Selected rule")
        editor_layout = QVBoxLayout(self.editor_box)
        editor_row = QHBoxLayout()
        self.grid = NeighborGrid(project)
        self.grid.changed.connect(self.project.touch_assets)
        self.grid.center_clicked.connect(self._assign_result)
        editor_row.addWidget(self.grid)

        options = QVBoxLayout()
        self.rotated_check = QCheckBox("Rotate")
        self.flip_h_check = QCheckBox("Flip horizontal")
        self.flip_v_check = QCheckBox("Flip vertical")
        for check in (self.rotated_check, self.flip_h_check, self.flip_v_check):
            check.toggled.connect(self._transform_toggled)
            options.addWidget(check)
        options.addStretch(1)
        editor_row.addLayout(options)
        editor_layout.addLayout(editor_row)

        self.result_field = SpriteField("Result sprite", "Use palette selection")
        self.result_field.assign_requested.connect(self._assign_result)
        editor_layout.addWidget(self.result_field)

        legend = QLabel(
            "Click a neighbor to cycle: ignore, this, not this, any, empty. "
            "Right-click to pick a specific tile. Click the center to assign the palette sprite."
        )
        legend.setWordWrap(True)
        legend.setStyleSheet("color: #9a9aa8;")
        editor_layout.addWidget(legend)
        layout.addWidget(self.editor_box)
        layout.addStretch(1)

    def set_spec(self, spec):
        if spec is not self.spec:
            self._pending_row = 0
        self.spec = spec
        self.refresh()

    def _rule_label(self, index, rule):
        flags = []
        if rule.transform & RuleTransform.ROTATED:
            flags.append("R")
        if rule.transform & RuleTransform.FLIPPED_HORIZONTAL:
            flags.append("H")
        if rule.transform & RuleTransform.FLIPPED_VERTICALLY:
            flags.append("V")
        suffix = f"   [{''.join(flags)}]" if flags else ""
        return f"Rule {index + 1}  -  sprite #{rule.result_tile_id}  -  {len(rule.neighbors)} conditions{suffix}"

    def refresh(self):
        spec = self.spec
        if spec is None:
            return
        tileset = self.project.tileset
        self.title.setText(f"Rule Tile: {spec.name}")
        self.default_field.set_sprite(tileset, spec.default_tile_id)

        row = self._pending_row if self._pending_row is not None else self.rule_list.currentRow()
        self._pending_row = None
        self.rule_list.blockSignals(True)
        self.rule_list.clear()
        for index, rule in enumerate(spec.rules):
            item = QListWidgetItem(
                QIcon(tileset.thumbnail(rule.result_tile_id, 32)), self._rule_label(index, rule)
            )
            self.rule_list.addItem(item)
        row = max(0, min(row, len(spec.rules) - 1)) if spec.rules else -1
        self.rule_list.setCurrentRow(row)
        self.rule_list.blockSignals(False)
        self._load_rule_editor()

    def _current_rule(self):
        row = self.rule_list.currentRow()
        if self.spec is not None and 0 <= row < len(self.spec.rules):
            return self.spec.rules[row]
        return None

    def _load_rule_editor(self):
        rule = self._current_rule()
        self.editor_box.setEnabled(rule is not None)
        self.grid.set_rule(rule)
        for check, flag in (
            (self.rotated_check, RuleTransform.ROTATED),
            (self.flip_h_check, RuleTransform.FLIPPED_HORIZONTAL),
            (self.flip_v_check, RuleTransform.FLIPPED_VERTICALLY),
        ):
            check.blockSignals(True)
            check.setChecked(bool(rule is not None and rule.transform & flag))
            check.blockSignals(False)
        self.result_field.set_sprite(
            self.project.tileset, rule.result_tile_id if rule is not None else -1
        )

    def _transform_toggled(self):
        rule = self._current_rule()
        if rule is None:
            return
        flags = RuleTransform.NONE
        if self.rotated_check.isChecked():
            flags |= RuleTransform.ROTATED
        if self.flip_h_check.isChecked():
            flags |= RuleTransform.FLIPPED_HORIZONTAL
        if self.flip_v_check.isChecked():
            flags |= RuleTransform.FLIPPED_VERTICALLY
        rule.transform = flags
        self.project.touch_assets()

    def _assign_default(self):
        if self.spec is None:
            return
        sprite_id = self.get_sprite()
        if sprite_id != self.spec.default_tile_id:
            self.spec.default_tile_id = sprite_id
            self.project.touch_assets()

    def _assign_result(self):
        rule = self._current_rule()
        if rule is None:
            return
        sprite_id = self.get_sprite()
        if sprite_id != rule.result_tile_id:
            rule.result_tile_id = sprite_id
            self.project.touch_assets()

    def _add_rule(self):
        if self.spec is None:
            return
        self.spec.rules.append(RuleSpec(self.get_sprite()))
        self._pending_row = len(self.spec.rules) - 1
        self.project.touch_assets()

    def _duplicate_rule(self):
        rule = self._current_rule()
        if rule is None:
            return
        row = self.rule_list.currentRow()
        self.spec.rules.insert(row + 1, rule.clone())
        self._pending_row = row + 1
        self.project.touch_assets()

    def _remove_rule(self):
        row = self.rule_list.currentRow()
        if self._current_rule() is None:
            return
        del self.spec.rules[row]
        self._pending_row = max(0, row - 1)
        self.project.touch_assets()

    def _move_rule(self, step):
        row = self.rule_list.currentRow()
        target = row + step
        if self._current_rule() is None or not 0 <= target < len(self.spec.rules):
            return
        rules = self.spec.rules
        rules[row], rules[target] = rules[target], rules[row]
        self._pending_row = target
        self.project.touch_assets()


class AssetsScreen(QWidget):
    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_left())
        splitter.addWidget(self._build_center())
        splitter.addWidget(self._build_right())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([280, 500, 500])

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(splitter)

        project.tileset_changed.connect(self._on_tileset_changed)
        project.assets_changed.connect(self._on_assets_changed)
        self._on_tileset_changed()
        self._on_assets_changed()

    def _build_left(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        tileset_box = QGroupBox("Tileset")
        tileset_layout = QVBoxLayout(tileset_box)
        self.path_label = QLabel("No tileset loaded")
        self.path_label.setWordWrap(True)
        load_button = QPushButton("Load tileset image...")
        load_button.clicked.connect(self._load_tileset)
        size_row = QHBoxLayout()
        self.tile_w = QSpinBox()
        self.tile_h = QSpinBox()
        for spin in (self.tile_w, self.tile_h):
            spin.setRange(1, 1024)
            spin.setValue(32)
            spin.editingFinished.connect(self._apply_tile_size)
        size_row.addWidget(QLabel("Tile W"))
        size_row.addWidget(self.tile_w)
        size_row.addWidget(QLabel("H"))
        size_row.addWidget(self.tile_h)
        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        tileset_layout.addWidget(self.path_label)
        tileset_layout.addWidget(load_button)
        tileset_layout.addLayout(size_row)
        tileset_layout.addWidget(self.info_label)
        layout.addWidget(tileset_box)

        assets_box = QGroupBox("Tiles and rule tiles")
        assets_layout = QVBoxLayout(assets_box)
        self.asset_list = QListWidget()
        self.asset_list.setIconSize(QSize(32, 32))
        self.asset_list.currentRowChanged.connect(lambda row: self._show_inspector())
        assets_layout.addWidget(self.asset_list)

        row_one = QHBoxLayout()
        new_tile = QPushButton("New Tile")
        new_tile.clicked.connect(self._new_tile)
        new_rule = QPushButton("New Rule Tile")
        new_rule.clicked.connect(self._new_rule_tile)
        row_one.addWidget(new_tile)
        row_one.addWidget(new_rule)
        row_two = QHBoxLayout()
        for text, slot in (
            ("Rename", self._rename),
            ("Duplicate", self._duplicate),
            ("Delete", self._delete),
        ):
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, s=slot: s())
            row_two.addWidget(button)
        assets_layout.addLayout(row_one)
        assets_layout.addLayout(row_two)
        layout.addWidget(assets_box, 1)
        return panel

    def _build_center(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        header = QHBoxLayout()
        header.addWidget(QLabel("Tileset sprites"))
        header.addStretch(1)
        header.addWidget(QLabel("Zoom"))
        self.scale_combo = QComboBox()
        for scale in (1, 2, 3, 4, 6, 8):
            self.scale_combo.addItem(f"{scale}x", scale)
        self.scale_combo.setCurrentIndex(1)
        self.scale_combo.currentIndexChanged.connect(
            lambda index: self.palette.set_scale(self.scale_combo.itemData(index))
        )
        header.addWidget(self.scale_combo)
        layout.addLayout(header)

        self.palette = SpritePalette()
        self.palette.sprite_selected.connect(self._on_sprite_selected)
        scroll = QScrollArea()
        scroll.setWidget(self.palette)
        scroll.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll, 1)

        self.sprite_label = QLabel()
        layout.addWidget(self.sprite_label)
        return panel

    def _build_right(self):
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(500)
        placeholder = QLabel("Select or create a tile or rule tile")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tile_inspector = TileInspector(self.project, lambda: self.palette.selected)
        self.rule_inspector = RuleTileInspector(self.project, lambda: self.palette.selected)

        rule_scroll = QScrollArea()
        rule_scroll.setWidgetResizable(True)
        rule_scroll.setWidget(self.rule_inspector)
        rule_scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        self.stack.addWidget(placeholder)
        self.stack.addWidget(self.tile_inspector)
        self.stack.addWidget(rule_scroll)
        self._rule_scroll = rule_scroll
        return self.stack

    def _on_sprite_selected(self, index):
        tileset = self.project.tileset
        if tileset.count == 0:
            self.sprite_label.setText("")
            return
        row, col = divmod(index, tileset.columns)
        self.sprite_label.setText(f"Selected sprite #{index}  (column {col}, row {row})")

    def _on_tileset_changed(self):
        tileset = self.project.tileset
        data = self.project.data
        self.path_label.setText(data.tileset_path or "No tileset loaded")
        for spin, value in ((self.tile_w, data.tile_width), (self.tile_h, data.tile_height)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        if tileset.error:
            self.info_label.setText(tileset.error)
        elif tileset.count:
            self.info_label.setText(
                f"{tileset.count} sprites ({tileset.columns} x {tileset.rows})"
            )
        else:
            self.info_label.setText("")
        self.palette.set_tileset(tileset)

    def _on_assets_changed(self):
        self._rebuild_asset_list()

    def _load_tileset(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Load tileset image",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp)",
        )
        if path:
            self.project.set_tileset(path, self.tile_w.value(), self.tile_h.value())

    def _apply_tile_size(self):
        data = self.project.data
        if self.tile_w.value() == data.tile_width and self.tile_h.value() == data.tile_height:
            return
        self.project.set_tileset(data.tileset_path, self.tile_w.value(), self.tile_h.value())

    def _current_name(self):
        item = self.asset_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _rebuild_asset_list(self):
        current = self._current_name()
        self.asset_list.blockSignals(True)
        self.asset_list.clear()
        for spec in self.project.data.tiles:
            self._add_item(spec.name, "Tile")
        for spec in self.project.data.rule_tiles:
            self._add_item(spec.name, "Rule Tile")
        self.asset_list.blockSignals(False)
        self._select_asset(current, quiet=True)
        self._show_inspector()

    def _add_item(self, name, kind):
        item = QListWidgetItem(QIcon(self.project.asset_pixmap(name, 32)), f"{name}    ({kind})")
        item.setData(Qt.ItemDataRole.UserRole, name)
        self.asset_list.addItem(item)

    def _select_asset(self, name, quiet=False):
        if quiet:
            self.asset_list.blockSignals(True)
        for row in range(self.asset_list.count()):
            if self.asset_list.item(row).data(Qt.ItemDataRole.UserRole) == name:
                self.asset_list.setCurrentRow(row)
                break
        else:
            self.asset_list.setCurrentRow(-1)
        if quiet:
            self.asset_list.blockSignals(False)

    def _show_inspector(self):
        name = self._current_name()
        spec = self.project.data.asset(name) if name else None
        if isinstance(spec, TileSpec):
            self.tile_inspector.set_spec(spec)
            self.stack.setCurrentWidget(self.tile_inspector)
        elif isinstance(spec, RuleTileSpec):
            self.rule_inspector.set_spec(spec)
            self.stack.setCurrentWidget(self._rule_scroll)
        else:
            self.stack.setCurrentIndex(0)

    def _new_tile(self):
        spec = self.project.add_tile(self.palette.selected)
        self._select_asset(spec.name)

    def _new_rule_tile(self):
        spec = self.project.add_rule_tile(self.palette.selected)
        self._select_asset(spec.name)

    def _rename(self):
        name = self._current_name()
        if name is None:
            return
        new, accepted = QInputDialog.getText(self, "Rename", "New name:", text=name)
        if not accepted:
            return
        if not self.project.rename_asset(name, new):
            QMessageBox.warning(self, "Rename", "That name is empty or already in use.")
            return
        self._select_asset(new.strip())

    def _duplicate(self):
        name = self._current_name()
        if name is None:
            return
        clone = self.project.duplicate_asset(name)
        if clone is not None:
            self._select_asset(clone.name)

    def _delete(self):
        name = self._current_name()
        if name is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete",
            f"Delete '{name}'? Every placed instance in your tilemaps will be removed.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.project.delete_asset(name)
