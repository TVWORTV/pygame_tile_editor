from PySide6.QtGui import QColor, QPalette


def apply_dark_theme(app):
    app.setStyle("Fusion")
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: (37, 37, 42),
        QPalette.ColorRole.WindowText: (225, 225, 230),
        QPalette.ColorRole.Base: (28, 28, 33),
        QPalette.ColorRole.AlternateBase: (37, 37, 42),
        QPalette.ColorRole.ToolTipBase: (50, 50, 58),
        QPalette.ColorRole.ToolTipText: (225, 225, 230),
        QPalette.ColorRole.Text: (225, 225, 230),
        QPalette.ColorRole.Button: (52, 52, 60),
        QPalette.ColorRole.ButtonText: (225, 225, 230),
        QPalette.ColorRole.BrightText: (255, 90, 90),
        QPalette.ColorRole.Link: (100, 160, 240),
        QPalette.ColorRole.Highlight: (66, 115, 190),
        QPalette.ColorRole.HighlightedText: (255, 255, 255),
    }
    for role, rgb in roles.items():
        palette.setColor(role, QColor(*rgb))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(120, 120, 130))
    app.setPalette(palette)
