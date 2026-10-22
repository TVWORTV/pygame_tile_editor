from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QTransform


class Tileset:
    def __init__(self, path="", tile_width=32, tile_height=32):
        self.path = path
        self.tile_width = max(1, int(tile_width))
        self.tile_height = max(1, int(tile_height))
        self.sprites = []
        self.columns = 0
        self.rows = 0
        self.error = ""
        self._cache = {}
        self._load()

    @property
    def count(self):
        return len(self.sprites)

    def _load(self):
        if not self.path:
            return
        sheet = QImage(self.path)
        if sheet.isNull():
            self.error = "Could not load image"
            return
        sheet = sheet.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self.columns = sheet.width() // self.tile_width
        self.rows = sheet.height() // self.tile_height
        if self.columns == 0 or self.rows == 0:
            self.error = "Image is smaller than one tile"
            self.columns = 0
            self.rows = 0
            return
        for row in range(self.rows):
            for col in range(self.columns):
                self.sprites.append(
                    sheet.copy(
                        col * self.tile_width,
                        row * self.tile_height,
                        self.tile_width,
                        self.tile_height,
                    )
                )

    def image(self, sprite_id, rotation=0, flip_h=False, flip_v=False):
        if not 0 <= sprite_id < len(self.sprites):
            return None
        rotation = rotation % 360
        key = (sprite_id, rotation, bool(flip_h), bool(flip_v))
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        image = self.sprites[sprite_id]
        if flip_h or flip_v:
            image = image.mirrored(bool(flip_h), bool(flip_v))
        if rotation:
            image = image.transformed(QTransform().rotate(rotation))
        self._cache[key] = image
        return image

    def thumbnail(self, sprite_id, size):
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor(40, 40, 48))
        painter = QPainter(pixmap)
        image = self.image(sprite_id)
        if image is None:
            painter.fillRect(0, 0, size, size, QColor(120, 40, 120))
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "?")
        else:
            scaled = image.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            painter.drawImage((size - scaled.width()) // 2, (size - scaled.height()) // 2, scaled)
        painter.end()
        return pixmap
