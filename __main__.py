import sys

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow
from .theme import apply_dark_theme


def main():
    app = QApplication(sys.argv)
    apply_dark_theme(app)
    window = MainWindow()
    if len(sys.argv) > 1:
        window.open_path(sys.argv[1])
    window.resize(1500, 900)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
