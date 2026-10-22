import os

from PySide6.QtGui import QAction, QKeySequence, QUndoStack
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QTabWidget,
)

from .assets_screen import AssetsScreen
from .project import Project
from .tilemap_screen import TilemapScreen

FILE_FILTER = "Tile Project (*.tileproj)"
EXTENSION = ".tileproj"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.project = Project()
        self.undo_stack = QUndoStack(self)

        self.assets_screen = AssetsScreen(self.project)
        self.tilemap_screen = TilemapScreen(self.project, self.undo_stack)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.assets_screen, "Assets")
        self.tabs.addTab(self.tilemap_screen, "Tilemaps")
        self.setCentralWidget(self.tabs)

        self._build_menus()
        self.project.history_invalidated.connect(self.undo_stack.clear)
        self.project.dirty_changed.connect(lambda dirty: self._update_title())
        self.project.path_changed.connect(self._update_title)
        self._update_title()

    def _action(self, menu, text, shortcut, slot):
        action = QAction(text, self)
        if shortcut is not None:
            action.setShortcut(shortcut)
        action.triggered.connect(lambda checked=False: slot())
        menu.addAction(action)
        return action

    def _build_menus(self):
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        self._action(file_menu, "&New Project", QKeySequence.StandardKey.New, self.new_project)
        self._action(file_menu, "&Open...", QKeySequence.StandardKey.Open, self.open_dialog)
        file_menu.addSeparator()
        self._action(file_menu, "&Save", QKeySequence.StandardKey.Save, self.save)
        self._action(
            file_menu, "Save &As...", QKeySequence("Ctrl+Shift+S"), self.save_as
        )
        file_menu.addSeparator()
        self._action(file_menu, "&Quit", QKeySequence("Ctrl+Q"), self.close)

        edit_menu = bar.addMenu("&Edit")
        undo = self.undo_stack.createUndoAction(self, "&Undo")
        undo.setShortcut(QKeySequence.StandardKey.Undo)
        redo = self.undo_stack.createRedoAction(self, "&Redo")
        redo.setShortcuts([QKeySequence.StandardKey.Redo, QKeySequence("Ctrl+Y")])
        edit_menu.addAction(undo)
        edit_menu.addAction(redo)

    def _update_title(self):
        path = self.project.path
        name = os.path.basename(path) if path else "Untitled"
        marker = "*" if self.project.dirty else ""
        self.setWindowTitle(f"{name}{marker} - Tile Editor")

    def _maybe_save(self):
        if not self.project.dirty:
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            "Save changes to the current project?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return True

    def new_project(self):
        if self._maybe_save():
            self.project.new_project()

    def open_dialog(self):
        if not self._maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open project", "", FILE_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path):
        try:
            self.project.open_project(path)
        except Exception as error:
            QMessageBox.critical(self, "Open failed", f"Could not open project:\n{error}")

    def save(self):
        if self.project.path is None:
            return self.save_as()
        return self._write(self.project.path)

    def save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save project", "", FILE_FILTER)
        if not path:
            return False
        if not path.lower().endswith(EXTENSION):
            path += EXTENSION
        return self._write(path)

    def _write(self, path):
        try:
            return self.project.save(path)
        except Exception as error:
            QMessageBox.critical(self, "Save failed", f"Could not save project:\n{error}")
            return False

    def closeEvent(self, event):
        if self._maybe_save():
            event.accept()
        else:
            event.ignore()
