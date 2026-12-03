"""UI only (1.5.0-rc1): the app's own small line icons (icons/*.svg, bundled in the
AppImage / Windows build). ``stroke="currentColor"`` is replaced with the wanted color
and the SVG is rendered through Qt's svg image-format plugin (kept by qt_trim.py), so
no font glyph is needed (the ⚙ glyph was missing in some UI fonts).

icon(name, color, px) -> QIcon (null QIcon if the file or the svg plugin is missing;
callers keep a text fallback for that case)."""
from __future__ import annotations

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QSize
from PyQt6.QtGui import QGuiApplication, QIcon, QImageReader, QPixmap

from paths import RES_DIR

ICON_DIR = RES_DIR / "icons"
_cache: dict = {}


def svg_text(name: str) -> str | None:
    try:
        return (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8")
    except OSError:
        return None


def pixmap(name: str, color: str, px: int, dpr: float | None = None) -> QPixmap:
    """``name`` (without .svg) in ``color`` at ``px`` logical pixels (sharp on HiDPI)."""
    if dpr is None:
        app = QGuiApplication.instance()
        dpr = max((s.devicePixelRatio() for s in QGuiApplication.screens()), default=1.0) if app else 1.0
    k = (name, color, px, dpr)
    if k in _cache:
        return QPixmap(_cache[k])
    src = svg_text(name)
    pm = QPixmap()
    if src:
        data = QByteArray(src.replace("currentColor", color).encode("utf-8"))
        buf = QBuffer(data)
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        rd = QImageReader(buf, b"svg")
        side = max(1, round(px * dpr))
        rd.setScaledSize(QSize(side, side))
        img = rd.read()
        if not img.isNull():
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(dpr)
    _cache[k] = QPixmap(pm)
    return pm


def icon(name: str, color: str, px: int, disabled: str | None = None) -> QIcon:
    pm = pixmap(name, color, px)
    if pm.isNull():
        return QIcon()
    ic = QIcon(pm)
    if disabled:
        dpm = pixmap(name, disabled, px)
        if not dpm.isNull():
            ic.addPixmap(dpm, QIcon.Mode.Disabled)
    return ic
